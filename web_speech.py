"""
Reconocimiento de voz en navegador (Web Speech API) para pygbag / emscripten.
Alimenta las mismas colas de comandos que Vosk en escritorio.
"""
import queue
import time
from platform_compat import IS_WEB, WEB_SPEECH_AVAILABLE, normalize_voice_text, is_word_in_text, apply_phonetic_aliases

_raw_queue: queue.Queue = queue.Queue()
_HOLD_PROXIES: list = []
_engine_started = False
# Chrome/Edge no permiten micrófono ni a veces audio hasta un gesto del usuario (clic/tecla).
_user_engaged = False
# getUserMedia es lo que suele mostrar el diálogo de permiso; Web Speech solo no basta en muchos navegadores.
_mic_unlock_requested = False
_mic_ready = False
_canvas_mic_hook_installed = False
_google_stt_hook_installed = False

_last_cmd_time = 0.0
_last_cmd_val = None
_DEBOUNCE = 0.18


def _stt_http_url() -> str:
    """URL del POST /api/transcribe (servidor Node + Google Cloud STT). Vacío = solo Web Speech API."""
    try:
        import config

        u = getattr(config, "WEB_SPEECH_TO_TEXT_URL", "") or ""
        u = str(u).strip()
        if u:
            return u
    except Exception:
        pass
    import os

    return (os.environ.get("ECHOES_STT_URL", "") or "").strip()


def _use_google_cloud_stt() -> bool:
    return bool(_stt_http_url())


def note_user_interaction() -> None:
    """Llamar tras el primer clic, toque o tecla en el lienzo (main.py)."""
    global _user_engaged
    _user_engaged = True
    # No llamar aquí a getUserMedia: el hook JS (pointerdown + keydown) ya pide permiso
    # en la pila del gesto; duplicar con Python provoca dos streams y el mic se corta.


def _debounced_put(q: queue.Queue, cmd: str) -> None:
    global _last_cmd_time, _last_cmd_val
    if not cmd:
        return
    now = time.time()
    if cmd == _last_cmd_val and (now - _last_cmd_time) < _DEBOUNCE:
        return
    _last_cmd_time = now
    _last_cmd_val = cmd
    q.put(cmd)


def _parse_menu_partial(partial: str) -> str:
    p = apply_phonetic_aliases(normalize_voice_text(partial))
    words_priority = [
        "uno", "dos", "tres", "confirmar", "cancelar", "continuar",
        "atrás", "atras", "salir", "finalizar", "iniciar", "nueva partida", "cargar partida",
        "configuración", "configuracion", "opciones", "audio", "sonido", "gráficos", "graficos",
        "pantalla", "ventana", "completa", "bordes", "prueba", "micro",
        "subir", "bajar", "volumen",
        "arriba", "abajo", "izquierda", "derecha", "b", "a",
        "empieza", "comienza", "empezar", "start",
        "código", "codigo", "secreto", "clave",
    ]
    cmd = ""
    for w in words_priority:
        wn = normalize_voice_text(w)
        if wn not in p:
            continue
        if wn == "finalizar":
            cmd = "atrás"
        elif wn == "opciones":
            cmd = "configuración"
        elif wn == "sonido":
            cmd = "audio"
        elif wn == "pantalla":
            cmd = "gráficos"
        elif wn == "start":
            cmd = "empezar"
        elif wn in ("empieza", "comienza"):
            cmd = "empezar"
        elif wn in ("código", "codigo", "secreto", "clave"):
            cmd = "trigger_hint"
        elif wn == "atras":
            cmd = "atrás"
        elif wn == "configuracion":
            cmd = "configuración"
        elif wn == "graficos":
            cmd = "gráficos"
        else:
            cmd = w
        break
    if not cmd:
        if "volumen" in p:
            if "diez" in p:
                cmd = "vol 10"
            elif "cincuenta" in p:
                cmd = "vol 50"
            elif "cien" in p:
                cmd = "vol 100"
            elif "subir" in p:
                cmd = "subir volumen"
            elif "bajar" in p:
                cmd = "bajar volumen"
        elif "subir" in p:
            cmd = "subir volumen"
        elif "bajar" in p:
            cmd = "bajar volumen"
    return cmd


