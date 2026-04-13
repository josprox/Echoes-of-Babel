# scenes.py
import pygame
import config
import time
import random
import threading
import queue
import json
import struct
import math
import array
import os 
import database 
from entities import Player
from platform_compat import AUDIO_AVAILABLE, IS_WEB, IS_MOBILE

if AUDIO_AVAILABLE:
    import pyaudio
    from vosk import Model, KaldiRecognizer

# --- MOTOR DE AUDIO HÍBRIDO ---
class VoiceEngine:
    def __init__(self):
        self.channels = {}
        try:
            pygame.mixer.set_reserved(2)
            self.channels['sombra'] = pygame.mixer.Channel(0)
            self.channels['elena'] = pygame.mixer.Channel(1)
        except:
            print("Error inicializando canales de voz")

        self.sound_cache = {}

    def _generate_noise_sound(self, duration=1.5, pitch=100, volume=0.5, style="shadow"):
        if not pygame.mixer.get_init():
            return None
            
        sample_rate = 44100
        n_samples = int(sample_rate * duration)
        buf = array.array('h', [0] * n_samples)
        
        for i in range(n_samples):
            t = i / sample_rate
            if style == "shadow":
                envelope = 1.0 + 0.5 * math.sin(t * 10) 
                raw_noise = random.uniform(-1, 1)
                saw_wave = (i % int(sample_rate/pitch)) / (sample_rate/pitch) * 2 - 1
                val = (raw_noise * 0.8 + saw_wave * 0.2) * envelope
                val = int(val * 32767 * volume * 0.8) 
            else:
                freq = 400 + math.sin(t * 5) * 50
                sine_wave = math.sin(2 * math.pi * freq * t)
                digital_break = 1.0 if (i % 4000) < 3500 else 0.0
                val = int(sine_wave * 32767 * volume * 0.6 * digital_break)
            buf[i] = max(-32767, min(32767, val))
        return pygame.mixer.Sound(buffer=buf)

    def speak(self, text, character):
        if not pygame.mixer.get_init():
            return
            
        cache_key = f"{character}_generic"
        if cache_key not in self.sound_cache:
            if character == "sombra":
                self.sound_cache[cache_key] = self._generate_noise_sound(1.5, 60, 0.8, "shadow")
            else:
                self.sound_cache[cache_key] = self._generate_noise_sound(0.8, 440, 0.4, "elena")
        
        if not pygame.mixer.get_init():
            return
            
        sound = self.sound_cache[cache_key]
        if character in self.channels:
            vol_var = random.uniform(0.8, 1.0)
            self.channels[character].set_volume(vol_var)
            self.channels[character].play(sound)

voice_engine = None

CURRENT_SESSION = {
    "slot":        1,
    "should_load": False,
    "level_state": "level_1",   # escena a cargar al reanudar partida
    "hp":          100,          # HP cargado de la partida guardada
    "lives":       3,            # vidas persistentes entre niveles
    "loading_target": "level_1",
    "after_warning": None,       # si está seteado, WarningScene va aquí en vez del menú
}

