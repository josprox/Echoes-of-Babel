# level_base.py
# Clase base reutilizable para todos los niveles de gameplay de Echoes of Babel.
# Cada nivel concreto solo necesita sobreescribir las constantes de clase.

import pygame
import config
import threading
import queue
import time
import random
import database
import math
import array
import json
import os
import sys
from platform_compat import AUDIO_AVAILABLE, IS_WEB, IS_MOBILE, normalize_voice_text, is_word_in_text, apply_phonetic_aliases
from scenes import Scene, CURRENT_SESSION
from entities import Player

def resource_path(relative_path):
    """ Obtiene la ruta absoluta al recurso, compatible con PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

if AUDIO_AVAILABLE:
    import pyaudio
    from vosk import Model, KaldiRecognizer


# Frases largas primero para que el emparejado no caiga en subcadenas ("izquierda" vs "gira izquierda").
_GRAMMAR_TOKENS = [
    "cambiar a sombra", "cambiar a cero",
    "gira izquierda", "gira derecha", "media vuelta",
    "detenerse", "levantarse", "agacharse",
    "frenar", "detener",
    "adelante", "retroceder", "continuar", "seguir",
    "avanzar", "escuchar", "silencio",
    "izquierda", "derecha", "arriba", "abajo",
    "caminar", "correr", "corre", "parar", "lento", "quieto", "espera", "alto",
    "atras", "atras", "despacio", "rapido",
    "izquierda", "derecha", "arriba", "abajo", "norte", "sur", "este", "oeste",
    "pie", "eco", "gritar", "grito", "pulso", "fuego", "luz", "menu", "salir", "guardar", "siguiente",
    "sombra", "cero",
]
_GRAMMAR = json.dumps(_GRAMMAR_TOKENS + ["[unk]"])

_CMD_LIST = sorted(set(_GRAMMAR_TOKENS), key=len, reverse=True)

_VOICE_NORM = {
    "atras": "atrás",
    "rapido": "correr",
    "corre": "correr",
    "despacio": "lento",
    "norte": "arriba",
    "sur": "abajo",
    "este": "derecha",
    "oeste": "izquierda",
    "frenar": "parar",
    "detener": "parar",
    "deten": "parar",
}


def _match_voice_command(text):
    if not text:
        return None
    t = apply_phonetic_aliases(normalize_voice_text(text))
    for cmd in _CMD_LIST:
        nc = normalize_voice_text(cmd)
        if is_word_in_text(nc, t):
            return _VOICE_NORM.get(cmd, cmd)
    return None


class BaseLevelScene(Scene):
    """
    Clase base para todos los niveles de gameplay.
    Subclases deben sobreescribir estas constantes de clase:

      LEVEL_TITLE     str    – Nombre del sector mostrado en HUD
      NEXT_STATE      str    – Estado al que se transiciona al salir por el portal
      WORLD_WIDTH/H   int    – Dimensiones del mundo en píxeles
      SPAWN_X/Y       int    – Posición inicial del jugador
      BG_COLOR        tuple  – Color de fondo (R,G,B)
      GRID_COLOR      tuple  – Color de la cuadrícula de fondo
      THEME_COLOR     tuple  – Color principal del nivel (HUD, portal)
      EXIT_RECT_DEF   tuple  – (x, y, w, h) del portal de salida en coordenadas mundo
      HOSTILE_FORM    str    – Forma del jugador que protege de fantasmas hostiles
                               ("cero" o "sombra")
      INTRO_LINES     list   – Líneas de texto narrativo al inicio del nivel
      GHOSTS_CONFIG   list   – Lista de dicts: {x, y, hostile, phrases}
    """

    # --- Configuración por defecto (sobreescribir en subclases) ---
    LEVEL_TITLE    = "SECTOR DESCONOCIDO"
    NEXT_STATE     = config.STATE_MENU
    WORLD_WIDTH    = 3000
    WORLD_HEIGHT   = 3000
    SPAWN_X        = 300
    SPAWN_Y        = 1500
    BG_COLOR       = (5, 5, 8)
    GRID_COLOR     = (20, 25, 20)
    THEME_COLOR    = (0, 200, 100)
    EXIT_RECT_DEF  = (2700, 1400, 200, 200)
    HOSTILE_FORM      = "cero"
    INTRO_LINES       = ["NUEVO SECTOR"]
    GHOSTS_CONFIG     = []
    LORE_LOGS         = []   # [{"x", "y", "title", "lines": [str,...]}]
    OYENTE_DETECTION  = False  # True → hostiles detectan al jugador por sonido/movimiento
    ROOMS_DEF        = []   # [(x,y,w,h)] — áreas de suelo/habitación (visual)
    WALLS_DEF        = []   # [(x,y,h,w)] — bloques sólidos (visuales + colisión)
    ROOM_FLOOR_COLOR = None # None = auto-derivado del BG_COLOR
    WALL_BLOCK_COLOR = None # None = auto-derivado del THEME_COLOR
    LEVEL_STATE      = config.STATE_LEVEL_1   # Estado de escena de este nivel (sobreescribir)
    SAVE_PROGRESS    = 10                      # % de progreso registrado al guardar aquí

    # Controles táctiles – zonas en coordenadas lógicas (1920×1080)
    _DPAD_CX, _DPAD_CY, _DPAD_R = 220, 840, 170
    _DPAD_DEAD = 45
    _ACT_BTNS = [
        ("eco",  (1480, 850, 190, 110)),
        ("form", (1700, 850, 200, 110)),
        ("fire", (1480, 720, 190, 110)),
        ("menu", (1700, 720, 200, 110)),
    ]

    def __init__(self, screen):
        super().__init__(screen)

        self.world_width  = self.WORLD_WIDTH
        self.world_height = self.WORLD_HEIGHT
        config.WORLD_WIDTH = self.world_width
        config.WORLD_HEIGHT = self.world_height

        # Jugador
        self.player = Player(self.SPAWN_X, self.SPAWN_Y)

        # Portal de salida
        self.exit_rect    = pygame.Rect(*self.EXIT_RECT_DEF)
        self.exit_reached = False
        self.transition_timer = 45

        # Fantasmas: copia de config + estado dinámico
        self.ghosts = []
        for g in self.GHOSTS_CONFIG:
            self.ghosts.append({
                "x":           g["x"],
                "y":           g["y"],
                "hostile":     g.get("hostile", False),
                "phrases":     g.get("phrases", ["..."]),
                "phrase":      "",
                "timer":       0,
                "drift_x":     random.uniform(-0.4, 0.4),
                "drift_y":     random.uniform(-0.4, 0.4),
                "alert":       0,   # nivel de alerta: 0-100
                "alerted":     False,
                "hp":          100,  # salud del fantasma
                "chasing":     False,
                "chase_speed": 1.4 if g.get("hostile", False) else 0.0,
            })

        # Registros de lore (copias independientes con estado de lectura)
        self.lore_items = [{**l, "read": False, "nearby": False}
                          for l in self.LORE_LOGS]
        self.active_lore = None   # dict del log actualmente mostrado en pantalla

        # Vidas y salud
        self.lives            = CURRENT_SESSION.get("lives", 3)
        self.invincible_timer = 0   # frames de invencibilidad post-golpe
        self.death_flash      = 0   # frames de animación de muerte/respawn

        # Cargar datos de guardado si el jugador reanuda partida
        if CURRENT_SESSION.get("should_load"):
            saved = database.load_game(CURRENT_SESSION["slot"])
            if saved["exists"]:
                self.player.x         = saved["x"]
                self.player.y         = saved["y"]
                self.player.char_type = saved["char_type"]
                self.player.hp        = max(1, min(100, saved["hp"]))
                self.camera_x = float(max(0, self.player.x - config.SCREEN_WIDTH  // 2))
                self.camera_y = float(max(0, self.player.y - config.SCREEN_HEIGHT // 2))
            CURRENT_SESSION["should_load"] = False
        self.camera_x = float(max(0, self.SPAWN_X - config.SCREEN_WIDTH  // 2))
        self.camera_y = float(max(0, self.SPAWN_Y - config.SCREEN_HEIGHT // 2))

        # Efectos visuales
        self.particles = []
        self.pulses    = []

        # Rastro de huellas del jugador (world_x, world_y, age)
        self.footprints       = []
        self._footprint_timer = 0

        # Geometría del nivel (habitaciones y obstáculos)
        self.room_rects = [pygame.Rect(*r) for r in self.ROOMS_DEF]
        self.wall_rects = [pygame.Rect(*w) for w in self.WALLS_DEF]
        _bg = self.BG_COLOR
        _tc = self.THEME_COLOR
        self._room_floor = self.ROOM_FLOOR_COLOR or (
            min(255, _bg[0] + 12), min(255, _bg[1] + 12), min(255, _bg[2] + 18))
        self._wall_block = self.WALL_BLOCK_COLOR or (
            min(255, _tc[0] // 5 + 26), min(255, _tc[1] // 5 + 26), min(255, _tc[2] // 5 + 26))

        # --- Precomputar decoraciones visuales de habitaciones (deterministas) ---
        self._room_glows  = []   # (world_x, world_y)
        self._room_stains = []   # (world_x, world_y, radius)
        for _ri, _room in enumerate(self.room_rects):
            self._room_glows.append((_room.centerx, _room.centery))
            if _room.width > 320:
                self._room_glows.append((_room.x + _room.width // 3,     _room.centery))
                self._room_glows.append((_room.x + 2 * _room.width // 3, _room.centery))
            if _room.height > 320:
                self._room_glows.append((_room.centerx, _room.y + _room.height // 3))
                self._room_glows.append((_room.centerx, _room.y + 2 * _room.height // 3))
            _rng = random.Random(_ri * 1337 + _room.x)
            _n   = min(5, max(1, _room.width * _room.height // 65000))
            for _ in range(_n):
                _sx = _room.x + _rng.randint(28, max(29, _room.width  - 28))
                _sy = _room.y + _rng.randint(28, max(29, _room.height - 28))
                _r  = _rng.randint(10, 26)
                self._room_stains.append((_sx, _sy, _r))

        # Mecánicas de visión / castigo
        self.base_vision      = 80
        self.vision_radius    = self.base_vision
        self.light_timer      = 0
        self.punishment_mode  = 0
        self.repetition_count = 0
        self.last_cmd_str     = ""
        self.last_cmd_display = ""
        self.saving_timer     = 0
        self.intro_timer      = 90

        # Sonido de ecolocalización
        self.echo_sound = self._generate_ping_sound()

        # Cola de comandos de voz + crucero (sigue andando hasta parar)
        self.command_queue = queue.Queue()
        self.audio_running = False
        self.voice_move_forward = False
        self.voice_move_backward = False
        self._voice_debounce_t = 0.0
        self._voice_debounce_cmd = None
        if AUDIO_AVAILABLE:
            self.audio_running = True
            threading.Thread(target=self._listener, daemon=True).start()

        # Controles táctiles (móvil)
        self._touch_move_dir = None
        self._touch_move_finger = None
        self._touch_overlay = None
        if IS_WEB and IS_MOBILE:
            self._touch_overlay = self._create_touch_overlay()

        # Punto de control inicial
        self.save_checkpoint()

    def save_checkpoint(self):
        """Guarda el estado actual como punto de control (Slot 0)."""
        import database
        database.save_game(database.CHECKPOINT_SLOT, 
                          getattr(self, "SAVE_PROGRESS", 0),
                          self.player.x, self.player.y, self.player.char_type,
                          hp=100, current_level=self.LEVEL_STATE)
        self.last_cmd_display = "PUNTO DE CONTROL GUARDADO"
        self.saving_timer = 90

    # ------------------------------------------------------------------ #
    #  Touch (mobile web)                                                  #
    # ------------------------------------------------------------------ #

    def _create_touch_overlay(self):
        overlay = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
        cx, cy, r = self._DPAD_CX, self._DPAD_CY, self._DPAD_R
        tc = self.THEME_COLOR

        pygame.draw.circle(overlay, (255, 255, 255, 22), (cx, cy), r)
        pygame.draw.circle(overlay, (255, 255, 255, 55), (cx, cy), r, 3)

        sz = 30
        for _ddx, _ddy, pts in [
            (0, -1, [(cx, cy - r + 28), (cx - sz, cy - 55), (cx + sz, cy - 55)]),
            (0,  1, [(cx, cy + r - 28), (cx - sz, cy + 55), (cx + sz, cy + 55)]),
            (-1, 0, [(cx - r + 28, cy), (cx - 55, cy - sz), (cx - 55, cy + sz)]),
            ( 1, 0, [(cx + r - 28, cy), (cx + 55, cy - sz), (cx + 55, cy + sz)]),
        ]:
            pygame.draw.polygon(overlay, (*tc, 90), pts)

        try:
            btn_font = pygame.font.Font(None, 40)
        except Exception:
            btn_font = self.font_small
        labels = {"eco": "ECO", "form": "FORMA", "fire": "FUEGO", "menu": "MENÚ"}
        for name, rect_def in self._ACT_BTNS:
            br = pygame.Rect(*rect_def)
            pygame.draw.rect(overlay, (255, 255, 255, 22), br, border_radius=14)
            pygame.draw.rect(overlay, (255, 255, 255, 55), br, 2, border_radius=14)
            txt = btn_font.render(labels.get(name, name), True, tc)
            overlay.blit(txt, (br.centerx - txt.get_width() // 2,
                               br.centery - txt.get_height() // 2))
        return overlay

    def _on_touch_down(self, lx, ly, finger_id):
        dx = lx - self._DPAD_CX
        dy = ly - self._DPAD_CY
        dist = (dx * dx + dy * dy) ** 0.5
        if dist < self._DPAD_R:
            self._touch_move_finger = finger_id
            if dist < self._DPAD_DEAD:
                self._touch_move_dir = None
                self.player.stop()
            elif abs(dx) > abs(dy):
                self._touch_move_dir = (1 if dx > 0 else -1, 0)
            else:
                self._touch_move_dir = (0, 1 if dy > 0 else -1)
            return
        for name, rect_def in self._ACT_BTNS:
            br = pygame.Rect(*rect_def)
            if br.collidepoint(int(lx), int(ly)):
                if name == "eco":
                    if self.player.char_type == "cero":
                        self.trigger_echo()
                    else:
                        self.last_cmd_display = "SOLO CERO USA ECO"
                elif name == "form":
                    new_form = "sombra" if self.player.char_type == "cero" else "cero"
                    self.execute_command(f"cambiar a {new_form}")
                elif name == "fire":
                    self.execute_command("fuego")
                elif name == "menu":
                    self.audio_running = False
                    self.change_scene(config.STATE_MENU)
                return

    def _on_touch_move(self, lx, ly, finger_id):
        if finger_id != self._touch_move_finger:
            return
        dx = lx - self._DPAD_CX
        dy = ly - self._DPAD_CY
        dist = (dx * dx + dy * dy) ** 0.5
        if dist < self._DPAD_DEAD:
            self._touch_move_dir = None
        elif abs(dx) > abs(dy):
            self._touch_move_dir = (1 if dx > 0 else -1, 0)
        else:
            self._touch_move_dir = (0, 1 if dy > 0 else -1)

    def _on_touch_up(self, finger_id):
        if finger_id == self._touch_move_finger:
            self._touch_move_finger = None
            self._touch_move_dir = None
            if not self.voice_move_forward and not self.voice_move_backward:
                self.player.stop()

    def _draw_touch_controls(self):
        if not (IS_WEB and IS_MOBILE) or self._touch_overlay is None:
            return
        self.screen.blit(self._touch_overlay, (0, 0))
        if self._touch_move_dir is not None:
            ddx, ddy = self._touch_move_dir
            hx = self._DPAD_CX + ddx * 85
            hy = self._DPAD_CY + ddy * 85
            hs = pygame.Surface((86, 86), pygame.SRCALPHA)
            pygame.draw.circle(hs, (*self.THEME_COLOR, 75), (43, 43), 42)
            self.screen.blit(hs, (int(hx) - 43, int(hy) - 43))

    # ------------------------------------------------------------------ #
    #  Audio                                                               #
    # ------------------------------------------------------------------ #

    def _generate_ping_sound(self):
        if not pygame.mixer.get_init():
            return None
        sr = 44100
        buf = array.array('h', [0] * (sr // 2))
        for i in range(sr // 2):
            t = i / sr
            buf[i] = int(32767.0 * math.sin(2 * math.pi * 800 * t) * math.exp(-6 * t))
        return pygame.mixer.Sound(buffer=buf)

    def _voice_emit(self, cmd, *, is_final):
        if not cmd:
            return
        now = time.time()
        gap = 0.12 if is_final else 0.38
        if cmd == self._voice_debounce_cmd and (now - self._voice_debounce_t) < gap:
            return
        self._voice_debounce_t = now
        self._voice_debounce_cmd = cmd
        self.command_queue.put(cmd)

    def _listener(self):
        while self.audio_running:
            stream = p = None
            try:
                model_path = resource_path("model")
                model = Model(model_path)
                rec = KaldiRecognizer(model, 16000, _GRAMMAR)
                p = pyaudio.PyAudio()
                stream = p.open(
                    format=pyaudio.paInt16, channels=1, rate=16000,
                    input=True, frames_per_buffer=1024)
                stream.start_stream()
                while self.audio_running:
                    data = stream.read(1024, exception_on_overflow=False)
                    if rec.AcceptWaveform(data):
                        res = json.loads(rec.Result())
                        txt = (res.get("text") or "").strip()
                        cmd = _match_voice_command(txt)
                        if cmd:
                            self._voice_emit(cmd, is_final=True)
                    else:
                        pr = json.loads(rec.PartialResult())
                        txt = (pr.get("partial") or "").strip()
                        cmd = _match_voice_command(txt)
                        if cmd:
                            self._voice_emit(cmd, is_final=False)
            except Exception:
                time.sleep(0.5)
            finally:
                if stream:
                    try: stream.stop_stream(); stream.close()
                    except: pass
                if p:
                    try: p.terminate()
                    except: pass

    # ------------------------------------------------------------------ #
    #  Mecánicas de juego                                                  #
    # ------------------------------------------------------------------ #

    def trigger_echo(self):
        """Ecolocalización: ping de audio 3D + onda visual (funciona aunque no haya entidades)."""
        if self.echo_sound is None:
            # Sin mixer: dibujamos la onda visual igualmente
            col = getattr(self, "pulse_echo_color", None) or self.THEME_COLOR
            self.pulses.append({
                "x": self.player.x, "y": self.player.y,
                "radius": 0, "max_radius": 800,
                "color": col
            })
            return
        if self.ghosts:
            nearest = min(self.ghosts, key=lambda g: math.hypot(
                g["x"] - self.player.x, g["y"] - self.player.y))
            dx = nearest["x"] - self.player.x
            dy = nearest["y"] - self.player.y
            angle = math.atan2(dy, dx)
            pan   = math.cos(angle)
            vol_l = max(0.1, min(1.0, 1.0 - max(0, pan) + 0.2))
            vol_r = max(0.1, min(1.0, 1.0 + min(0, pan) + 0.2))
            ch = self.echo_sound.play()
            if ch:
                ch.set_volume(vol_l, vol_r)
        else:
            self.echo_sound.play()
        col = getattr(self, "pulse_echo_color", None) or self.THEME_COLOR
        self.pulses.append({
            "x": self.player.x, "y": self.player.y,
            "radius": 0, "max_radius": 800,
            "color": col
        })

    def trigger_punishment(self):
        """Daña al jugador: reduce HP, shake de cámara, reduce visión."""
        if self.invincible_timer > 0:
            return   # Sin daño durante ventana de invencibilidad
        self.punishment_mode  = 90
        self.repetition_count = 0
        self.vision_radius    = 20
        self.light_timer      = 0
        self.invincible_timer = 120   # 2 s de gracia post-golpe
        self.player.hp        = max(0, self.player.hp - 25)

    def _resync_voice_heading(self):
        if self.voice_move_forward:
            fx, fy = self.player.facing_x, self.player.facing_y
            if fx == 0 and fy == 0:
                fx, fy = 0, 1
            self.player.set_direction(fx, fy)
        elif self.voice_move_backward:
            fx, fy = self.player.facing_x, self.player.facing_y
            if fx == 0 and fy == 0:
                fx, fy = 0, 1
            self.player.set_direction(-fx, -fy)

    def execute_command(self, cmd):
        """Despacha un comando de voz al estado del juego."""
        if cmd == "cero":
            cmd = "cambiar a cero"

        ignore = {
            "arriba", "abajo", "izquierda", "derecha", "parar", "detenerse",
            "caminar", "correr", "agacharse", "levantarse", "pie",
            "eco", "lento", "guardar", "siguiente",
            "avanzar", "adelante", "continuar", "seguir",
            "retroceder", "atrás", "atras",
            "escuchar", "silencio", "sombra",
            "alto", "quieto", "espera",
            "gira izquierda", "gira derecha", "media vuelta",
            "despacio", "rapido", "corre",
            "cambiar a cero", "cambiar a sombra",
        }

        if cmd not in ignore:
            if cmd == self.last_cmd_str:
                self.repetition_count += 1
            else:
                self.repetition_count = 1
                self.last_cmd_str = cmd
            if self.repetition_count >= 4:
                self.trigger_punishment()
                self.last_cmd_display = "¡SOBRECARGA!"
                return

        self.last_cmd_display = cmd.upper()

        # Giros (voz)
        if cmd == "gira izquierda":
            self.player.turn_facing_left()
            self._resync_voice_heading()
        elif cmd == "gira derecha":
            self.player.turn_facing_right()
            self._resync_voice_heading()
        elif cmd == "media vuelta":
            self.player.turn_around()
            self._resync_voice_heading()

        # Movimiento cardinal (Crucero Persistente)
        elif cmd in ("arriba", "norte"):
            self.voice_move_forward = True
            self.voice_move_backward = False
            self.player.set_facing(0, -1)
            self._resync_voice_heading()
        elif cmd in ("abajo", "sur"):
            self.voice_move_forward = True
            self.voice_move_backward = False
            self.player.set_facing(0, 1)
            self._resync_voice_heading()
        elif cmd in ("derecha", "este"):
            self.voice_move_forward = True
            self.voice_move_backward = False
            self.player.set_facing(1, 0)
            self._resync_voice_heading()
        elif cmd in ("izquierda", "oeste"):
            self.voice_move_forward = True
            self.voice_move_backward = False
            self.player.set_facing(-1, 0)
            self._resync_voice_heading()

        # Crucero: sigue avanzando / retrocediendo hasta PARAR o teclas
        elif cmd in ("avanzar", "adelante", "continuar", "seguir"):
            self.voice_move_forward = True
            self.voice_move_backward = False
            fx, fy = self.player.facing_x, self.player.facing_y
            if fx == 0 and fy == 0:
                fx, fy = 0, 1
            self.player.set_direction(fx, fy)
        elif cmd in ("retroceder", "atrás"):
            self.voice_move_forward = False
            self.voice_move_backward = True
            fx, fy = self.player.facing_x, self.player.facing_y
            if fx == 0 and fy == 0:
                fx, fy = 0, 1
            self.player.set_direction(-fx, -fy)

        elif cmd in ("parar", "detenerse", "alto", "quieto", "espera"):
            self.voice_move_forward = False
            self.voice_move_backward = False
            self.player.stop()
        elif cmd == "correr":
            self.player.set_speed_mode("correr")
        elif cmd == "caminar":
            self.player.set_speed_mode("caminar")
        elif cmd in ("lento", "despacio"):
            self.player.set_speed_mode("lento")
        elif cmd == "rapido":
            self.player.set_speed_mode("correr")
        elif cmd == "agacharse":
            self.player.crouch()
        elif cmd in ("levantarse", "pie"):
            self.player.stand_up()

        # Habilidades
        elif cmd == "eco":
            if self.player.char_type == "cero":
                self.trigger_echo()
            else:
                self.last_cmd_display = "SOLO CERO USA ECO"

        elif cmd in ("sombra", "cambiar a sombra"):
            self.player.set_character("sombra")
            self.particles.append({
                "x": self.player.x, "y": self.player.y,
                "vx": 0, "vy": 0, "life": 60, "size": 80,
                "color": (120, 0, 0), "type": "morph"
            })

        elif cmd == "cambiar a cero":
            self.player.set_character("cero")
            self.particles.append({
                "x": self.player.x, "y": self.player.y,
                "vx": 0, "vy": 0, "life": 60, "size": 80,
                "color": (0, 180, 255), "type": "morph"
            })

        elif cmd in ("gritar", "grito"):
            # Llama la atención de TODOS los fantasmas cercanos
            self.active_lore = None # Cerrar lore si grita
            self.player.noise_timer = 180 # 3 segundos de ruido
            self.trigger_echo() # Pulso visual
            self.last_cmd_display = "¡GRITANDO!"
            # Lógica de atracción para fantasmas
            for g in self.ghosts:
                if g["hostile"]:
                    g["chasing"] = True

        elif cmd == "pulso":
            # Eco avanzado que dura más e ignora niebla
            self.trigger_echo()
            self.pulse_timer = 240 # Efecto visual extendido
            self.last_cmd_display = "PULSO DE ALTA FRECUENCIA"

        elif cmd == "luz":
            self.light_timer = 200

        elif cmd == "fuego":
            for _ in range(40):
                angle = random.uniform(0, 6.283)
                spd   = random.uniform(2, 7)
                self.particles.append({
                    "x": self.player.x, "y": self.player.y,
                    "vx": math.cos(angle) * spd, "vy": math.sin(angle) * spd,
                    "life": random.randint(30, 70), "size": random.randint(8, 16),
                    "color": config.RED_BLOOD, "type": "fire"
                })

        # Sistema
        elif cmd == "guardar":
            database.save_game(
                CURRENT_SESSION["slot"], self.SAVE_PROGRESS,
                self.player.x, self.player.y, self.player.char_type,
                self.player.hp, self.LEVEL_STATE)
            self.last_cmd_display = "JUEGO GUARDADO"
            self.saving_timer = 120

        elif cmd == "siguiente":
            self.audio_running = False
            self.change_scene(self.NEXT_STATE)

        elif cmd in ("menu", "salir"):
            self.audio_running = False
            self.change_scene(config.STATE_MENU)

    # ------------------------------------------------------------------ #
    #  Teclado (fallback sin micrófono)                                    #
    # ------------------------------------------------------------------ #

    def process_events(self, events):
        # --- Touch input (mobile web) ---
        if IS_WEB and IS_MOBILE:
            for event in events:
                if hasattr(pygame, "FINGERDOWN") and event.type == pygame.FINGERDOWN:
                    lx = event.x * config.SCREEN_WIDTH
                    ly = event.y * config.SCREEN_HEIGHT
                    self._on_touch_down(lx, ly, getattr(event, "finger_id", 0))
                elif hasattr(pygame, "FINGERMOTION") and event.type == pygame.FINGERMOTION:
                    lx = event.x * config.SCREEN_WIDTH
                    ly = event.y * config.SCREEN_HEIGHT
                    self._on_touch_move(lx, ly, getattr(event, "finger_id", 0))
                elif hasattr(pygame, "FINGERUP") and event.type == pygame.FINGERUP:
                    self._on_touch_up(getattr(event, "finger_id", 0))

        # Prioridad de movimiento: voz crucero > d-pad táctil > teclado
        keys = pygame.key.get_pressed()
        if self.voice_move_forward:
            fx, fy = self.player.facing_x, self.player.facing_y
            if fx == 0 and fy == 0:
                fx, fy = 0, 1
            self.player.set_direction(fx, fy)
        elif self.voice_move_backward:
            fx, fy = self.player.facing_x, self.player.facing_y
            if fx == 0 and fy == 0:
                fx, fy = 0, 1
            self.player.set_direction(-fx, -fy)
        elif self._touch_move_dir is not None:
            tdx, tdy = self._touch_move_dir
            self.player.set_direction(tdx, tdy)
        elif keys[pygame.K_UP]    or keys[pygame.K_w]:
            self.voice_move_forward = False
            self.voice_move_backward = False
            self.player.set_direction(0, -1)
        elif keys[pygame.K_DOWN]  or keys[pygame.K_s]:
            self.voice_move_forward = False
            self.voice_move_backward = False
            self.player.set_direction(0,  1)
        elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            self.voice_move_forward = False
            self.voice_move_backward = False
            self.player.set_direction(1,  0)
        elif keys[pygame.K_LEFT]  or keys[pygame.K_a]:
            self.voice_move_forward = False
            self.voice_move_backward = False
            self.player.set_direction(-1, 0)
        else:
            if not self.voice_move_forward and not self.voice_move_backward:
                self.player.stop()

        for event in events:
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    if self.player.char_type == "cero":
                        self.trigger_echo()
                elif event.key == pygame.K_l:
                    self.light_timer = 200
                elif event.key == pygame.K_f:
                    self.execute_command("fuego")
                elif event.key == pygame.K_TAB:
                    new_form = "sombra" if self.player.char_type == "cero" else "cero"
                    self.execute_command(f"cambiar a {new_form}")
                elif event.key == pygame.K_e:
                    # Abrir / cerrar log de lore cercano
                    if self.active_lore is not None:
                        self.active_lore = None
                    else:
                        for item in self.lore_items:
                            if item["nearby"]:
                                self.active_lore = item
                                item["read"] = True
                                break
                elif event.key == pygame.K_RETURN:
                    if self.active_lore is not None:
                        self.active_lore = None
                    # ENTER ya NO salta al siguiente nivel — el jugador debe llegar al portal
                elif event.key == pygame.K_F5:
                    self.execute_command("guardar")
                elif event.key == pygame.K_ESCAPE:
                    if self.active_lore is not None:
                        self.active_lore = None
                    else:
                        self.audio_running = False
                        self.change_scene(config.STATE_MENU)

    # ------------------------------------------------------------------ #
    #  Update                                                              #
    # ------------------------------------------------------------------ #

    def update(self):
        self.update_fade()

        # Procesar comandos de voz
        while not self.command_queue.empty():
            self.execute_command(self.command_queue.get())

        # Timers de UI
        if self.saving_timer > 0: self.saving_timer -= 1
        if self.intro_timer   > 0: self.intro_timer  -= 1

        # Mover jugador (con colisión de paredes y deslizamiento ROBUSTO)
        prev_x, prev_y = self.player.x, self.player.y
        ph_w, ph_h = 30, 30 # Hitbox un poco más ancha para evitar ghosting
        hw, hh = ph_w // 2, ph_h // 2

        # 1. Intentar mover en X
        new_x = self.player.x + self.player.vx * (config.SPEED_RUN if self.player.speed_mode == "correr" else (config.SPEED_SLOW if self.player.speed_mode == "lento" else config.SPEED_WALK))
        new_x = max(hw + 5, min(new_x, self.world_width - hw - 5))
        
        # Validar suelo (entorno)
        on_floor = False
        for room in self.room_rects:
            if room.collidepoint(new_x, self.player.y):
                on_floor = True
                break
        
        if on_floor:
            # Validar paredes (objetos)
            hit = False
            if self.wall_rects:
                phit = pygame.Rect(int(new_x) - hw, int(self.player.y) - hh, ph_w, ph_h)
                for wall in self.wall_rects:
                    if phit.colliderect(wall):
                        hit = True
                        break
            if not hit:
                self.player.x = new_x

        # 2. Intentar mover en Y
        new_y = self.player.y + self.player.vy * (config.SPEED_RUN if self.player.speed_mode == "correr" else (config.SPEED_SLOW if self.player.speed_mode == "lento" else config.SPEED_WALK))
        new_y = max(hh + 5, min(new_y, self.world_height - hh - 5))
        
        # Validar suelo (entorno)
        on_floor = False
        for room in self.room_rects:
            if room.collidepoint(self.player.x, new_y):
                on_floor = True
                break
        
        if on_floor:
            # Validar paredes (objetos)
            hit = False
            if self.wall_rects:
                phit = pygame.Rect(int(self.player.x) - hw, int(new_y) - hh, ph_w, ph_h)
                for wall in self.wall_rects:
                    if phit.colliderect(wall):
                        hit = True
                        break
            if not hit:
                self.player.y = new_y

        # Actualizar timers de animación y rastro (sin re-mover)
        # Note: we bypass self.player.update() because we did the movement here to handle sliding
        self.player.pulse_timer += 0.1
        if self.player.is_moving:
            self.player.anim_timer += 1

        # --- Lógica de Muerte / Reintento ---
        if self.player.hp <= 0:
            self.audio_running = False
            self.change_scene(config.STATE_RETRY)
            return

        # Lógica de fantasmas
        for g in self.ghosts:
            # --- Daño de partículas de fuego ---
            if g["hostile"] and g["hp"] > 0:
                for p in self.particles:
                    if p["type"] == "fire":
                        if math.hypot(p["x"] - g["x"], p["y"] - g["y"]) < 40:
                            g["hp"] -= 3
                            p["life"] = 0
                if g["hp"] <= 0:
                    g["hp"]      = 0
                    g["hostile"] = False
                    g["chasing"] = False
                    g["drift_x"] = 0
                    g["drift_y"] = 0
                    g["phrase"]  = "...exorcizado..."
                    g["timer"]   = 300
                    continue

            if g["hp"] <= 0:
                continue

            dist = math.hypot(g["x"] - self.player.x, g["y"] - self.player.y)

            # --- Persecución activa ---
            if g["hostile"]:
                if dist < 400:
                    g["chasing"] = True
                elif dist > 620:
                    g["chasing"] = False
                if g["chasing"]:
                    dx = self.player.x - g["x"]
                    dy = self.player.y - g["y"]
                    length = math.hypot(dx, dy) or 1
                    g["x"] += (dx / length) * g["chase_speed"]
                    g["y"] += (dy / length) * g["chase_speed"]
                elif self.player.noise_timer > 0:
                    # Si el jugador gritó, los fantasmas van a su sitio
                    g["chasing"] = True
                    dx = self.player.x - g["x"]
                    dy = self.player.y - g["y"]
                    length = math.hypot(dx, dy) or 1
                    g["x"] += (dx / length) * g["chase_speed"] * 1.5
                    g["y"] += (dy / length) * g["chase_speed"] * 1.5
                else:
                    g["x"] += g["drift_x"]
                    g["y"] += g["drift_y"]
            else:
                g["x"] += g["drift_x"]
                g["y"] += g["drift_y"]

            # Rebotar en bordes
            if not (100 < g["x"] < self.world_width  - 100): g["drift_x"] *= -1
            if not (100 < g["y"] < self.world_height - 100): g["drift_y"] *= -1

            # Frases al acercarse como Sombra
            if self.player.char_type == "sombra" and dist < 300:
                if not g["phrase"] or g["timer"] <= 0:
                    g["phrase"] = random.choice(g["phrases"])
                    g["timer"]  = 220
                else:
                    g["timer"] -= 1
            else:
                if g["timer"] > 0:
                    g["timer"] -= 1
                else:
                    g["phrase"] = ""

            # Daño de fantasma hostil si el jugador no tiene la forma correcta
            if g["hostile"] and dist < 70 and self.player.char_type != self.HOSTILE_FORM:
                self.trigger_punishment()
            elif g["hostile"] and g["chasing"] and dist < 200 and self.player.char_type != self.HOSTILE_FORM:
                if self.invincible_timer == 0 and random.randint(0, 80) == 0:
                    self.trigger_punishment()

            # --- Sistema de detección sonora (Oyentes) ---
            if self.OYENTE_DETECTION and g["hostile"]:
                is_running = self.player.speed_mode == "correr"
                is_moving  = self.player.is_moving
                hear_range = 300 if is_running else (150 if is_moving else 50)
                if dist < hear_range:
                    g["alert"] = min(100, g["alert"] + (4 if is_running else 2))
                else:
                    g["alert"] = max(0, g["alert"] - 1)
                if g["alert"] >= 100 and not g["alerted"]:
                    g["alerted"] = True
                    self.trigger_punishment()
                    self.last_cmd_display = "¡TE DETECTARON!"
                elif g["alert"] < 60:
                    g["alerted"] = False

        # Lore logs: proximidad
        for item in self.lore_items:
            dist_l = math.hypot(item["x"] - self.player.x, item["y"] - self.player.y)
            item["nearby"] = dist_l < 120

        # Detección del portal de salida
        if not self.exit_reached:
            player_hitbox = pygame.Rect(int(self.player.x) - 14,
                                        int(self.player.y) - 14, 28, 28)
            if player_hitbox.colliderect(self.exit_rect):
                self.exit_reached   = True
                self.transition_timer = 120
        else:
            if self.transition_timer > 0:
                self.transition_timer -= 1
            if self.transition_timer <= 0 and self.target_state is None:
                self.audio_running = False
                self.change_scene(self.NEXT_STATE)

        # Visión / luz
        if self.light_timer > 0:
            self.light_timer -= 1
            if self.vision_radius < 350: self.vision_radius += 8
        else:
            if self.vision_radius > self.base_vision:
                self.vision_radius -= 2
            elif self.vision_radius < self.base_vision:
                self.vision_radius  = self.base_vision

        if self.punishment_mode > 0: self.punishment_mode -= 1

        # Invencibilidad post-golpe
        if self.invincible_timer > 0:
            self.invincible_timer -= 1

        # Muerte y respawn
        if self.player.hp <= 0 and self.death_flash == 0:
            self.death_flash          = 90
            self.lives               -= 1
            CURRENT_SESSION["lives"]  = self.lives

        if self.death_flash > 0:
            self.death_flash -= 1
            if self.death_flash == 0:
                if self.lives <= 0:
                    CURRENT_SESSION["lives"] = 3   # reset para próxima partida
                    self.audio_running = False
                    self.change_scene(config.STATE_MENU)
                else:
                    self.player.x         = float(self.SPAWN_X)
                    self.player.y         = float(self.SPAWN_Y)
                    self.player.hp        = 60
                    self.invincible_timer = 180
                    self.punishment_mode  = 0
        shake = random.randint(-15, 15) if self.punishment_mode > 0 else 0
        tx = max(0, min(self.player.x - config.SCREEN_WIDTH  // 2,
                        self.world_width  - config.SCREEN_WIDTH))
        ty = max(0, min(self.player.y - config.SCREEN_HEIGHT // 2,
                        self.world_height - config.SCREEN_HEIGHT))
        self.camera_x += (tx + shake - self.camera_x) * 0.12
        self.camera_y += (ty         - self.camera_y) * 0.12

        # Partículas
        for p in self.particles:
            p["x"] += p["vx"]; p["y"] += p["vy"]
            p["life"] -= 2
            if p["type"] == "fire":
                p["size"] *= 0.95
                p["vy"]   -= 0.1
        self.particles = [p for p in self.particles if p["life"] > 0 and p["size"] > 0.5]

        # Rastro de huellas: registrar posición cada 8 frames si el jugador se mueve
        self._footprint_timer += 1
        if self._footprint_timer >= 8:
            self._footprint_timer = 0
            if self.player.is_moving:
                self.footprints.append([self.player.x, self.player.y, 0])
                if len(self.footprints) > 50:
                    self.footprints.pop(0)
        for fp in self.footprints:
            fp[2] += 1
        self.footprints = [fp for fp in self.footprints if fp[2] < 240]

    # ------------------------------------------------------------------ #
    #  Draw helpers                                                        #
    # ------------------------------------------------------------------ #

    def _draw_ghost(self, g, cam_x, cam_y):
        sx = g["x"] - cam_x
        sy = g["y"] - cam_y
        if not (-120 < sx < config.SCREEN_WIDTH + 120 and
                -120 < sy < config.SCREEN_HEIGHT + 120):
            return  # Fuera de pantalla

        t     = pygame.time.get_ticks() * 0.005
        wobble = int(math.sin(t * 10) * 3)

        body_alpha = 80
        body_color = (255, 60, 60, body_alpha) if g["hostile"] else (150, 255, 200, body_alpha)
        eye_color  = (255, 80, 80)             if g["hostile"] else (80, 220, 120)

        surf = pygame.Surface((160, 160), pygame.SRCALPHA)
        cx, cy = 80, 80
        # Cuerpo fantasmal
        pygame.draw.polygon(surf, body_color, [
            (cx - 20 + wobble, cy - 30),
            (cx + 20 + wobble, cy - 30),
            (cx + 25,          cy + 45),
            (cx - 25,          cy + 45),
        ])
        # Cabeza
        pygame.draw.circle(surf, (*body_color[:3], 120), (cx + wobble, cy - 40), 26)
        # Ojos
        pygame.draw.circle(surf, (0, 0, 0, 220), (cx + wobble - 10, cy - 43), 5)
        pygame.draw.circle(surf, (0, 0, 0, 220), (cx + wobble + 10, cy - 43), 5)
        # Boca
        pygame.draw.ellipse(surf, (0, 0, 0, 200), (cx + wobble - 7, cy - 30, 14, 20))

        self.screen.blit(surf, (int(sx) - 80, int(sy) - 80),
                         special_flags=pygame.BLEND_RGB_ADD)

        # Barra de HP del fantasma (solo si es hostil y tiene <100 HP)
        if g["hostile"] and g["hp"] < 100:
            bw = 44
            bh = 5
            bx = int(sx) - bw // 2
            by = int(sy) - 100
            pygame.draw.rect(self.screen, (60, 0, 0),   (bx, by, bw, bh))
            fill_w = int(bw * g["hp"] / 100)
            bar_col = (220, 50, 50) if g["hp"] < 30 else (200, 120, 20)
            pygame.draw.rect(self.screen, bar_col,          (bx, by, fill_w, bh))
            pygame.draw.rect(self.screen, (140, 140, 140), (bx, by, bw, bh), 1)

        # Indicador de persecución activa
        if g.get("chasing"):
            t2 = (pygame.time.get_ticks() // 300) % 2
            if t2 == 0:
                warn = self.font_small.render("!", True, (255, 50, 50))
                self.screen.blit(warn, (int(sx) - 4, int(sy) - 116))

        if g["phrase"]:
            label = self.font_small.render(g["phrase"], True, eye_color)
            self.screen.blit(label, (int(sx) - label.get_width() // 2, int(sy) - 110))

    def _draw_room_details(self, cam_x, cam_y):
        """Decoraciones ambientales interiores: glows, manchas en suelo, corchetes de esquina."""
        tc  = self.THEME_COLOR
        rf  = self._room_floor
        t   = pygame.time.get_ticks()
        _sr = self.screen.get_rect()

        # 1. Manchas de suelo (óxido/humedad), más oscuras que el suelo
        stain_col = (max(0, rf[0] - 8), max(0, rf[1] - 8), max(0, rf[2] - 8))
        for wx, wy, rad in self._room_stains:
            sx = int(wx - cam_x)
            sy = int(wy - cam_y)
            if not (-50 < sx < config.SCREEN_WIDTH + 50 and
                    -50 < sy < config.SCREEN_HEIGHT + 50):
                continue
            s = pygame.Surface((rad * 2 + 2, int(rad * 1.3) + 2), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (*stain_col, 115), s.get_rect())
            self.screen.blit(s, (sx - rad - 1, sy - int(rad * 0.65) - 1))

        # 2. Glows de ambiente (THEME_COLOR, muy suave, pulsante, BLEND_RGB_ADD)
        for wx, wy in self._room_glows:
            sx = int(wx - cam_x)
            sy = int(wy - cam_y)
            if not (-100 < sx < config.SCREEN_WIDTH + 100 and
                    -100 < sy < config.SCREEN_HEIGHT + 100):
                continue
            pulse = (math.sin(t * 0.0008 + wx * 0.006 + wy * 0.004) + 1) * 0.5
            a = int(7 + 11 * pulse)
            r = int(42 + 20 * pulse)
            s = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*tc, a), (r + 1, r + 1), r)
            self.screen.blit(s, (sx - r - 1, sy - r - 1),
                             special_flags=pygame.BLEND_RGB_ADD)

        # 3. Corchetes de esquina en cada habitación (L de 14px, THEME_COLOR)
        L = 14
        for room in self.room_rects:
            rr = room.move(-cam_x, -cam_y)
            if not _sr.colliderect(rr):
                continue
            for cx, cy, dx, dy in [
                (rr.left,  rr.top,    1,  1),
                (rr.right, rr.top,   -1,  1),
                (rr.left,  rr.bottom, 1, -1),
                (rr.right, rr.bottom,-1, -1),
            ]:
                pygame.draw.line(self.screen, tc, (cx, cy), (cx + dx * L, cy), 1)
                pygame.draw.line(self.screen, tc, (cx, cy), (cx, cy + dy * L), 1)

    def _draw_exit_portal(self, cam_x, cam_y):
        pulse = (math.sin(pygame.time.get_ticks() * 0.004) + 1) * 0.5
        er = self.exit_rect.move(-cam_x, -cam_y)

        # Resplandor exterior
        glow = pygame.Surface((self.exit_rect.width + 60, self.exit_rect.height + 60),
                               pygame.SRCALPHA)
        glow_alpha = int(60 + 120 * pulse)
        pygame.draw.rect(glow, (*self.THEME_COLOR, glow_alpha),
                         glow.get_rect(), border_radius=12)
        self.screen.blit(glow, (er.x - 30, er.y - 30),
                         special_flags=pygame.BLEND_RGB_ADD)

        # Contorno del portal
        pygame.draw.rect(self.screen, self.THEME_COLOR, er, 3, border_radius=6)

        # Relleno semitransparente
        fill = pygame.Surface((er.width, er.height), pygame.SRCALPHA)
        fill.fill((*self.THEME_COLOR, int(30 + 40 * pulse)))
        self.screen.blit(fill, er.topleft)

        # Etiqueta
        label = self.font_small.render("[ SALIDA ]", True, self.THEME_COLOR)
        self.screen.blit(label, (er.centerx - label.get_width() // 2, er.y - 32))

    def _draw_story_panel(self):
        lines = getattr(self, "story_panel_lines", None)
        banner = getattr(self, "unlocks_banner", None)
        if not lines and not banner:
            return
        line_h = 24
        n = len(lines) if lines else 0
        extra = 28 if banner else 0
        box_h = 16 + n * line_h + extra
        box = pygame.Surface((config.SCREEN_WIDTH - 80, box_h), pygame.SRCALPHA)
        box.fill((0, 0, 0, 210))
        bx = (config.SCREEN_WIDTH - box.get_width()) // 2
        by = config.SCREEN_HEIGHT - box_h - 28
        self.screen.blit(box, (bx, by))
        pygame.draw.rect(self.screen, (*self.THEME_COLOR[:3], 200),
                         (bx, by, box.get_width(), box_h), 1, border_radius=4)
        y = by + 10
        if lines:
            for line in lines:
                if line.startswith("ELENA"):
                    col = config.TERMINAL_GREEN
                elif line.startswith("SOMBRA"):
                    col = config.RED_BLOOD
                else:
                    col = config.WHITE
                txt = self.font_small.render(line, True, col)
                self.screen.blit(txt, (bx + 14, y))
                y += line_h
        if banner:
            btxt = self.font_small.render(banner, True, config.HEX_CYAN)
            self.screen.blit(btxt, (bx + 14, y + 2))

    # ------------------------------------------------------------------ #
    #  Draw                                                                #
    # ------------------------------------------------------------------ #

    def draw(self):
        cam_x, cam_y = int(self.camera_x), int(self.camera_y)

        self.screen.fill(self.BG_COLOR)

        # Cuadrícula de fondo
        gs     = 120
        base_x = (cam_x // gs) * gs
        base_y = (cam_y // gs) * gs
        for gx in range(base_x, cam_x + config.SCREEN_WIDTH  + gs, gs):
            pygame.draw.line(self.screen, self.GRID_COLOR,
                             (gx - cam_x, 0), (gx - cam_x, config.SCREEN_HEIGHT))
        for gy in range(base_y, cam_y + config.SCREEN_HEIGHT + gs, gs):
            pygame.draw.line(self.screen, self.GRID_COLOR,
                             (0, gy - cam_y), (config.SCREEN_WIDTH, gy - cam_y))

        # Bordes del mundo
        border = pygame.Rect(-cam_x, -cam_y, self.world_width, self.world_height)
        pygame.draw.rect(self.screen, config.WALL_COLOR, border, 20)

        # Habitaciones (suelos con baldosas estilo level_zero)
        _sr = self.screen.get_rect()
        # Color de línea de baldosa: versión más clara del suelo
        _rf = self._room_floor
        _tile_line = (min(255, _rf[0] + 18), min(255, _rf[1] + 18), min(255, _rf[2] + 18))
        _tile_size = 40
        for room in self.room_rects:
            rr = room.move(-cam_x, -cam_y)
            if not _sr.colliderect(rr):
                continue
            pygame.draw.rect(self.screen, self._room_floor, rr)
            # Grid de baldosas interior
            x0 = rr.left  + ((-cam_x - room.left) % _tile_size)
            y0 = rr.top   + ((-cam_y - room.top)  % _tile_size)
            for gx in range(int(rr.left), rr.right, _tile_size):
                pygame.draw.line(self.screen, _tile_line,
                                 (gx, max(rr.top, 0)), (gx, min(rr.bottom, config.SCREEN_HEIGHT)))
            for gy in range(int(rr.top), rr.bottom, _tile_size):
                pygame.draw.line(self.screen, _tile_line,
                                 (max(rr.left, 0), gy), (min(rr.right, config.SCREEN_WIDTH), gy))
            pygame.draw.rect(self.screen, self.THEME_COLOR, rr, 2)

        # Paredes y obstáculos sólidos
        for wall in self.wall_rects:
            wr = wall.move(-cam_x, -cam_y)
            if _sr.colliderect(wr):
                pygame.draw.rect(self.screen, self._wall_block, wr)
                # Bisel pseudo-3D: borde claro arriba/izquierda, oscuro abajo/derecha
                _wb = self._wall_block
                _lc = (min(255, _wb[0]+40), min(255, _wb[1]+40), min(255, _wb[2]+40))
                _dc = (max(0,   _wb[0]-12), max(0,   _wb[1]-12), max(0,   _wb[2]-12))
                pygame.draw.line(self.screen, _lc, (wr.left,  wr.top),    (wr.right,  wr.top),    2)
                pygame.draw.line(self.screen, _lc, (wr.left,  wr.top),    (wr.left,   wr.bottom), 2)
                pygame.draw.line(self.screen, _dc, (wr.left,  wr.bottom), (wr.right,  wr.bottom), 2)
                pygame.draw.line(self.screen, _dc, (wr.right, wr.top),    (wr.right,  wr.bottom), 2)
                # Línea de panel en el centro de paredes largas (sensación de segmento)
                if wr.width >= 90 and wr.width >= wr.height:
                    _my = wr.top + wr.height // 2
                    pygame.draw.line(self.screen, _lc,
                                     (wr.left + 5, _my), (wr.right - 5, _my), 1)
                elif wr.height >= 90 and wr.height > wr.width:
                    _mx = wr.left + wr.width // 2
                    pygame.draw.line(self.screen, _lc,
                                     (_mx, wr.top + 5), (_mx, wr.bottom - 5), 1)
                pygame.draw.rect(self.screen, self.THEME_COLOR, wr, 1)

        # Detalles ambientales de habitaciones (glows, manchas, esquinas)
        self._draw_room_details(cam_x, cam_y)

        # Lore logs: icono en el mundo
        for item in self.lore_items:
            sx = item["x"] - cam_x
            sy = item["y"] - cam_y
            if not (-80 < sx < config.SCREEN_WIDTH + 80 and
                    -80 < sy < config.SCREEN_HEIGHT + 80):
                continue
            pulse = (math.sin(pygame.time.get_ticks() * 0.006) + 1) * 0.5
            base_col = (80, 80, 80) if item["read"] else (255, 220, 80)
            pygame.draw.rect(self.screen, base_col,
                             (int(sx) - 12, int(sy) - 12, 24, 24), border_radius=4)
            mark = self.font_small.render("L", True, (0, 0, 0))
            self.screen.blit(mark, (int(sx) - mark.get_width() // 2,
                                    int(sy) - mark.get_height() // 2))
            if item["nearby"] and not item["read"]:
                hint_text = self.font_small.render("[ E ] Leer", True, (255, 220, 80))
                hint_text.set_alpha(int(180 + 60 * pulse))
                self.screen.blit(hint_text,
                                 (int(sx) - hint_text.get_width() // 2, int(sy) - 40))
            elif item["nearby"] and item["read"]:
                hint_text = self.font_small.render("[ E ] Releer", True, (140, 140, 80))
                self.screen.blit(hint_text,
                                 (int(sx) - hint_text.get_width() // 2, int(sy) - 40))

        # Portal de salida
        if not self.exit_reached:
            self._draw_exit_portal(cam_x, cam_y)

        # Fantasmas (visibles siempre si son hostiles; solo como Sombra si son pasivos)
        for g in self.ghosts:
            if g["hp"] <= 0:
                fade = pygame.Surface((50, 50), pygame.SRCALPHA)
                pygame.draw.circle(fade, (80, 80, 80, 35), (25, 25), 20)
                self.screen.blit(fade, (int(g["x"] - cam_x) - 25, int(g["y"] - cam_y) - 25))
                continue
            if g["hostile"] or self.player.char_type == "sombra":
                self._draw_ghost(g, cam_x, cam_y)

        # Partículas
        for p in self.particles:
            sz = max(1, int(p["size"]))
            color = p["color"]
            if p["type"] == "fire":
                if   p["life"] > 50: color = (255, 255, 100)
                elif p["life"] > 25: color = (255, 100, 0)
                else:                color = (80, 0, 0)
            surf = pygame.Surface((sz * 2, sz * 2), pygame.SRCALPHA)
            pygame.draw.circle(surf, (*color, 180), (sz, sz), sz)
            self.screen.blit(surf,
                             (p["x"] - cam_x - sz, p["y"] - cam_y - sz),
                             special_flags=pygame.BLEND_RGB_ADD)

        # Jugador
        self.player.draw(self.screen, cam_x, cam_y)

        # Rastro de huellas (dibujamos ANTES de la oscuridad para que solo sean
        # visibles dentro del radio de luz del jugador)
        _tc = self.THEME_COLOR
        for fp in self.footprints:
            fpx = int(fp[0] - cam_x)
            fpy = int(fp[1] - cam_y)
            age  = fp[2]                          # 0..239
            alpha = max(0, 180 - age)             # se desvanece con el tiempo
            radius = max(1, 5 - age // 60)        # empieza en 5px y encoge
            s = pygame.Surface((radius * 2 + 2, radius * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*_tc, alpha), (radius + 1, radius + 1), radius)
            self.screen.blit(s, (fpx - radius - 1, fpy - radius - 1),
                             special_flags=pygame.BLEND_RGB_ADD)

        # Sistema de iluminación (oscuridad con recortes circulares)
        if self.punishment_mode > 0 and self.punishment_mode % 4 < 2:
            # Flash rojo al ser castigado
            self.screen.fill(config.RED_BLOOD)
        else:
            darkness = pygame.Surface(
                (config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
            darkness.fill((0, 0, 0, 245))

            px = int(self.player.x - cam_x)
            py = int(self.player.y - cam_y)
            pygame.draw.circle(darkness, (0, 0, 0, 0), (px, py),
                                int(self.vision_radius))

            # Luz de partículas de fuego
            for p in self.particles:
                if p["type"] == "fire":
                    pygame.draw.circle(darkness, (0, 0, 0, 0),
                                       (int(p["x"] - cam_x), int(p["y"] - cam_y)),
                                       int(p["size"] * 2.5))

            # El portal siempre emite luz
            if not self.exit_reached:
                ex = self.exit_rect.centerx - cam_x
                ey = self.exit_rect.centery - cam_y
                pygame.draw.circle(darkness, (0, 0, 0, 0), (ex, ey), 140)

            # Pulsos de eco atraviesan la oscuridad
            for pulse in self.pulses:
                pygame.draw.circle(darkness, (0, 0, 0, 0),
                                   (int(pulse["x"] - cam_x), int(pulse["y"] - cam_y)),
                                   int(pulse["radius"]))

            # Sombra puede ver a los fantasmas en la oscuridad
            if self.player.char_type == "sombra":
                for g in self.ghosts:
                    pygame.draw.circle(darkness, (0, 0, 0, 0),
                                       (int(g["x"] - cam_x), int(g["y"] - cam_y)), 45)

            self.screen.blit(darkness, (0, 0))

        # Ondas de eco
        for pulse in self.pulses:
            pulse["radius"] += 10
            alpha = max(0, 210 - int(pulse["radius"] * 0.32))
            ws = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
            pygame.draw.circle(ws, (*pulse["color"], alpha),
                               (int(pulse["x"] - cam_x), int(pulse["y"] - cam_y)),
                               int(pulse["radius"]), 4)
            self.screen.blit(ws, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        self.pulses = [p for p in self.pulses if p["radius"] < p["max_radius"]]

        # Overlay de transición al llegar al portal
        if self.exit_reached:
            progress = max(0.0, min(1.0, 1.0 - (self.transition_timer / 45.0)))
            overlay  = pygame.Surface(
                (config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
            overlay.fill((*self.THEME_COLOR, int(255 * progress)))
            self.screen.blit(overlay, (0, 0))
            self.draw_centered_text(self.font_large, "¡SECTOR DESPEJADO!",
                                    config.WHITE, config.SCREEN_WIDTH // 2,
                                    config.SCREEN_HEIGHT // 2)

        # Overlay de muerte / respawn
        if self.death_flash > 0:
            alpha = min(220, int(220 * self.death_flash / 90))
            death_s = pygame.Surface(
                (config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
            death_s.fill((180, 0, 0, alpha))
            self.screen.blit(death_s, (0, 0))
            msg = "SEÑAL PERDIDA" if self.lives > 0 else "MEMORIA CORROMPIDA"
            self.draw_centered_text(self.font_large, msg,
                                    config.WHITE, config.SCREEN_WIDTH // 2,
                                    config.SCREEN_HEIGHT // 2)
            if self.lives > 0:
                self.draw_centered_text(
                    self.font_medium, f"VIDAS RESTANTES: {self.lives}",
                    (255, 180, 180), config.SCREEN_WIDTH // 2,
                    config.SCREEN_HEIGHT // 2 + 80)
            else:
                self.draw_centered_text(
                    self.font_medium, "REGRESANDO AL MENU...",
                    (180, 80, 80), config.SCREEN_WIDTH // 2,
                    config.SCREEN_HEIGHT // 2 + 80)

        # Viñeta ANTES del HUD para que no tape la interfaz
        self.screen.blit(self.vignette_surf, (0, 0))

        self.draw_text_shadow(self.font_small,
                              f"SECTOR: {self.LEVEL_TITLE}", self.THEME_COLOR, 10, 10)
        self.draw_text_shadow(self.font_small,
                              f"CMD: {self.last_cmd_display}", config.LIGHT_BLUE, 10, 40)

        # --- Barra de salud ---
        hp_bar_w = 200
        hp_fill  = int(hp_bar_w * max(0, self.player.hp) / self.player.max_hp)
        hp_bar_y = 70
        pygame.draw.rect(self.screen, (50, 0, 0),     (10, hp_bar_y, hp_bar_w, 16))
        hp_col = (200, 30, 30) if self.player.hp < 30 else (30, 180, 60)
        pygame.draw.rect(self.screen, hp_col,          (10, hp_bar_y, hp_fill, 16))
        pygame.draw.rect(self.screen, (100, 100, 100), (10, hp_bar_y, hp_bar_w, 16), 1)
        hp_lbl = self.font_small.render(
            f"HP {self.player.hp}/{self.player.max_hp}", True, config.WHITE)
        self.screen.blit(hp_lbl, (218, hp_bar_y - 1))
        # Blink de invencibilidad
        if self.invincible_timer > 0 and (self.invincible_timer // 8) % 2 == 0:
            inv_lbl = self.font_small.render("INMUNE", True, (255, 220, 50))
            self.screen.blit(inv_lbl, (310, hp_bar_y - 1))

        # --- Vidas (corazones) ---
        lives_y = 94
        self.draw_text_shadow(self.font_small, "VIDAS", (180, 180, 180), 10, lives_y)
        for i in range(3):
            hx = 82 + i * 28
            col = (220, 50, 50) if i < self.lives else (50, 50, 50)
            pygame.draw.polygon(self.screen, col, [
                (hx,     lives_y + 3),
                (hx + 7, lives_y + 10),
                (hx,     lives_y + 16),
                (hx - 7, lives_y + 10),
            ])
        form_text  = "FORMA: SOMBRA" if self.player.char_type == "sombra" else "FORMA: CERO"
        form_color = config.RED_BLOOD if self.player.char_type == "sombra" else config.LIGHT_BLUE
        self.draw_text_shadow(self.font_small, form_text, form_color,
                              config.SCREEN_WIDTH - 280, 10)

        # Toast de partida guardada
        if self.saving_timer > 0:
            self.saving_timer -= 1
            alpha = min(255, self.saving_timer * 5)
            toast_w, toast_h = 280, 36
            toast_x = config.SCREEN_WIDTH - toast_w - 10
            toast_s = pygame.Surface((toast_w, toast_h), pygame.SRCALPHA)
            toast_s.fill((0, 80, 0, int(alpha * 0.75)))
            self.screen.blit(toast_s, (toast_x, 34))
            save_lbl = self.font_small.render("[ PARTIDA GUARDADA ]", True, (80, 255, 80))
            save_lbl.set_alpha(alpha)
            self.screen.blit(save_lbl, (toast_x + 10, 44))

        # Indicador de teclas (esquina inferior)
        hint = ("Voz: AVANZAR/ADELANTE/SEGUIR (crucero), PARAR/ALTO, GIRA IZQUIERDA/DERECHA, "
                "ARRIBA/ABAJO… · WASD opcional · ESPACIO:ECO · .:SILENCIO(L1) · E · TAB · F · F5 · ESC")
        hint_surf = self.font_small.render(hint, True, (60, 60, 60))
        self.screen.blit(hint_surf, (10, config.SCREEN_HEIGHT - 30))

        # Barra de detección sonora (Oyentes)
        if self.OYENTE_DETECTION:
            max_alert = max((g["alert"] for g in self.ghosts if g["hostile"]), default=0)
            if max_alert > 0:
                bar_w = 220
                bar_x = config.SCREEN_WIDTH // 2 - bar_w // 2
                bar_y = config.SCREEN_HEIGHT - 60
                pygame.draw.rect(self.screen, (40, 0, 0), (bar_x, bar_y, bar_w, 14))
                fill_w = int(bar_w * max_alert / 100)
                bar_col = (180, 0, 0) if max_alert >= 80 else (180, 120, 0)
                pygame.draw.rect(self.screen, bar_col, (bar_x, bar_y, fill_w, 14))
                lbl = self.font_small.render("DETECCIÓN", True, bar_col)
                self.screen.blit(lbl, (bar_x + bar_w + 8, bar_y - 2))

        # Texto introductorio del nivel (desaparece gradualmente)
        if self.intro_timer > 0:
            alpha_val = min(255, self.intro_timer * 4) if self.intro_timer < 60 else 255
            for i, line in enumerate(self.INTRO_LINES):
                txt_surf = self.font_medium.render(line, True, self.THEME_COLOR)
                txt_surf.set_alpha(alpha_val)
                self.screen.blit(
                    txt_surf,
                    (config.SCREEN_WIDTH  // 2 - txt_surf.get_width()  // 2,
                     config.SCREEN_HEIGHT // 3 + i * 52))

        self._draw_story_panel()

        # Overlay de entrada de lore
        if self.active_lore is not None:
            lore = self.active_lore
            ow, oh = 900, 400
            ox = config.SCREEN_WIDTH  // 2 - ow // 2
            oy = config.SCREEN_HEIGHT // 2 - oh // 2
            bg = pygame.Surface((ow, oh), pygame.SRCALPHA)
            bg.fill((5, 5, 10, 230))
            self.screen.blit(bg, (ox, oy))
            pygame.draw.rect(self.screen, config.YELLOW_ICON, (ox, oy, ow, oh), 2, border_radius=6)
            title_surf = self.font_medium.render(lore.get("title", "LOG"), True, config.YELLOW_ICON)
            self.screen.blit(title_surf, (ox + 30, oy + 20))
            pygame.draw.line(self.screen, config.YELLOW_ICON,
                             (ox + 20, oy + 64), (ox + ow - 20, oy + 64), 1)
            for idx, line in enumerate(lore.get("lines", [])):
                txt = self.font_small.render(line, True, config.WHITE)
                self.screen.blit(txt, (ox + 30, oy + 80 + idx * 34))
            close_hint = self.font_small.render("[ E / ENTER / ESC ] Cerrar", True, (100, 100, 100))
            self.screen.blit(close_hint,
                             (ox + ow - close_hint.get_width() - 20, oy + oh - 36))

        self._draw_touch_controls()
        self.draw_fade()