def _parse_warning(t: str) -> str:
    tl = apply_phonetic_aliases(normalize_voice_text(t))
    if not tl:
        return ""
    if "confirmar" in tl or "confirma" in tl or "confirmo" in tl:
        return "confirmar"
    if "de acuerdo" in tl or "adelante" in tl or "entendido" in tl:
        return "confirmar"
    w = tl.split()
    if len(w) == 1 and w[0] in ("si", "vale", "ok", "acepto", "sipi", "dale"):
        return "confirmar"
    return ""


def _parse_retry(t: str) -> str:
    tl = apply_phonetic_aliases(normalize_voice_text(t))
    if "reintentar" in tl or "otra vez" in tl:
        return "retry"
    if is_word_in_text("menu", tl) or is_word_in_text("salir", tl):
        return "menu"
    return ""


def _parse_level_four(t: str) -> str:
    tl = apply_phonetic_aliases(normalize_voice_text(t))
    for w in ("sombra", "elena", "salir", "menu"):
        if is_word_in_text(w, tl):
            return w
    return ""


def _parse_level_zero(scene, t: str) -> None:
    if getattr(scene, "phase", "") != "INPUT_BABEL":
        return
    if getattr(scene, "typing_active", False):
        return
    dq = getattr(scene, "dialogue_queue", None)
    if dq and len(dq) > 0:
        return
    tl = apply_phonetic_aliases(normalize_voice_text(t))

    if any(x in tl for x in ["babel", "papel", "bubble", "pabel", "vabel", "mabel", "vavel", "travel", "bavel"]):
        _debounced_put(scene.command_queue, "BABEL_FULL")
        return
    for w in tl.replace(",", " ").split():
        w = normalize_voice_text(w.strip())
        if not w:
            continue
        if w in ("be", "ve", "uve", "b"):
            _debounced_put(scene.command_queue, "B")
        elif w == "a":
            _debounced_put(scene.command_queue, "A")
        elif w == "e":
            _debounced_put(scene.command_queue, "E")
        elif w in ("ele", "el", "l"):
            _debounced_put(scene.command_queue, "L")
        elif w == "borrar":
            _debounced_put(scene.command_queue, "DEL")


def _request_media_devices_mic_once() -> None:
    """Pide acceso al micrófono vía getUserMedia (muestra el permiso del sistema)."""
    global _mic_unlock_requested, _mic_ready
    if _mic_unlock_requested:
        return
    _mic_unlock_requested = True
    try:
        from pyodide.ffi import create_proxy  # type: ignore
        from js import Object, navigator  # type: ignore

        md = getattr(navigator, "mediaDevices", None)
        gum = getattr(md, "getUserMedia", None) if md is not None else None
        if gum is None:
            _mic_ready = True
            return

        def on_ok(stream):
            global _mic_ready
            try:
                import js  # type: ignore

                # Mantener el stream hasta que Web Speech arranque (evita cortar el mic antes de tiempo).
                prev = getattr(js.window, "__echoesPrimeStream", None)
                if prev is not None:
                    try:
                        pt = prev.getTracks()
                        pn = int(pt.length)
                        for i in range(pn):
                            pt.item(i).stop()
                    except Exception:
                        pass
                js.window.__echoesPrimeStream = stream
            except Exception:
                try:
                    tracks = stream.getTracks()
                    n = int(tracks.length)
                    for i in range(n):
                        tracks.item(i).stop()
                except Exception:
                    pass
            _mic_ready = True

        def on_err(_e):
            global _mic_ready
            _mic_ready = True

        p_ok = create_proxy(on_ok)
        p_err = create_proxy(on_err)
        _HOLD_PROXIES.extend([p_ok, p_err])
        constraints = Object.new()
        constraints.audio = True
        gum(constraints).then(p_ok).catch(p_err)
    except Exception:
        _mic_ready = True