# --- CLASE BASE ---
class Scene:
    def __init__(self, screen):
        global voice_engine
        if voice_engine is None:
            voice_engine = VoiceEngine()
            
        self.screen = screen
        self.update_fonts()
        self.next_state = None
        # En navegador (pygbag) el velo de entrada alpha=255 deja la pantalla negra hasta bajar;
        # SysFont también suele fallar. Sin fundido de entrada en web = contenido visible al instante.
        if IS_WEB:
            self.alpha = 0
            self.fade_state = "IDLE"
        else:
            self.alpha = 255
            self.fade_state = "IN"
        self.target_state = None 
        
        self.fog_particles = []
        n_fog = 14 if IS_WEB else 28
        for _ in range(n_fog):
            self.fog_particles.append(self._create_fog())

        self.vignette_surf = None
        self.noise_surf = None
        self._fog_scratch = None
        self._generate_vignette()
        self._generate_noise()
        self.grid_offset_y = 0

    def update_fonts(self):
        if IS_WEB:
            try:
                if IS_MOBILE:
                    self.font_large = pygame.font.Font(None, 110)
                    self.font_medium = pygame.font.Font(None, 64)
                    self.font_small = pygame.font.Font(None, 46)
                    self.font_sub = pygame.font.Font(None, 48)
                else:
                    self.font_large = pygame.font.Font(None, 72)
                    self.font_medium = pygame.font.Font(None, 40)
                    self.font_small = pygame.font.Font(None, 28)
                    self.font_sub = pygame.font.Font(None, 30)
            except Exception:
                sz = (90, 52, 38, 40) if IS_MOBILE else (70, 36, 22, 26)
                self.font_large = pygame.font.SysFont("arial", sz[0], bold=True)
                self.font_medium = pygame.font.SysFont("arial", sz[1], bold=True)
                self.font_small = pygame.font.SysFont("arial", sz[2], bold=True)
                self.font_sub = pygame.font.SysFont("arial", sz[3], bold=True)
        else:
            self.font_large = pygame.font.SysFont("courier new", 70, bold=True)
            self.font_medium = pygame.font.SysFont("courier new", 36, bold=True)
            self.font_small = pygame.font.SysFont("courier new", 22, bold=True)
            self.font_sub = pygame.font.SysFont("courier new", 26, italic=True, bold=True)

    def _create_fog(self):
        return {
            "x": random.randint(-200, config.SCREEN_WIDTH + 200),
            "y": random.randint(-200, config.SCREEN_HEIGHT + 200),
            "radius": random.randint(200, 600),
            "speed_x": random.uniform(-0.2, 0.2),
            "speed_y": random.uniform(-0.1, 0.1),
            "alpha": random.randint(2, 8)
        }

    def _generate_vignette(self):
        self.vignette_surf = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
        self.vignette_surf.fill((0, 0, 0, 255))
        hole = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
        hole.fill((0, 0, 0, 0))
        pygame.draw.circle(hole, (0, 0, 0, 255), 
                           (config.SCREEN_WIDTH//2, config.SCREEN_HEIGHT//2), 
                           int(config.SCREEN_HEIGHT * 0.65)) 
        self.vignette_surf.blit(hole, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)

    def _generate_noise(self):
        self.noise_surf = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
        n_pts = 900 if IS_WEB else 2400
        for i in range(n_pts):
            x = random.randint(0, config.SCREEN_WIDTH)
            y = random.randint(0, config.SCREEN_HEIGHT)
            alpha = random.randint(10, 60)
            self.noise_surf.set_at((x, y), (200, 200, 200, alpha))

    def update_atmosphere(self):
        for fog in self.fog_particles:
            fog["x"] += fog["speed_x"]
            fog["y"] += fog["speed_y"]
            if fog["x"] < -600 or fog["x"] > config.SCREEN_WIDTH + 600:
                fog["x"] = random.randint(0, config.SCREEN_WIDTH)
            if fog["y"] < -600 or fog["y"] > config.SCREEN_HEIGHT + 600:
                fog["y"] = random.randint(0, config.SCREEN_HEIGHT)

    def draw_atmosphere(self, color_tint=None):
        bg_color = (5, 5, 8) if not color_tint else color_tint
        self.screen.fill(bg_color) 
        self.draw_tech_background()
        W, H = config.SCREEN_WIDTH, config.SCREEN_HEIGHT
        if self._fog_scratch is None or self._fog_scratch.get_size() != (W, H):
            self._fog_scratch = pygame.Surface((W, H), pygame.SRCALPHA)
        self._fog_scratch.fill((0, 0, 0, 0))
        for fog in self.fog_particles:
            x, y = int(fog["x"]), int(fog["y"])
            r = int(fog["radius"])
            a = fog["alpha"]
            col = (0, 0, 0, a) if not color_tint else (30, 0, 0, a)
            pygame.draw.circle(self._fog_scratch, col, (x, y), r)
        self.screen.blit(self._fog_scratch, (0, 0))

        noise_x = random.randint(-50, 50)
        noise_y = random.randint(-50, 50)
        self.screen.blit(self.noise_surf, (noise_x, noise_y), special_flags=pygame.BLEND_RGBA_ADD)

    def draw_centered_text(self, font, text, color, cx, cy, shadow=True, glitch=False):
        surf = font.render(text, True, color)
        rect = surf.get_rect(center=(cx, cy))
        
        if shadow:
            shadow_surf = font.render(text, True, (0,0,0))
            shadow_rect = shadow_surf.get_rect(center=(cx+3, cy+3))
            self.screen.blit(shadow_surf, shadow_rect)
        
        if glitch and random.random() < 0.1:
            off_x = random.randint(-3, 3)
            off_y = random.randint(-3, 3)
            self.screen.blit(surf, (rect.x + off_x, rect.y + off_y))
        else:
            self.screen.blit(surf, rect)

    def draw_text_glitch(self, font, text, x, y, color=(255, 255, 255), intensity=1.0):
        t = pygame.time.get_ticks()
        offset_x = (random.random() - 0.5) * 15 * intensity if intensity > 0.5 else 0
        offset_y = (random.random() - 0.5) * 8 * intensity if intensity > 0.5 else 0
        
        if intensity > 0.1:
            r_surf = font.render(text, True, (255, 0, 0))
            self.screen.blit(r_surf, (x - 5 + offset_x, y + offset_y))
            b_surf = font.render(text, True, (0, 255, 255))
            self.screen.blit(b_surf, (x + 5 - offset_x, y - offset_y))
        
        main_surf = font.render(text, True, color)
        self.screen.blit(main_surf, (x + offset_x/2, y + offset_y/2))

    def draw_text_shadow(self, font, text, color, x, y):
        shadow = font.render(text, True, (0, 0, 0))
        self.screen.blit(shadow, (x + 4, y + 4))
        main_text = font.render(text, True, color)
        self.screen.blit(main_text, (x, y))
        
    def draw_tech_background(self):
        step = 80 if IS_WEB else 40
        self.grid_offset_y = (self.grid_offset_y + 0.5) % step
        color_grid = (20, 40, 50)
        for x in range(0, config.SCREEN_WIDTH, step):
            pygame.draw.line(self.screen, color_grid, (x, 0), (x, config.SCREEN_HEIGHT))
        for y in range(int(self.grid_offset_y) - step, config.SCREEN_HEIGHT, step):
            pygame.draw.line(self.screen, color_grid, (0, y), (config.SCREEN_WIDTH, y))
        scan_y = (pygame.time.get_ticks() * 0.2) % config.SCREEN_HEIGHT
        pygame.draw.line(self.screen, (0, 50, 50), (0, scan_y), (config.SCREEN_WIDTH, scan_y), 2)

    def update_fade(self):
        if self.fade_state == "IN":
            self.alpha -= config.TRANSITION_SPEED
            if self.alpha <= 0:
                self.alpha = 0
                self.fade_state = "IDLE"
        elif self.fade_state == "OUT":
            self.alpha += config.TRANSITION_SPEED
            if self.alpha >= 255:
                self.alpha = 255
                self.next_state = self.target_state

    def draw_fade(self):
        if self.alpha > 0:
            veil = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT))
            veil.fill((0, 0, 0))
            veil.set_alpha(self.alpha)
            self.screen.blit(veil, (0, 0))

    def change_scene(self, new_state):
        self.target_state = new_state
        self.fade_state = "OUT"
    
    # ---- Touch / mouse → logical coordinate helpers ---- #

    _FINGER_TYPES = set()

    @staticmethod
    def _init_finger_types():
        """Cache FINGER* event type ids once (they may not exist on all builds)."""
        if Scene._FINGER_TYPES:
            return
        for attr in ("FINGERDOWN", "FINGERMOTION", "FINGERUP"):
            val = getattr(pygame, attr, None)
            if val is not None:
                Scene._FINGER_TYPES.add(val)

    @staticmethod
    def _has_finger_events(events):
        """Pre-scan: True if ANY finger event exists in the list."""
        Scene._init_finger_types()
        ft = Scene._FINGER_TYPES
        if not ft:
            return False
        return any(e.type in ft for e in events)

    def _event_to_logical_pos(self, event):
        """Convert a FINGER* or MOUSE* event to logical surface coordinates
        (1920×1080).  Returns (lx, ly, finger_id) or None."""
        lw, lh = config.SCREEN_WIDTH, config.SCREEN_HEIGHT
        Scene._init_finger_types()
        if event.type in Scene._FINGER_TYPES:
            return (event.x * lw, event.y * lh, getattr(event, "finger_id", 0))
        if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP,
                          pygame.MOUSEMOTION):
            if hasattr(event, "pos"):
                mx, my = event.pos
            elif hasattr(event, "x"):
                mx, my = event.x, event.y
            else:
                return None
            try:
                ws = pygame.display.get_surface()
                ww, wh = ws.get_size()
            except Exception:
                ww, wh = lw, lh
            lx = mx * lw / max(ww, 1)
            ly = my * lh / max(wh, 1)
            return (lx, ly, 0)
        return None

    def _is_tap_down(self, event):
        """True for touch-down or left mouse-button-down."""
        if getattr(pygame, "FINGERDOWN", None) and event.type == pygame.FINGERDOWN:
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            return True
        return False

    def _is_tap_up(self, event):
        """True for touch-up or left mouse-button-up."""
        fu = getattr(pygame, "FINGERUP", None)
        if fu is not None and event.type == fu:
            return True
        if event.type == pygame.MOUSEBUTTONUP and getattr(event, "button", 1) == 1:
            return True
        return False

    def _is_drag(self, event):
        """True for finger-move or mouse-motion while button held."""
        fm = getattr(pygame, "FINGERMOTION", None)
        if fm is not None and event.type == fm:
            return True
        if event.type == pygame.MOUSEMOTION and getattr(event, "buttons", (0,))[0]:
            return True
        return False

    def process_events(self, events): pass
    def update(self): pass
    def draw(self): pass

# --- CLASES DE ESCENAS ---

