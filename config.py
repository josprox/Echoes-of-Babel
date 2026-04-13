# config.py
import os

# Configuraciones de Pantalla (Full HD por defecto para inmersión)
SCREEN_WIDTH = 1920
SCREEN_HEIGHT = 1080
FPS = 60
TITLE = "Echoes of Babel: La Sintaxis de Dios"

# Configuraciones del MUNDO
WORLD_WIDTH = 3000
WORLD_HEIGHT = 3000

# Definición de Colores (RGB)
BLACK = (5, 5, 5)        # Oscuridad casi total
WHITE = (240, 240, 240)
RED_BLOOD = (180, 0, 0)  # Color sangre
DARK_GRAY = (20, 20, 20)
WALL_COLOR = (40, 40, 50) 
LIGHT_BLUE = (100, 200, 255)
YELLOW_ICON = (255, 200, 50) 
GLITCH_COLOR = (0, 255, 255) 
GREEN_GLOW = (50, 255, 50)   

# --- COLORES DE LA INTERFAZ NARRATIVA ---
TERMINAL_GREEN = (0, 255, 100)
TERMINAL_AMBER = (255, 180, 0)
HEX_CYAN = (0, 255, 255)

# --- COLORES DE PAUSA Y GUARDADO ---
PAUSE_OVERLAY = (0, 0, 0, 230)
SLOT_EMPTY = (50, 50, 50)
SLOT_FILLED = (0, 100, 200)
SLOT_SELECTED = (200, 200, 200)
SLOT_WARNING = (200, 50, 0)

# Velocidades
SPEED_SLOW = 4.0
SPEED_WALK = 9.5
SPEED_RUN = 15.0
TRANSITION_SPEED = 9 

# Estados del Juego
STATE_BOOT = "boot"             # Secuencia de carga
STATE_WARNING = "warning"       # Pantalla de audífonos
STATE_MENU = "menu"             # Menú principal
STATE_LEVEL_ZERO = "level_zero" # PRÓLOGO
STATE_DEMO = "demo"             # Área libre (demo)
STATE_LEVEL_1 = "level_1"       # Nivel 1: La Cámara Anecoica
STATE_LEVEL_2 = "level_2"       # Nivel 2: El Pabellón de los Susurros
STATE_LEVEL_3 = "level_3"       # Nivel 3: La Fundición de Palabras
STATE_LEVEL_4 = "level_4"       # Nivel 4: El Pozo (Final)
STATE_DEMO_END = "demo_end"     # Fin de la demo (cartel)
STATE_RETRY = "retry"           # Pantalla de muerte/reintento
STATE_QUIT = "quit"             # Salir

# Solo estos niveles forman la demo jugable actual
DEMO_PLAY_STATES = frozenset({STATE_LEVEL_1, STATE_LEVEL_2})

# --- Web (pygbag): Google Speech-to-Text vía servidor Node (carpeta web/) ---
# Vacío → solo Web Speech API del navegador. Con URL → el juego envía audio al POST /api/transcribe
# (la clave JSON de Google va solo en el servidor; el navegador no la ve).
_WEB_STT_FROM_ENV = (os.environ.get("ECHOES_STT_URL", "") or "").strip()
# Pon aquí la URL si no usas entorno (ej. mismo PC: "http://127.0.0.1:3000/api/transcribe"):
_WEB_STT_MANUAL = ""
WEB_SPEECH_TO_TEXT_URL = (_WEB_STT_MANUAL or _WEB_STT_FROM_ENV).strip()