def _release_priming_stream() -> None:
    """Cierra el stream de permiso para que Web Speech pueda abrir el mic sin conflicto."""
    try:
        import platform  # pygbag: embed

        platform.eval(
            r"""
(function(){
  var s = window.__echoesPrimeStream;
  if (!s) return;
  try { s.getTracks().forEach(function(t){ t.stop(); }); } catch(e) {}
  window.__echoesPrimeStream = null;
})();
"""
        )
    except Exception:
        pass


def _install_canvas_mic_hook_once() -> None:
    """Un solo getUserMedia por gesto (ratón o tecla): mismo stack que el navegador exige."""
    global _canvas_mic_hook_installed
    if _canvas_mic_hook_installed:
        return
    try:
        import platform  # pygbag: embed con platform.eval (no es el stdlib habitual)

        platform.eval(
            r"""
(function(){
  var el = document.getElementById('canvas') || document.querySelector('canvas');
  if (!el || el.dataset.echoesMicHook) return;
  el.dataset.echoesMicHook = '1';
  var priming = false;
  function primeMic() {
    if (window.__echoesMicPrimed || priming) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      window.__echoesMicPrimed = 1;
      return;
    }
    priming = true;
    navigator.mediaDevices.getUserMedia({audio: true}).then(function(stream) {
      if (window.__echoesPrimeStream) {
        try { window.__echoesPrimeStream.getTracks().forEach(function(t){ t.stop(); }); } catch(e) {}
      }
      window.__echoesPrimeStream = stream;
      window.__echoesMicPrimed = 1;
      priming = false;
    }).catch(function() {
      window.__echoesMicPrimed = 1;
      priming = false;
    });
  }
  el.addEventListener('pointerdown', primeMic, {capture: true});
  window.addEventListener('keydown', primeMic, {capture: true});
})();
"""
        )
        _canvas_mic_hook_installed = True
    except Exception:
        pass


def _sync_mic_ready_from_js() -> None:
    """Si el hook JS ya obtuvo permiso, alinea el flag Python."""
    global _mic_ready, _mic_unlock_requested, _user_engaged
    try:
        import js  # type: ignore

        if int(getattr(js.window, "__echoesMicPrimed", 0) or 0) == 1:
            _mic_unlock_requested = True
            _mic_ready = True
            # El gesto ya ocurrió (clic/tecla que disparó getUserMedia); sin esto _start_engine
            # nunca arranca si el audio llega antes que note_user_interaction().
            _user_engaged = True
    except Exception:
        pass