class BootSequence(Scene):
    def __init__(self, screen):
        super().__init__(screen)
        
        # EL EXPEDIENTE MÉDICO (Fase 1: PAPER)
        self.target_lines = [
            "DEPARTAMENTO MÉDICO - SECTOR 4",
            "EXPEDIENTE CLÍNICO: PACIENTE CERO (ARIS THORNE)",
            "==================================================",
            "REPORTE DEL INCIDENTE 'BABEL':",
            "- El sujeto intentó vocalizar la 'Sílaba Maestra'",
            "  usando el implante Vox Dei. El resultado fue",
            "  catastrófico.",
            "- La onda expansiva destrozó la infraestructura del",
            "  Sector 4 y mutó al personal en entidades hostiles",
            "  (Clasificación: Oyentes).",
            " ",
            "ESTADO FÍSICO Y DIAGNÓSTICO:",
            "- Ceguera inducida (Globos oculares extirpados para",
            "  prevenir daño cognitivo por anomalías visuales).",
            "- Esquizofrenia auditiva aguda. El sujeto dialoga",
            "  con una entidad parasitaria llamada 'La Sombra'.",
            " ",
            "RESOLUCIÓN:",
            "Sujeto extremadamente inestable. Peligro Nivel Omega.",
            "Iniciar purga de memoria. Regresar a Cámara Anecoica.",
            "=================================================="
        ]
        
        self.current_lines = [""] * len(self.target_lines)
        self.line_idx = 0
        self.char_idx = 0
        self.char_timer = 0
        
        # Fase única: Escribir el papel y pasar al Nivel 0
        self.phase = "PAPER"
        self.phase_timer = 0

        # Sonidos generados nativamente
        self.type_sound = self._generate_beep(800, 0.02, 0.2)
        self.return_sound = self._generate_beep(300, 0.08, 0.3)

    def _generate_beep(self, freq, duration, vol):
        if not pygame.mixer.get_init():
            return None
        sample_rate = 44100
        n_samples = int(sample_rate * duration)
        buf = array.array('h', [0] * n_samples)
        for i in range(n_samples):
            t = i / sample_rate
            val = int(math.sin(2 * math.pi * freq * t) * 32767 * vol)
            buf[i] = val
        return pygame.mixer.Sound(buffer=buf)

    def process_events(self, events):
        for event in events:
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                    self.change_scene(config.STATE_WARNING)
            elif self._is_tap_down(event):
                self.change_scene(config.STATE_WARNING)

    def update(self):
        self.update_fade()
        
        if self.phase == "PAPER":
            if self.line_idx < len(self.target_lines):
                self.char_timer -= 1
                if self.char_timer <= 0:
                    target = self.target_lines[self.line_idx]
                    char = target[self.char_idx]
                    self.current_lines[self.line_idx] += char
                    self.char_idx += 1
                    
                    if char != " " and char != "=":
                        if self.type_sound: self.type_sound.play()
                        
                    if self.char_idx >= len(target):
                        self.line_idx += 1
                        self.char_idx = 0
                        if self.return_sound: self.return_sound.play()
                        self.char_timer = 6
                    else:
                        base_speed = 1 if char not in ['.', ':'] else 6
                        self.char_timer = base_speed + random.randint(0, 1)
            else:
                self.phase_timer += 1
                if self.phase_timer > 24:
                    self.change_scene(config.STATE_WARNING)

    def draw(self):
        self.screen.fill(config.BLACK)
        cx = config.SCREEN_WIDTH // 2
        cy = config.SCREEN_HEIGHT // 2

        if self.phase == "PAPER":
            # Tabla de madera (Clipboard)
            board_w, board_h = 860, 780
            board_rect = pygame.Rect(cx - board_w//2, cy - board_h//2, board_w, board_h)
            pygame.draw.rect(self.screen, (92, 58, 33), board_rect, border_radius=15)
            pygame.draw.rect(self.screen, (62, 36, 19), board_rect, 5, border_radius=15)
            clip_rect = pygame.Rect(cx - 100, board_rect.top - 20, 200, 60)
            pygame.draw.rect(self.screen, (156, 163, 175), clip_rect, border_radius=10)
            pygame.draw.circle(self.screen, (75, 85, 99), (cx, board_rect.top + 10), 10)
            paper_w, paper_h = board_w - 40, board_h - 50
            paper_rect = pygame.Rect(cx - paper_w//2, board_rect.top + 30, paper_w, paper_h)
            pygame.draw.rect(self.screen, (244, 235, 216), paper_rect)
            
            start_x = paper_rect.left + 50
            start_y = paper_rect.top + 40
            for i, line in enumerate(self.current_lines):
                color = (20, 20, 20)
                if "PACIENTE CERO" in self.target_lines[i] or "Omega" in self.target_lines[i] or "BABEL" in self.target_lines[i]:
                    color = (180, 0, 0)
                txt = self.font_small.render(line, True, color)
                self.screen.blit(txt, (start_x, start_y + i * 28))
                if i == self.line_idx and self.phase == "PAPER":
                    if (pygame.time.get_ticks() // 300) % 2 == 0:
                        cursor_x = start_x + txt.get_width() + 2
                        pygame.draw.rect(self.screen, (50, 50, 50), (cursor_x, start_y + i * 28, 10, 20))

        self.draw_fade()

class WarningScene(Scene):
    def __init__(self, screen):
        super().__init__(screen)
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
        self.pulse_val = 0
        self.command_queue = queue.Queue()
        self.audio_running = False
        self.mic_status = "Di 'CONFIRMAR' o pulsa ENTER..." 
        if IS_WEB:
            self.mic_status = "Pulsa clic/tecla en el juego (desbloquea audio y mic). Luego: CONFIRMAR o ENTER."
        self.exit_timer = 0
        self.exiting = False
        self._exit_dest = None
        self.target_lines = ["EXPERIENCIA DE TERROR AUDITIVO (+13)", "", "La supervivencia depende de tu oído.", "El audio 3D revelará enemigos invisibles.", "Jugar sin audífonos es imposible.", "", "Tu voz es tu única arma.", "", "> Di 'CONFIRMAR' o pulsa ENTER <"] 
        if AUDIO_AVAILABLE:
            self.audio_running = True
            threading.Thread(target=self.audio_task, daemon=True).start()

    def audio_task(self):
        while self.audio_running:
            stream = None
            p = None
            try:
                model = Model("model")
                grammar = '["confirmar", "[unk]"]'
                rec = KaldiRecognizer(model, 16000, grammar)
                p = pyaudio.PyAudio()
                stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=4096)
                stream.start_stream()
                while self.audio_running:
                    data = stream.read(4096, exception_on_overflow=False) 
                    if rec.AcceptWaveform(data): pass
                    else:
                        partial = json.loads(rec.PartialResult()).get("partial", "")
                        if "confirmar" in partial:
                            self.command_queue.put("confirmar")
                            rec.Reset() 
            except Exception:
                time.sleep(0.5)
            finally:
                if stream: 
                    try: stream.stop_stream(); stream.close()
                    except Exception: pass
                if p: 
                    try: p.terminate()
                    except Exception: pass

    def process_events(self, events):
        for event in events:
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                    self.command_queue.put("confirmar")
            elif self._is_tap_down(event):
                self.command_queue.put("confirmar")

    def update(self):
        self.update_atmosphere()
        self.update_fade()
        self.pulse_val = (math.sin(pygame.time.get_ticks() * 0.003) + 1) * 0.5 
        while not self.command_queue.empty():
            cmd = self.command_queue.get()
            if cmd == "confirmar" and not self.exiting:
                self.exiting = True
                self.exit_timer = 5
                # Capturar destino AHORA, antes de que el fade-out llame update() varias veces
                self._exit_dest = CURRENT_SESSION.pop("after_warning", None) or config.STATE_MENU
        if self.exiting:
            self.exit_timer -= 1
            if self.exit_timer <= 0:
                self.audio_running = False
                dest = self._exit_dest
                if dest == config.STATE_MENU and pygame.mixer.get_init():
                    try:
                        pygame.mixer.music.set_volume(0.6)
                        # En WASM fade largo a veces deja el canal en silencio; en escritorio el fundido se mantiene.
                        if IS_WEB:
                            pygame.mixer.music.play(-1)
                        else:
                            pygame.mixer.music.play(-1, fade_ms=3000)
                    except Exception:
                        pass
                self.change_scene(dest)
                self.exiting = False  # evitar re-entrada

    def draw_headphones(self, cx, cy):
        color = config.WHITE
        scale = 1.8 
        pygame.draw.arc(self.screen, color, (cx - 50*scale, cy - 50*scale, 100*scale, 90*scale), 0, 3.14, 10)
        pygame.draw.rect(self.screen, (30,30,30), (cx - 65*scale, cy - 10*scale, 30*scale, 45*scale), border_radius=10)
        pygame.draw.rect(self.screen, color, (cx - 65*scale, cy - 10*scale, 30*scale, 45*scale), 4, border_radius=10)
        pygame.draw.rect(self.screen, (30,30,30), (cx + 35*scale, cy - 10*scale, 30*scale, 45*scale), border_radius=10)
        pygame.draw.rect(self.screen, color, (cx + 35*scale, cy - 10*scale, 30*scale, 45*scale), 4, border_radius=10)

    def draw(self):
        self.draw_atmosphere()
        cx = config.SCREEN_WIDTH // 2
        cy = config.SCREEN_HEIGHT // 2
        total_h = 350
        start_y = (config.SCREEN_HEIGHT - total_h) // 2
        icon_y = start_y + 50
        alpha_wave = int(150 * (1 - self.pulse_val))
        for i in range(3):
            off = i * 20 + (self.pulse_val * 10)
            pygame.draw.arc(self.screen, (200, 200, 200, alpha_wave), (cx - 150 - off, icon_y - 50, 50, 100), 1.5, 4.7, 3)
            pygame.draw.arc(self.screen, (200, 200, 200, alpha_wave), (cx + 100 + off, icon_y - 50, 50, 100), -1.5, 1.5, 3)
        self.draw_headphones(cx, icon_y)
        text_y = icon_y + 120
        for i, line in enumerate(self.target_lines):
            color = config.YELLOW_ICON if i == 0 else (config.LIGHT_BLUE if "CONFIRMAR" in line else config.WHITE)
            font = self.font_medium if i == 0 else self.font_small
            txt = font.render(line, True, color)
            txt_x = cx - txt.get_width() // 2
            if "CONFIRMAR" in line:
                alpha = abs(math.sin(pygame.time.get_ticks() * 0.005)) * 255
                txt.set_alpha(int(alpha))
            self.screen.blit(txt, (txt_x, text_y + i * 35))
        self.draw_fade()


# --- MENÚ PRINCIPAL ---
class MenuScene(Scene):
    def __init__(self, screen):
        super().__init__(screen)
        self.command_queue = queue.Queue()
        self.audio_running = False
        self.mic_status = "Iniciando..."
        if IS_WEB:
            self.mic_status = "Pulsa el juego una vez (audio + mic). Luego di comandos o usa teclas."
        
        self.menu_state = "title" 
        self.glitch_level = 0 
        self.glitch_timer = 0
        self.glitch_cooldown = 30 
        self.shadow_whispers = ["AYÚDAME", "NO ME DEJES", "ARIS...", "¿ESCUCHAS?", "EL POZO", "ELLOS VIENEN", "SÁCAME DE AQUÍ", "ERROR", "NO HAY SALIDA"]
        self.current_whisper = ""
        self.corrupt_options = {"Nueva Partida": ["NO ENTRES", "HUYE", "YA ES TARDE", "MUERTE"], "Salir": ["NO PUEDES", "QUÉDATE", "JAMÁS", "CERRADO"]}
        
        self.test_db_level = -60.0
        self.last_detected_text = ""
        self.current_volume = 1.0 
        self.current_graphics_mode = "Ventana"
        
        # Gestión de partidas
        self.slots_data = {}
        self.target_slot = 0
        self.waiting_confirmation = False
        self.has_saves = False
        
        # LÓGICA CÓDIGO SECRETO (Konami por voz)
        self.cheat_sequence = []
        self.target_sequence = ["arriba", "arriba", "abajo", "abajo", "izquierda", "derecha", "izquierda", "derecha", "b", "a", "empezar"]
        self.cheat_active = False
        self.cheat_timer = 0
        self.show_hint_timer = 0  # Timer para mostrar la pista "¿Di el código?"

        self._check_saves()
        if AUDIO_AVAILABLE:
            self.audio_running = True
            threading.Thread(target=self.audio_task, daemon=True).start()

    def _check_saves(self):
        all_slots = database.get_slots_info()
        self.has_saves = False
        for s_id, data in all_slots.items():
            if not data["empty"]:
                self.has_saves = True
                break

    def calculate_decibels(self, data):
        count = len(data) // 2
        if count == 0: return -60.0
        try:
            shorts = struct.unpack(f"<{count}h", data)
            sum_squares = sum(s**2 for s in shorts)
            rms = math.sqrt(sum_squares / count)
            if rms > 0: return 20 * math.log10(rms) - 90
        except Exception: pass
        return -60.0

    def audio_task(self):
        while self.audio_running:
            stream = None
            p = None
            try:
                model = Model("model")
                grammar = '["iniciar", "nueva partida", "cargar partida", "configuración", "opciones", "salir", "audio", "sonido", "gráficos", "pantalla", "ventana", "completa", "bordes", "atrás", "finalizar", "prueba", "micro", "volumen", "subir", "bajar", "diez", "veinte", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa", "cien", "uno", "dos", "tres", "confirmar", "cancelar", "continuar", "arriba", "abajo", "izquierda", "derecha", "b", "a", "empezar", "start", "código", "codigo", "secreto", "clave", "[unk]"]'
                rec = KaldiRecognizer(model, 16000, grammar)
                p = pyaudio.PyAudio()
                stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=4096)
                stream.start_stream()
                self.mic_status = "Listo"
                
                while self.audio_running:
                    data = stream.read(4096, exception_on_overflow=False)
                    self.test_db_level = self.calculate_decibels(data)
                    
                    if rec.AcceptWaveform(data): pass
                    else:
                        partial = json.loads(rec.PartialResult()).get("partial", "")
                        if partial:
                            self.last_detected_text = partial
                            cmd = ""
                            
                            words_priority = [
                                "uno", "dos", "tres", "confirmar", "cancelar", "continuar",
                                "atrás", "salir", "finalizar", "iniciar", "nueva partida", "cargar partida",
                                "configuración", "opciones", "audio", "sonido", "gráficos", "pantalla",
                                "ventana", "completa", "bordes", "prueba", "micro",
                                "subir", "bajar", "volumen",
                                # Konami + Triggers
                                "arriba", "abajo", "izquierda", "derecha", "b", "a", "empezar", "start",
                                "código", "codigo", "secreto", "clave"
                            ]
                            
                            for w in words_priority:
                                if w in partial:
                                    if w == "finalizar": cmd = "atrás"
                                    elif w == "opciones": cmd = "configuración"
                                    elif w == "sonido": cmd = "audio"
                                    elif w == "pantalla": cmd = "gráficos"
                                    elif w == "start": cmd = "empezar"
                                    elif w in ["código", "codigo", "secreto", "clave"]: cmd = "trigger_hint"
                                    else: cmd = w
                                    break 
                            
                            if not cmd:
                                 if "volumen" in partial:
                                     if "diez" in partial: cmd = "vol 10"
                                     elif "cincuenta" in partial: cmd = "vol 50"
                                     elif "cien" in partial: cmd = "vol 100"
                                     elif "subir" in partial: cmd = "subir volumen"
                                     elif "bajar" in partial: cmd = "bajar volumen"
                                 elif "subir" in partial: cmd = "subir volumen"
                                 elif "bajar" in partial: cmd = "bajar volumen"

                            if cmd:
                                self.command_queue.put(cmd)
                                rec.Reset()
            except Exception:
                time.sleep(0.5)
            finally:
                if stream: 
                    try: stream.stop_stream(); stream.close()
                    except Exception: pass
                if p: 
                    try: p.terminate()
                    except Exception: pass

    def _touch_hit(self, lx, ly, cx, cy, hw=300, hh=40):
        """True if (lx,ly) is inside a centered rectangle at (cx,cy) ± hw/hh."""
        return abs(lx - cx) < hw and abs(ly - cy) < hh

    def process_events(self, events):
        cx = config.SCREEN_WIDTH // 2
        cy = config.SCREEN_HEIGHT // 2
        skip_mouse = self._has_finger_events(events)

        for e in events:
            # --- Touch / tap (todas las plataformas) ---
            if skip_mouse and e.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                pass
            elif self._is_tap_down(e):
                pos = self._event_to_logical_pos(e)
                if pos:
                    lx, ly, _ = pos
                    self._handle_menu_tap(lx, ly, cx, cy)

            if e.type != pygame.KEYDOWN:
                continue
            k = e.key

            # --- TÍTULO ---
            if self.menu_state == "title":
                if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                    self.command_queue.put("iniciar")

            # --- OPCIONES PRINCIPALES ---
            elif self.menu_state == "options":
                if k == pygame.K_1 or k == pygame.K_KP1:
                    self.command_queue.put("nueva partida")
                elif k == pygame.K_2 or k == pygame.K_KP2:
                    if self.has_saves:
                        self.command_queue.put("cargar partida")
                elif k == pygame.K_3 or k == pygame.K_KP3:
                    self.command_queue.put("configuración")
                elif k == pygame.K_4 or k == pygame.K_KP4:
                    self.command_queue.put("salir")
                elif k == pygame.K_ESCAPE:
                    self.command_queue.put("salir")

            # --- SELECCIÓN DE SLOT ---
            elif self.menu_state in ("slot_selection_new", "slot_selection_load"):
                if self.waiting_confirmation:
                    if k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_y):
                        self.command_queue.put("confirmar")
                    elif k == pygame.K_ESCAPE or k == pygame.K_n:
                        self.command_queue.put("cancelar")
                else:
                    if k == pygame.K_1 or k == pygame.K_KP1: self.command_queue.put("uno")
                    elif k == pygame.K_2 or k == pygame.K_KP2: self.command_queue.put("dos")
                    elif k == pygame.K_3 or k == pygame.K_KP3: self.command_queue.put("tres")
                    elif k == pygame.K_ESCAPE: self.command_queue.put("atrás")

            # --- CONFIGURACIÓN ---
            elif self.menu_state == "settings_main":
                if k == pygame.K_1 or k == pygame.K_KP1: self.command_queue.put("audio")
                elif k == pygame.K_2 or k == pygame.K_KP2: self.command_queue.put("gráficos")
                elif k == pygame.K_ESCAPE: self.command_queue.put("atrás")

            elif self.menu_state == "settings_audio":
                if k == pygame.K_ESCAPE: self.command_queue.put("atrás")

            elif self.menu_state == "settings_audio_test":
                if k == pygame.K_ESCAPE: self.command_queue.put("atrás")

            elif self.menu_state == "settings_graphics":
                if k == pygame.K_1 or k == pygame.K_KP1: self.command_queue.put("ventana")
                elif k == pygame.K_2 or k == pygame.K_KP2: self.command_queue.put("pantalla completa")
                elif k == pygame.K_ESCAPE: self.command_queue.put("atrás")

    def _handle_menu_tap(self, lx, ly, cx, cy):
        """Route a tap at logical coords (lx,ly) to the correct menu command."""
        if self.menu_state == "title":
            self.command_queue.put("iniciar")

        elif self.menu_state == "options":
            if self._touch_hit(lx, ly, cx, cy - 60):
                self.command_queue.put("nueva partida")
            elif self._touch_hit(lx, ly, cx, cy + 20):
                if self.has_saves:
                    self.command_queue.put("cargar partida")
            elif self._touch_hit(lx, ly, cx, cy + 100):
                self.command_queue.put("configuración")
            elif self._touch_hit(lx, ly, cx, cy + 180):
                self.command_queue.put("salir")

        elif self.menu_state in ("slot_selection_new", "slot_selection_load"):
            if self.waiting_confirmation:
                if ly > cy + 150:
                    self.command_queue.put("cancelar")
                else:
                    self.command_queue.put("confirmar")
            else:
                card_w = 300; gap = 20
                total_w = card_w * 3 + gap * 2
                sx = cx - total_w // 2
                for i in range(3):
                    r = pygame.Rect(sx + i * (card_w + gap), cy - 100, card_w, 200)
                    if r.collidepoint(int(lx), int(ly)):
                        self.command_queue.put(["uno", "dos", "tres"][i])
                        break
                else:
                    if ly > cy + 170:
                        self.command_queue.put("atrás")

        elif self.menu_state == "settings_main":
            if self._touch_hit(lx, ly, cx, cy - 50):
                self.command_queue.put("audio")
            elif self._touch_hit(lx, ly, cx, cy + 50):
                self.command_queue.put("gráficos")
            elif self._touch_hit(lx, ly, cx, cy + 150):
                self.command_queue.put("atrás")

        elif self.menu_state == "settings_audio":
            if self._touch_hit(lx, ly, cx, cy + 50):
                self.command_queue.put("prueba")
            elif self._touch_hit(lx, ly, cx, cy + 150):
                self.command_queue.put("atrás")

        elif self.menu_state == "settings_audio_test":
            if self._touch_hit(lx, ly, cx, 550):
                self.command_queue.put("atrás")

        elif self.menu_state == "settings_graphics":
            if self._touch_hit(lx, ly, cx, cy - 60):
                self.command_queue.put("ventana")
            elif self._touch_hit(lx, ly, cx, cy + 20):
                self.command_queue.put("pantalla completa")
            elif self._touch_hit(lx, ly, cx, cy + 200):
                self.command_queue.put("atrás")

    def _update_resolution(self, mode):
        """Cambia el modo de ventana real; la superficie lógica (self.screen) no cambia."""
        if mode == "fullscreen":
            info = pygame.display.Info()
            w, h = info.current_w, info.current_h
            pygame.display.set_mode((w, h), pygame.FULLSCREEN)
        elif mode == "window":
            os.environ['SDL_VIDEO_CENTERED'] = '1'
            info = pygame.display.Info()
            desk_w, desk_h = info.current_w, info.current_h
            win_h = desk_h - 80
            win_w = int(win_h * (config.SCREEN_WIDTH / config.SCREEN_HEIGHT))
            if win_w > desk_w - 20:
                win_w = desk_w - 20
                win_h = int(win_w * (config.SCREEN_HEIGHT / config.SCREEN_WIDTH))
            pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
        elif mode == "noframe":
            info = pygame.display.Info()
            w, h = info.current_w, info.current_h
            pygame.display.set_mode((w, h), pygame.NOFRAME)
        # No cambiar config.SCREEN_WIDTH/HEIGHT ni self.screen;
        # la resolución lógica siempre es 1920x1080

    def update(self):
        self.update_atmosphere()
        self.update_fade()

        # Glitch Logic
        if "settings" not in self.menu_state:
            if self.glitch_cooldown > 0: self.glitch_cooldown -= 1
            else:
                glitch_roll = 3 if IS_WEB else 5
                if random.randint(0, 100) < glitch_roll:
                    roll = random.randint(0, 100)
                    if roll < 50: self.glitch_level = 1; self.current_whisper = random.choice(self.shadow_whispers); self.glitch_timer = random.randint(20, 60)
                    elif roll < 85: self.glitch_level = 2; self.current_whisper = "ERROR CRÍTICO"; self.glitch_timer = random.randint(10, 30)
                    else: self.glitch_level = 3; self.current_whisper = "¡TE VEO!"; self.glitch_timer = random.randint(5, 15) 
                    self.glitch_cooldown = random.randint(60, 200)
            if self.glitch_timer > 0:
                self.glitch_timer -= 1
                if self.glitch_timer <= 0: self.glitch_level = 0 
        else:
            self.glitch_level = 0 

        # Timers de UI Secreta
        if self.cheat_timer > 0:
            self.cheat_timer -= 1
            if self.cheat_timer <= 0: self.cheat_active = False
        
        if self.show_hint_timer > 0:
            self.show_hint_timer -= 1

        while not self.command_queue.empty():
            cmd = self.command_queue.get()
            
            # --- DETECCIÓN DE CÓDIGO KONAMI ---
            if self.menu_state in ["title", "options"]:
                # Trigger de Pista
                if cmd == "trigger_hint":
                    self.show_hint_timer = 240 # 4 segundos de mensaje (aumentado para que dé tiempo de leer)
                    if hasattr(self, 'click_sound'): self.click_sound.play()
                
                # Secuencia
                if cmd in ["arriba", "abajo", "izquierda", "derecha", "b", "a", "empezar"]:
                    self.cheat_sequence.append(cmd)
                    if len(self.cheat_sequence) > len(self.target_sequence):
                        self.cheat_sequence.pop(0)
                    
                    if self.cheat_sequence == self.target_sequence:
                        self.cheat_active = True
                        self.cheat_timer = 180
                        self.mic_status = "¡MODO DIOS DESBLOQUEADO!"
                        self.show_hint_timer = 0 # Ocultar pista si ya salió
            
            # Comandos normales
            if self.menu_state == "title":
                if cmd == "iniciar": self.menu_state = "options"
            
            elif self.menu_state == "options":
                if cmd == "nueva partida":
                    self.menu_state = "slot_selection_new"
                    self.slots_data = database.get_slots_info()
                elif cmd == "cargar partida" and self.has_saves:
                    self.menu_state = "slot_selection_load"
                    self.slots_data = database.get_slots_info()
                elif cmd == "configuración" or cmd == "opciones":
                    self.menu_state = "settings_main"
                elif cmd == "salir":
                    self.audio_running = False
                    self.change_scene("quit")
            
            elif self.menu_state == "slot_selection_new":
                if self.waiting_confirmation:
                    if cmd == "confirmar":
                        CURRENT_SESSION["slot"] = self.target_slot
                        CURRENT_SESSION["should_load"] = False
                        self.change_scene(config.STATE_LEVEL_ZERO)
                    elif cmd == "cancelar": self.waiting_confirmation = False
                else:
                    if cmd == "atrás" or cmd == "cancelar": self.menu_state = "options"
                    elif cmd == "uno": self.target_slot = 1; self._check_overwrite(1)
                    elif cmd == "dos": self.target_slot = 2; self._check_overwrite(2)
                    elif cmd == "tres": self.target_slot = 3; self._check_overwrite(3)

            elif self.menu_state == "slot_selection_load":
                if cmd == "atrás" or cmd == "cancelar": self.menu_state = "options"
                else:
                    t = 0
                    if cmd == "uno": t = 1
                    elif cmd == "dos": t = 2
                    elif cmd == "tres": t = 3
                    if t > 0 and not self.slots_data[t]["empty"]:
                        saved = database.load_game(t)
                        CURRENT_SESSION["slot"]        = t
                        CURRENT_SESSION["should_load"] = True
                        VALID_LEVEL_STATES = {
                            config.STATE_LEVEL_ZERO, config.STATE_LEVEL_1,
                            config.STATE_LEVEL_2, config.STATE_LEVEL_3,
                            config.STATE_LEVEL_4,
                        }
                        lvl = (
                            saved.get("current_level", config.STATE_LEVEL_1)
                            if saved["exists"] else config.STATE_LEVEL_1)
                        if lvl not in VALID_LEVEL_STATES:
                            lvl = config.STATE_LEVEL_1
                        CURRENT_SESSION["level_state"] = lvl
                        CURRENT_SESSION["hp"]          = (
                            saved.get("hp", 100)
                            if saved["exists"] else 100)
                        self.change_scene(CURRENT_SESSION["level_state"])
            
            elif self.menu_state == "settings_main":
                if cmd == "audio" or cmd == "sonido": self.menu_state = "settings_audio"
                elif cmd == "gráficos" or cmd == "pantalla": self.menu_state = "settings_graphics"
                elif cmd == "atrás": self.menu_state = "options"
            
            elif self.menu_state == "settings_audio":
                if cmd == "atrás": self.menu_state = "settings_main"
                if cmd == "prueba" or cmd == "micro": self.menu_state = "settings_audio_test"
                if "vol" in cmd:
                    try: val = int(cmd.split(" ")[1]); self.current_volume = val / 100.0; pygame.mixer.music.set_volume(self.current_volume)
                    except Exception: pass
            
            elif self.menu_state == "settings_audio_test":
                 if cmd == "atrás": self.menu_state = "settings_audio"

            elif self.menu_state == "settings_graphics":
                if cmd == "atrás": self.menu_state = "settings_main"
                if cmd == "ventana": self._update_resolution("window")
                elif cmd == "pantalla completa": self._update_resolution("fullscreen")
                elif cmd == "sin bordes": self._update_resolution("noframe")

    def _check_overwrite(self, slot_id):
        if not self.slots_data[slot_id]["empty"]: self.waiting_confirmation = True
        else: 
            CURRENT_SESSION["slot"] = slot_id
            CURRENT_SESSION["should_load"] = False
            self.change_scene(config.STATE_LEVEL_ZERO)

    def draw_audio_meter(self, cx, cy):
        bar_width = 400
        bar_height = 40 
        pygame.draw.rect(self.screen, (20, 20, 20), (cx - bar_width//2, cy, bar_width, bar_height))
        normalized = max(0, min(1, (self.test_db_level + 60) / 60))
        fill_width = int(normalized * bar_width)
        color = (int(255 * normalized), int(255 * (1-normalized)), 0)
        pygame.draw.rect(self.screen, color, (cx - bar_width//2, cy, fill_width, bar_height))
        pygame.draw.rect(self.screen, config.WHITE, (cx - bar_width//2, cy, bar_width, bar_height), 2)
    
    def draw_scary_face(self):
        cx, cy = config.SCREEN_WIDTH//2, config.SCREEN_HEIGHT//2
        if IS_WEB:
            pygame.draw.ellipse(self.screen, (90, 0, 0), (cx - 140, cy - 120, 280, 360), 4)
            return
        surf = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
        for i in range(3):
            pygame.draw.ellipse(surf, (80, 0, 0, 180), (cx - 150, cy - 100, 100, 200)) 
            pygame.draw.ellipse(surf, (80, 0, 0, 180), (cx + 50, cy - 100, 100, 200)) 
            pygame.draw.ellipse(surf, (40, 0, 0, 200), (cx - 100, cy + 100, 200, 300)) 
        self.screen.blit(surf, (0, 0))

    def draw(self):
        tint = None
        if self.glitch_level == 2: tint = (80, 0, 0)
        elif self.glitch_level == 3: tint = (0, 0, 0)
        self.draw_atmosphere(tint)
        
        if self.glitch_level > 0 and not IS_WEB:
            shake_screen_x = random.randint(-10, 10) * self.glitch_level
            shake_screen_y = random.randint(-10, 10) * self.glitch_level
            current_screen = self.screen.copy()
            self.screen.fill(config.BLACK)
            self.screen.blit(current_screen, (shake_screen_x, shake_screen_y))

        if self.glitch_level == 3: self.draw_scary_face()
        
        cx = config.SCREEN_WIDTH // 2
        cy = config.SCREEN_HEIGHT // 2
        
        # --- VISUALIZACIÓN DE SECRETOS (LAYER SUPERIOR) ---
        # 1. Mensaje de éxito del código (Top)
        if self.cheat_active:
            self.draw_text_glitch(self.font_medium, ">> ACCESO DE ADMINISTRADOR CONCEDIDO <<", cx, 80, config.GREEN_GLOW, 2.0)
        
        # 2. Pista de "Di la secuencia" (Bottom-Center, muy visible)
        if self.show_hint_timer > 0:
            # Fondo oscuro para resaltar
            hint_w = 1000
            hint_h = 80
            bg_rect = pygame.Rect(cx - hint_w//2, config.SCREEN_HEIGHT - 150, hint_w, hint_h)
            pygame.draw.rect(self.screen, (0, 0, 0, 230), bg_rect)
            pygame.draw.rect(self.screen, config.TERMINAL_AMBER, bg_rect, 3)
            # Dibuja la pista EXACTA requerida
            self.draw_centered_text(self.font_medium, "SECUENCIA REQUERIDA: [ ARRIBA ARRIBA ABAJO ABAJO... ]", config.TERMINAL_AMBER, cx, config.SCREEN_HEIGHT - 110, glitch=True)

        # --- TITULO ---
        if self.menu_state == "title":
            title_text = "ECHOES OF BABEL"
            title_color = config.WHITE
            glitch_int = 0.0
            if self.glitch_level == 1:
                glitch_int = 1.0 
                if random.random() < 0.2: title_text = self.current_whisper
            elif self.glitch_level == 2:
                glitch_int = 3.0; title_color = config.RED_BLOOD; title_text = random.choice(self.shadow_whispers)
            elif self.glitch_level == 3:
                glitch_int = 8.0; title_color = (150, 0, 0); title_text = "SINTAXIS ROTA"
            self.draw_text_glitch(self.font_large, title_text, cx - 350, 150, title_color, glitch_int)
            self.draw_centered_text(self.font_medium, "DI 'INICIAR'  o pulsa ENTER", config.LIGHT_BLUE, cx, cy + 100, glitch=True)

        # --- OPCIONES ---
        elif self.menu_state == "options":
            self.draw_text_glitch(self.font_large, "ECHOES OF BABEL", cx - 350, 150, config.WHITE, 0)
            self.draw_centered_text(self.font_small, "DEMO — Niveles 1 y 2 (guion narrativo)", config.TERMINAL_AMBER, cx, 210)
            self.draw_centered_text(self.font_medium, "NUEVA PARTIDA", config.WHITE, cx, cy - 60)
            c_load = config.WHITE if self.has_saves else config.DARK_GRAY
            self.draw_centered_text(self.font_medium, "CARGAR PARTIDA", c_load, cx, cy + 20)
            self.draw_centered_text(self.font_medium, "CONFIGURACIÓN", config.WHITE, cx, cy + 100)
            self.draw_centered_text(self.font_medium, "SALIR", config.RED_BLOOD, cx, cy + 180)
            self.draw_centered_text(self.font_small, "[ 1 ] Nueva  [ 2 ] Cargar  [ 3 ] Config  [ 4 ] Salir", (80, 80, 80), cx, cy + 260)

        # --- SLOTS ---
        elif "slot_selection" in self.menu_state:
            self.draw_centered_text(self.font_medium, "SELECCIONA RANURA", config.LIGHT_BLUE, cx, 100)
            card_w = 300; gap = 20; total_width = (card_w * 3) + (gap * 2); start_x = cx - (total_width // 2)
            for i in range(1, 4):
                current_x = start_x + (i-1) * (card_w + gap)
                rect = pygame.Rect(current_x, cy - 100, card_w, 200)
                color = config.SLOT_FILLED if not self.slots_data[i]["empty"] else config.SLOT_EMPTY
                if self.menu_state == "slot_selection_new" and self.waiting_confirmation and self.target_slot == i:
                    color = config.SLOT_WARNING 
                pygame.draw.rect(self.screen, color, rect, border_radius=5)
                pygame.draw.rect(self.screen, config.WHITE, rect, 2, border_radius=5)
                self.draw_centered_text(self.font_medium, str(i), config.WHITE, rect.centerx, rect.centery)
                if not self.slots_data[i]["empty"]:
                    self.draw_centered_text(self.font_small, f"{self.slots_data[i]['progress']}%", config.WHITE, rect.centerx, rect.bottom - 30)
                else:
                    self.draw_centered_text(self.font_small, "VACÍA", (150,150,150), rect.centerx, rect.bottom - 30)
            if self.waiting_confirmation:
                 self.draw_centered_text(self.font_medium, "¿SOBRESCRIBIR? DI 'CONFIRMAR' o ENTER", config.RED_BLOOD, cx, cy + 200, glitch=True)
            else:
                 self.draw_centered_text(self.font_small, "DI 'UNO', 'DOS' O 'TRES'  /  Teclas [ 1 ] [ 2 ] [ 3 ]", config.WHITE, cx, cy + 200)

        elif self.menu_state == "settings_main":
            self.draw_centered_text(self.font_medium, "CONFIGURACIÓN", config.LIGHT_BLUE, cx, 100)
            self.draw_centered_text(self.font_medium, "AUDIO", config.WHITE, cx, cy - 50)
            self.draw_centered_text(self.font_medium, "GRÁFICOS", config.WHITE, cx, cy + 50)
            self.draw_centered_text(self.font_medium, "ATRÁS", config.YELLOW_ICON, cx, cy + 150)
            self.draw_centered_text(self.font_small, "[ 1 ] Audio  [ 2 ] Gráficos  [ ESC ] Atrás", (80, 80, 80), cx, cy + 230)

        elif self.menu_state == "settings_audio":
            self.draw_centered_text(self.font_medium, "AUDIO", config.LIGHT_BLUE, cx, 100)
            vol_perc = int(self.current_volume * 100)
            self.draw_centered_text(self.font_medium, f"Volumen General: {vol_perc}%", config.WHITE, cx, cy - 50)
            self.draw_centered_text(self.font_medium, "PRUEBA MICRÓFONO", config.WHITE, cx, cy + 50)
            self.draw_centered_text(self.font_medium, "ATRÁS", config.YELLOW_ICON, cx, cy + 150)

        elif self.menu_state == "settings_audio_test":
            self.draw_centered_text(self.font_medium, "PRUEBA ACTIVA", config.GREEN_GLOW, cx, 150)
            self.draw_centered_text(self.font_small, "Habla fuerte...", config.WHITE, cx, 250)
            self.draw_audio_meter(cx, 350)
            self.draw_centered_text(self.font_small, f"Detectado: '{self.last_detected_text}'", config.WHITE, cx, 420)
            self.draw_centered_text(self.font_medium, "ATRÁS", config.YELLOW_ICON, cx, 550)
            
        elif self.menu_state == "settings_graphics":
            self.draw_centered_text(self.font_medium, "GRÁFICOS", config.LIGHT_BLUE, cx, 100)
            self.draw_centered_text(self.font_medium, "VENTANA", config.WHITE, cx, cy - 60)
            self.draw_centered_text(self.font_medium, "COMPLETA", config.WHITE, cx, cy + 20)
            self.draw_centered_text(self.font_medium, "BORDES", config.WHITE, cx, cy + 100)
            self.draw_centered_text(self.font_medium, "ATRÁS", config.YELLOW_ICON, cx, cy + 200)
            self.draw_centered_text(self.font_small, "[ 1 ] Ventana  [ 2 ] Completa  [ ESC ] Atrás", (80, 80, 80), cx, cy + 280)

        if self.mic_status:
            self.draw_text_shadow(self.font_small, f"Mic: {self.mic_status}", (150, 150, 150), 40, config.SCREEN_HEIGHT - 50)
        
        self.screen.blit(self.vignette_surf, (0, 0))
        self.draw_fade()


class DemoEndScene(Scene):
    """Cartel final de la demo (guion PDF): título y vuelta al menú sin esperas largas."""

    def __init__(self, screen):
        super().__init__(screen)
        self.hold_frames = 0

    def process_events(self, events):
        for e in events:
            if e.type == pygame.KEYDOWN and e.key in (
                    pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE, pygame.K_KP_ENTER):
                self.change_scene(config.STATE_MENU)
            elif self._is_tap_down(e):
                self.change_scene(config.STATE_MENU)

    def update(self):
        self.update_fade()
        self.hold_frames += 1
        if self.hold_frames >= 90:
            self.change_scene(config.STATE_MENU)

    def draw(self):
        self.screen.fill(config.BLACK)
        cx, cy = config.SCREEN_WIDTH // 2, config.SCREEN_HEIGHT // 2
        self.draw_centered_text(
            self.font_large, "ECHOES OF BABEL", config.LIGHT_BLUE, cx, cy - 40, shadow=True)
        self.draw_centered_text(
            self.font_medium, "LA SINTAXIS DE DIOS — DEMO", config.TERMINAL_AMBER, cx, cy + 30)
        self.draw_centered_text(
            self.font_small, "Fin del extracto  ·  ENTER para menú", (120, 120, 120), cx, cy + 100)
        self.draw_fade()


class RetryScene(Scene):
    """Pantalla de muerte: permite reintentar desde el último checkpoint."""

    def __init__(self, screen):
        super().__init__(screen)
        self.phase_timer = 0
        self.options = ["REINTENTAR", "MENÚ PRINCIPAL"]
        self.selected = 0
        self.bg_noise = []
        for _ in range(80):
            self.bg_noise.append([random.randint(0, config.SCREEN_WIDTH), 
                                 random.randint(0, config.SCREEN_HEIGHT),
                                 random.randint(1, 3)])
        
        # Audio / Voz
        self.command_queue = queue.Queue()
        self.audio_running = False
        if AUDIO_AVAILABLE:
            self.audio_running = True
            threading.Thread(target=self._listener, daemon=True).start()

    def _listener(self):
        grammar = '["reintentar", "reintentar partida", "otra vez", "menu", "salir", "[unk]"]'
        while self.audio_running:
            stream = p = None
            try:
                model = Model("model")
                rec = KaldiRecognizer(model, 16000, grammar)
                p = pyaudio.PyAudio()
                stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000,
                                input=True, frames_per_buffer=512)
                stream.start_stream()
                while self.audio_running:
                    data = stream.read(512, exception_on_overflow=False)
                    if rec.AcceptWaveform(data):
                        res = json.loads(rec.Result())
                        text = res.get("text", "")
                        if text:
                            if "reintentar" in text or "otra vez" in text:
                                self.command_queue.put("retry")
                            elif "menu" in text or "salir" in text:
                                self.command_queue.put("menu")
            except Exception: time.sleep(0.5)
            finally:
                if stream:
                    try: stream.stop_stream(); stream.close()
                    except: pass
                if p:
                    try: p.terminate()
                    except: pass

    def process_events(self, events):
        cx = config.SCREEN_WIDTH // 2
        cy = config.SCREEN_HEIGHT // 2
        skip_mouse = self._has_finger_events(events)
        for e in events:
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_UP: self.selected = 0
                elif e.key == pygame.K_DOWN: self.selected = 1
                elif e.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                    if self.selected == 0: self._do_retry()
                    else: self._do_menu()
            elif skip_mouse and e.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                continue
            elif self._is_tap_down(e):
                pos = self._event_to_logical_pos(e)
                if pos:
                    lx, ly, _ = pos
                    if self._touch_hit(lx, ly, cx, cy, 350, 50):
                        self._do_retry()
                    elif self._touch_hit(lx, ly, cx, cy + 80, 350, 50):
                        self._do_menu()

    def _touch_hit(self, lx, ly, cx, cy, hw=300, hh=40):
        return abs(lx - cx) < hw and abs(ly - cy) < hh

    def _do_retry(self):
        import database
        save_data = database.load_game(database.CHECKPOINT_SLOT)
        if save_data["exists"]:
            CURRENT_SESSION["loading_target"] = save_data["current_level"]
            CURRENT_SESSION["slot_id"] = database.CHECKPOINT_SLOT
            # Reiniciar HP a 100 para que sea viable
            save_data["hp"] = 100
            # Guardamos el HP actualizado en el checkpoint para la carga
            database.save_game(database.CHECKPOINT_SLOT, save_data["progress"], 
                              save_data["x"], save_data["y"], save_data["char_type"], 
                              hp=100, current_level=save_data["current_level"])
            self.audio_running = False
            self.change_scene("loading_screen")
        else:
            self._do_menu()

    def _do_menu(self):
        self.audio_running = False
        self.change_scene(config.STATE_MENU)

    def update(self):
        self.update_fade()
        self.phase_timer += 1
        
        while not self.command_queue.empty():
            cmd = self.command_queue.get()
            if cmd == "retry": self._do_retry()
            elif cmd == "menu": self._do_menu()

        # Glitch noise
        for p in self.bg_noise:
            p[0] += random.randint(-2, 2)
            if random.random() > 0.98:
                p[0] = random.randint(0, config.SCREEN_WIDTH)
                p[1] = random.randint(0, config.SCREEN_HEIGHT)

    def draw(self):
        self.screen.fill((10, 2, 2))
        cx, cy = config.SCREEN_WIDTH // 2, config.SCREEN_HEIGHT // 2
        
        # Ruido de fondo
        for p in self.bg_noise:
            pygame.draw.circle(self.screen, (60, 20, 20), (p[0], p[1]), p[2])
            
        # Título
        t_col = (255, 50, 50) if (self.phase_timer // 10) % 2 == 0 else (180, 0, 0)
        self.draw_centered_text(self.font_large, "SESIÓN INTERRUMPIDA", t_col, cx, cy - 200, glitch=True)
        self.draw_centered_text(self.font_small, "Sujeto Cero ha dejado de responder.", config.WHITE, cx, cy - 120)

        # Opciones
        for i, opt in enumerate(self.options):
            col = config.WHITE if i != self.selected else config.HEX_CYAN
            if i == self.selected:
                opt = f"> [ {opt} ] <"
            self.draw_centered_text(self.font_medium, opt, col, cx, cy + i * 80)

        hint = self.font_small.render("Voz: 'REINTENTAR' o 'MENÚ'", True, (80, 80, 80))
        self.screen.blit(hint, (cx - hint.get_width() // 2, config.SCREEN_HEIGHT - 60))
        self.draw_fade()