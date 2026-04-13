import { apiUrl } from "./api-base.js";
import { matchVoiceCommand, GRAMMAR_TOKENS } from "./voice-commands.js";

const el = {
  modeBrowser: document.getElementById("mode-browser"),
  modeCloud: document.getElementById("mode-cloud"),
  statusCloud: document.getElementById("status-cloud"),
  statusDot: document.getElementById("status-dot"),
  ptt: document.getElementById("ptt"),
  log: document.getElementById("log"),
  cmd: document.getElementById("cmd-out"),
  browserHint: document.getElementById("browser-hint"),
  iosBanner: document.getElementById("ios-banner"),
};

let inputMode = "browser";
let mediaRecorder = null;
let recordedChunks = [];
let stream = null;
let recognition = null;

function isIOS() {
  const ua = navigator.userAgent || "";
  return (
    /iPad|iPhone|iPod/.test(ua) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)
  );
}

function isMobile() {
  return /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || "");
}

function hasWebSpeechAPI() {
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
}

function setLog(text) {
  el.log.textContent = text;
}

function setCommand(cmd) {
  el.cmd.textContent = cmd ? `> ${cmd}` : "—";
  el.cmd.classList.toggle("empty", !cmd);
}

function getSpeechRecognition() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  return SR ? new SR() : null;
}

function startBrowserRecognition() {
  const rec = getSpeechRecognition();
  if (!rec) {
    setLog(
      "Tu navegador no soporta Web Speech API. Prueba Chrome/Edge o activa modo Google Cloud."
    );
    if (el.iosBanner) el.iosBanner.hidden = false;
    return;
  }
  recognition = rec;
  recognition.lang = "es-ES";
  recognition.interimResults = true;
  recognition.continuous = true;

  recognition.onresult = (ev) => {
    let interim = "";
    let finalText = "";
    for (let i = ev.resultIndex; i < ev.results.length; i++) {
      const r = ev.results[i];
      if (r.isFinal) finalText += r[0].transcript;
      else interim += r[0].transcript;
    }
    const raw = (finalText || interim).trim();
    setLog(raw ? `Texto: ${raw}` : "Escuchando…");
    const cmd = matchVoiceCommand(raw);
    setCommand(cmd);
  };

  recognition.onerror = (e) => {
    if (e.error === "not-allowed") {
      setLog(
        "Permiso de micrófono denegado. Activa el micrófono en la barra del navegador."
      );
    } else {
      setLog(`Error de reconocimiento: ${e.error}`);
    }
  };

  recognition.onend = () => {
    if (
      inputMode === "browser" &&
      el.ptt.getAttribute("aria-pressed") === "true"
    ) {
      try {
        recognition.start();
      } catch {
        /* ya iniciado */
      }
    }
  };

  try {
    recognition.start();
  } catch (e) {
    setLog(`No se pudo iniciar reconocimiento: ${e.message}`);
  }
}

function stopBrowserRecognition() {
  if (recognition) {
    try {
      recognition.stop();
    } catch {
      /* */
    }
    recognition = null;
  }
}

async function ensureMicStream() {
  if (!stream) {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        channelCount: 1,
      },
    });
  }
  return stream;
}

function pickMime() {
  const cands = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4",
  ];
  for (const m of cands) {
    if (MediaRecorder.isTypeSupported(m)) return m;
  }
  return "";
}

async function startCloudRecording() {
  const s = await ensureMicStream();
  recordedChunks = [];
  const mime = pickMime();
  mediaRecorder = new MediaRecorder(
    s,
    mime ? { mimeType: mime } : undefined
  );
  mediaRecorder.ondataavailable = (e) => {
    if (e.data && e.data.size) recordedChunks.push(e.data);
  };
  mediaRecorder.start(100);
}

async function stopCloudRecordingAndSend() {
  if (!mediaRecorder || mediaRecorder.state === "inactive") return;

  const mr = mediaRecorder;
  mediaRecorder = null;

  await new Promise((resolve) => {
    mr.addEventListener("stop", resolve, { once: true });
    mr.stop();
  });

  const blob = new Blob(recordedChunks, {
    type: mr.mimeType || "audio/webm",
  });
  recordedChunks = [];
  if (!blob.size) {
    setLog("No se captó audio. Mantén pulsado el botón y habla.");
    return;
  }

  setLog("Enviando a Google Cloud Speech…");
  const base64 = await blobToBase64(blob);
  try {
    const res = await fetch(apiUrl("/api/transcribe"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        audioBase64: base64,
        mimeType: blob.type || "audio/webm",
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      setLog(data.error || `Error del servidor (${res.status})`);
      setCommand(null);
      return;
    }
    const raw = (data.transcript || "").trim();
    setLog(raw ? `Texto: ${raw}` : "(sin texto reconocido)");
    setCommand(matchVoiceCommand(raw));
  } catch (e) {
    setLog(`Error de red: ${e.message}`);
  }
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onloadend = () => {
      const s = String(r.result || "");
      const i = s.indexOf(",");
      resolve(i >= 0 ? s.slice(i + 1) : s);
    };
    r.onerror = () => reject(r.error);
    r.readAsDataURL(blob);
  });
}