def _install_google_stt_hook_once() -> None:
    """MediaRecorder → POST /api/transcribe (Google Cloud en servidor Node). Sin API key en el cliente."""
    global _google_stt_hook_installed
    if _google_stt_hook_installed:
        return
    url = _stt_http_url()
    if not url:
        return
    try:
        import json
        import platform  # pygbag embed

        js_url = json.dumps(url)
        platform.eval(
            r"""
(function(){
  if (window.__echoesGoogleHookInstalled) return;
  window.__echoesGoogleHookInstalled = 1;
  window.__echoesSttQueue = [];
  var apiUrl = """
            + js_url
            + r""";
  var priming = false;
  var recorderActive = false;

  function abToB64(buffer) {
    var binary = '';
    var bytes = new Uint8Array(buffer);
    var i, len = bytes.byteLength;
    for (i = 0; i < len; i++) binary += String.fromCharCode(bytes[i]);
    return btoa(binary);
  }

  function startWithStream(stream) {
    if (recorderActive) return;
    window.__echoesPrimeStream = stream;
    window.__echoesMicPrimed = 1;
    if (typeof MediaRecorder === 'undefined') return;
    var opts = { mimeType: 'audio/webm;codecs=opus' };
    if (!MediaRecorder.isTypeSupported(opts.mimeType)) opts = {};
    var mediaRecorder;
    try {
      mediaRecorder = new MediaRecorder(stream, opts);
    } catch (e1) {
      try { mediaRecorder = new MediaRecorder(stream); }
      catch (e2) { return; }
    }
    recorderActive = true;
    var chunkMs = 1200;
    mediaRecorder.ondataavailable = function(ev) {
      if (!ev.data || ev.data.size < 32) return;
      ev.data.arrayBuffer().then(function(buf) {
        var b64 = abToB64(buf);
        fetch(apiUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ audioBase64: b64, mimeType: mediaRecorder.mimeType || 'audio/webm' })
        }).then(function(r) { return r.json(); }).catch(function() { return {}; })
        .then(function(j) {
          if (j && j.transcript) {
            var t = String(j.transcript).trim();
            if (t) window.__echoesSttQueue.push(t);
          }
        }).catch(function() {});
      });
    };
    try { mediaRecorder.start(chunkMs); } catch (e) {}
  }

  function prime() {
    if (recorderActive || priming) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      window.__echoesMicPrimed = 1;
      return;
    }
    priming = true;
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function(stream) {
      startWithStream(stream);
      priming = false;
    }).catch(function() {
      window.__echoesMicPrimed = 1;
      priming = false;
    });
  }

  var el = document.getElementById('canvas') || document.querySelector('canvas');
  if (el) el.addEventListener('pointerdown', prime, { capture: true });
  window.addEventListener('keydown', prime, { capture: true });
})();
"""
        )
        _google_stt_hook_installed = True
    except Exception:
        pass


def _drain_google_stt_queue_into_raw() -> None:
    try:
        import js  # type: ignore

        q = getattr(js.window, "__echoesSttQueue", None)
        if q is None:
            return
        n = int(getattr(q, "length", 0) or 0)
        shift = getattr(q, "shift", None)
        if shift is None:
            return
        for _ in range(n):
            t = shift()
            if t:
                _raw_queue.put(str(t))
    except Exception:
        pass


def _start_google_stt_engine() -> bool:
    """Sin Web Speech API: el audio va al servidor; solo marcamos listo cuando el mic está primed."""
    global _engine_started
    if _engine_started:
        return True
    _sync_mic_ready_from_js()
    if not _user_engaged:
        return False
    if not _mic_ready:
        return False
    _engine_started = True
    return True


