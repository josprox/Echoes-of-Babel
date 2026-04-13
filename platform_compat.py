"""
Detección de entorno (escritorio vs navegador WebAssembly) para Echoes of Babel.

En el navegador (pygbag / emscripten) no hay Vosk ni PyAudio; el reconocimiento de voz
usa Web Speech API vía web_speech.py (Chrome/Edge, permiso de micrófono).
"""
import sys

IS_WEB = sys.platform == "emscripten"

IS_MOBILE = False
WEB_SPEECH_AVAILABLE = True

if IS_WEB:
    try:
        import js  # type: ignore
        _ua = str(getattr(js.navigator, "userAgent", "") or "").lower()
        IS_MOBILE = any(k in _ua for k in ("iphone", "ipad", "android", "mobile", "ipod"))
    except Exception:
        pass
    try:
        import js  # type: ignore
        _SR = getattr(js.window, "webkitSpeechRecognition", None) or getattr(
            js.window, "SpeechRecognition", None
        )
        WEB_SPEECH_AVAILABLE = _SR is not None
    except Exception:
        WEB_SPEECH_AVAILABLE = False


def _vosk_audio_available():
    if IS_WEB:
        return False
    try:
        import pyaudio  # noqa: F401
        from vosk import Model  # noqa: F401
        return True
    except ImportError:
        return False


AUDIO_AVAILABLE = _vosk_audio_available()

# Alias fonéticos: errores habituales del STT → comando correcto (ya normalizado)
_PHONETIC_ALIASES = {
    "sombria": "sombra", "sombrias": "sombra", "sombras": "sombra",
    "hecho": "eco", "equo": "eco", "ecos": "eco",
    "luces": "luz", "luce": "luz",
    "izquierdo": "izquierda", "derecho": "derecha",
    "detente": "detenerse",
    "ceros": "cero",
    "grifo": "grito", "grite": "grito",
    "fuegos": "fuego", "fuerte": "fuego",
    "para": "parar", "parece": "parar",
    "quiero": "quieto",
    "esperar": "espera",
    "camina": "caminar", "corriendo": "correr",
    "agachar": "agacharse", "levantar": "levantarse",
    "salte": "salir", "sal": "salir",
}


def normalize_voice_text(text) -> str:
    """
    Minúsculas, quita puntuación típica del STT y unifica tildes.
    Mejora el emparejado con comandos tanto en navegador (Web Speech) como con Vosk.
    """
    if not text:
        return ""
    t = str(text).lower().strip()
    for ch in ".,;:!?¿¡\"'·":
        t = t.replace(ch, " ")
    while "  " in t:
        t = t.replace("  ", " ")
    for a, b in (
        ("á", "a"),
        ("é", "e"),
        ("í", "i"),
        ("ó", "o"),
        ("ú", "u"),
        ("ü", "u"),
    ):
        t = t.replace(a, b)
    return t.strip()


def is_word_in_text(word: str, text: str) -> bool:
    """Word boundary matching: multi-word commands use substring,
    single-word commands require an exact word match to avoid
    false positives like 'eco' inside 'economia'."""
    if " " in word:
        return word in text
    return word in text.split()


def apply_phonetic_aliases(text: str) -> str:
    """Reemplaza errores típicos del STT con el comando correcto.
    Recibe texto ya normalizado (sin tildes, minúsculas)."""
    words = text.split()
    return " ".join(_PHONETIC_ALIASES.get(w, w) for w in words)