function setMode(mode) {
  inputMode = mode;
  el.modeBrowser.setAttribute(
    "aria-pressed",
    mode === "browser" ? "true" : "false"
  );
  el.modeCloud.setAttribute(
    "aria-pressed",
    mode === "cloud" ? "true" : "false"
  );

  stopBrowserRecognition();
  if (mediaRecorder && mediaRecorder.state !== "inactive") {
    try {
      mediaRecorder.stop();
    } catch {
      /* */
    }
  }
  mediaRecorder = null;
  pointerActive = false;
  el.ptt.classList.remove("recording");
  el.ptt.disabled = false;

  if (mode === "browser") {
    el.browserHint.hidden = false;
    el.ptt.textContent = "Iniciar / detener escucha (micrófono)";
    el.ptt.setAttribute("aria-pressed", "false");
    setLog(
      "Pulsa el botón para empezar a escuchar con el motor de voz del navegador (en Chrome suele ser de Google)."
    );
    setCommand(null);
  } else {
    el.browserHint.hidden = true;
    el.ptt.textContent =
      "Mantén pulsado para grabar y enviar a Google Cloud";
    el.ptt.setAttribute("aria-pressed", "false");
    setLog(
      "Mantén pulsado el botón, di tu comando en español y suelta para transcribir con Google Cloud."
    );
    setCommand(null);
  }
}

async function refreshHealth() {
  try {
    const res = await fetch(apiUrl("/api/health"));
    const data = await res.json();
    const ready = data.googleSpeechReady;
    el.statusCloud.textContent = ready
      ? "Google Cloud STT listo"
      : "Google Cloud STT no configurado (solo modo navegador o configura credenciales)";
    el.statusDot.classList.toggle("ok", ready);
    el.statusDot.classList.toggle("warn", !ready);
    if (inputMode === "cloud" && !ready) {
      setLog(
        "El servidor no tiene credenciales de Google. Crea web/.env con GOOGLE_APPLICATION_CREDENTIALS o usa modo navegador."
      );
    }
    return ready;
  } catch {
    el.statusCloud.textContent = "No se pudo contactar al servidor";
    el.statusDot.classList.remove("ok");
    el.statusDot.classList.add("warn");
    return false;
  }
}

el.modeBrowser.addEventListener("click", () => setMode("browser"));
el.modeCloud.addEventListener("click", () => setMode("cloud"));

let pointerActive = false;

el.ptt.addEventListener("click", () => {
  if (inputMode !== "browser") return;
  const pressed = el.ptt.getAttribute("aria-pressed") === "true";
  if (pressed) {
    el.ptt.setAttribute("aria-pressed", "false");
    stopBrowserRecognition();
    setLog("Escucha detenida.");
  } else {
    el.ptt.setAttribute("aria-pressed", "true");
    startBrowserRecognition();
  }
});

function bindPointerHold() {
  const down = async (ev) => {
    if (inputMode !== "cloud") return;
    ev.preventDefault();
    pointerActive = true;
    el.ptt.classList.add("recording");
    try {
      await startCloudRecording();
      setLog("Grabando… suelta el botón al terminar.");
    } catch (e) {
      setLog(`No se pudo acceder al micrófono: ${e.message}`);
      el.ptt.classList.remove("recording");
      pointerActive = false;
    }
  };

  const up = async (ev) => {
    if (inputMode !== "cloud" || !pointerActive) return;
    ev.preventDefault();
    pointerActive = false;
    el.ptt.classList.remove("recording");
    await stopCloudRecordingAndSend();
  };

  el.ptt.addEventListener("pointerdown", down);
  el.ptt.addEventListener("pointerup", up);
  el.ptt.addEventListener("pointerleave", (ev) => {
    if (inputMode === "cloud" && pointerActive) up(ev);
  });
}

function fillCommandGrid() {
  const grid = document.getElementById("cmd-grid");
  if (!grid) return;
  [...new Set(GRAMMAR_TOKENS)]
    .sort((a, b) => a.localeCompare(b, "es"))
    .forEach((t) => {
      const s = document.createElement("span");
      s.textContent = t;
      grid.appendChild(s);
    });
}

async function init() {
  bindPointerHold();
  fillCommandGrid();

  const googleReady = await refreshHealth();

  if (!hasWebSpeechAPI()) {
    if (el.iosBanner) el.iosBanner.hidden = false;
    if (googleReady) {
      setMode("cloud");
      setLog(
        "Web Speech API no disponible en este navegador. Se activó Google Cloud automáticamente."
      );
    } else {
      setMode("browser");
      setLog(
        "Web Speech API no disponible. Configura Google Cloud STT en el servidor o usa Chrome/Edge."
      );
    }
  } else if (isIOS()) {
    if (el.iosBanner) el.iosBanner.hidden = false;
    setMode("browser");
    setLog(
      "Dispositivo iOS detectado. Si la escucha no funciona bien, prueba el modo Google Cloud."
    );
  } else {
    setMode("browser");
  }
}

init();