def _start_engine() -> bool:
    global _engine_started
    if _engine_started:
        return True
    _sync_mic_ready_from_js()
    if not _user_engaged:
        return False
    if not _mic_ready:
        return False
    try:
        import js  # type: ignore
        from pyodide.ffi import create_proxy  # type: ignore
    except ImportError:
        return False

    w = js.window
    SR = getattr(w, "webkitSpeechRecognition", None) or getattr(w, "SpeechRecognition", None)
    if SR is None:
        return False

    rec = SR.new()
    rec.lang = "es-ES"
    rec.continuous = True
    # True: mejor en Chrome con frases cortas ("confirmar"); solo encolamos cuando el último trozo es final.
    rec.interimResults = True
    try:
        rec.maxAlternatives = 6
    except Exception:
        pass

    def on_result(event):
        try:
            results = event.results
            n = int(results.length)
            if n <= 0:
                return
            ri = int(getattr(event, "resultIndex", 0) or 0)
            if ri < 0:
                ri = 0
            if ri >= n:
                return
            try:
                last_res = results.item(n - 1)
                if not bool(getattr(last_res, "isFinal", True)):
                    return
            except Exception:
                pass
            parts = []
            for i in range(ri, n):
                res = results.item(i)
                try:
                    n_alt = int(getattr(res, "length", 1) or 1)
                except Exception:
                    n_alt = 1
                n_alt = max(1, min(n_alt, 8))
                best_txt = ""
                best_conf = -1.0
                for j in range(n_alt):
                    try:
                        alt = res.item(j)
                        tr = str(getattr(alt, "transcript", "") or "").strip()
                        if not tr:
                            continue
                        try:
                            conf = float(getattr(alt, "confidence", 1.0))
                        except Exception:
                            conf = 1.0
                        if conf > best_conf:
                            best_conf = conf
                            best_txt = tr
                    except Exception:
                        continue
                if not best_txt:
                    continue
                # Palabras cortas ("confirmar") a veces vienen con confidence baja; no filtrar esas.
                if len(best_txt) >= 16 and 0 < best_conf < 0.12:
                    continue
                parts.append(best_txt)
            combined = " ".join(parts).strip()
            if combined:
                _raw_queue.put(combined)
        except Exception:
            pass

    def on_end(_event):
        try:
            rec.start()
        except Exception:
            pass

    def on_error(_event):
        # Igual que on_end: el motor se detiene tras muchos errores; reintentar arranque.
        try:
            rec.start()
        except Exception:
            pass

    pr = create_proxy(on_result)
    pe = create_proxy(on_end)
    perr = create_proxy(on_error)
    rec.onresult = pr
    rec.onend = pe
    rec.onerror = perr
    _HOLD_PROXIES.extend([pr, pe, perr])

    try:
        # Soltar el stream de prueba y dar un instante al SO antes de que Web Speech abra el mic.
        _release_priming_stream()
        try:
            time.sleep(0.09)
        except Exception:
            pass
        started = False
        for attempt in range(4):
            try:
                rec.start()
                started = True
                break
            except Exception:
                try:
                    time.sleep(0.05 * (attempt + 1))
                except Exception:
                    pass
        if not started:
            return False
    except Exception:
        return False

    _engine_started = True
    return True


def poll_web_voice(active_scene) -> None:
    """Llamar cada frame desde main (solo navegador)."""
    if not IS_WEB:
        return
    try:
        has_stt_url = bool(_stt_http_url())
        use_google = _use_google_cloud_stt() or (not WEB_SPEECH_AVAILABLE and has_stt_url)

        if use_google:
            _install_google_stt_hook_once()
            if not _start_google_stt_engine():
                return
            _drain_google_stt_queue_into_raw()
        elif WEB_SPEECH_AVAILABLE:
            _install_canvas_mic_hook_once()
            if not _start_engine():
                return
        else:
            return

        from level_base import BaseLevelScene
        from level_four import LevelFourScene
        from level_zero import LevelZeroScene
        from scenes import MenuScene, RetryScene, WarningScene

        voice_scenes = (WarningScene, MenuScene, RetryScene, LevelFourScene, LevelZeroScene, BaseLevelScene)
        if not isinstance(active_scene, voice_scenes):
            while not _raw_queue.empty():
                try:
                    _raw_queue.get_nowait()
                except queue.Empty:
                    break
            return

        while not _raw_queue.empty():
            try:
                raw = _raw_queue.get_nowait()
            except queue.Empty:
                break
            if raw == "__error__":
                continue
            t = raw.strip()
            if not t:
                continue

            if isinstance(active_scene, WarningScene):
                cmd = _parse_warning(t)
                if cmd:
                    _debounced_put(active_scene.command_queue, cmd)

            elif isinstance(active_scene, MenuScene):
                cmd = _parse_menu_partial(t)
                if cmd:
                    _debounced_put(active_scene.command_queue, cmd)

            elif isinstance(active_scene, RetryScene):
                cmd = _parse_retry(t)
                if cmd:
                    _debounced_put(active_scene.command_queue, cmd)

            elif isinstance(active_scene, LevelFourScene):
                cmd = _parse_level_four(t)
                if cmd:
                    _debounced_put(active_scene.command_queue, cmd)

            elif isinstance(active_scene, LevelZeroScene):
                _parse_level_zero(active_scene, t)

            elif isinstance(active_scene, BaseLevelScene):
                import level_base

                cmd = level_base._match_voice_command(t)
                if cmd:
                    _debounced_put(active_scene.command_queue, cmd)
    except Exception:
        pass
