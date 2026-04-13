# level_four.py
# Nivel 4 — EL POZO (Final)
# Llegaste al núcleo del Vox Dei. Dos elecciones. Un solo futuro.
#
# Opción A — SOMBRA: Di "SOMBRA" / pulsa S
#   → Pronuncias la Sílaba Final. Reescribes el mundo a tu imagen.
#   → Ending oscuro: el mundo existe, pero ya no es tuyo.
#
# Opción B — ELENA: Di "ELENA" / pulsa E
#   → Destruyes el Vox Dei. Te sacrificas.
#   → Ending de luz: el mundo sigue. Tú moriste en el accidente, como debía ser.

import pygame
import config
import math
import random
import queue
import threading
import time
import json
from platform_compat import AUDIO_AVAILABLE, IS_WEB, IS_MOBILE
from scenes import Scene, CURRENT_SESSION

if AUDIO_AVAILABLE:
    import pyaudio
    from vosk import Model, KaldiRecognizer

_GRAMMAR = '["sombra", "elena", "salir", "menu", "[unk]"]'


class LevelFourScene(Scene):

    def __init__(self, screen):
        super().__init__(screen)

        self.phase        = "DESCENT"   # DESCENT → CHOICE → ENDING_SHADOW / ENDING_ELENA
        self.phase_timer  = 0
        self.choice_made  = None        # None | "shadow" | "elena"
        self.end_timer    = 0
        self.glitch       = 0.0
        self.pulse        = 0.0

        # Partículas de fondo
        self.particles = []
        for _ in range(60):
            self.particles.append(self._new_particle())

        # Voz
        self.command_queue = queue.Queue()
        self.audio_running = False
        if AUDIO_AVAILABLE:
            self.audio_running = True
            threading.Thread(target=self._listener, daemon=True).start()

        # Descenso inicial: secuencia de texto narrativo
        self.descent_lines = [
            "Llegas al fondo del Pozo.",
            "El Vox Dei late ante ti como un corazón negro.",
            "Cada latido reescribe una sílaba de la realidad.",
            "Escuchas dos voces.",
            "",
            "La SOMBRA: 'Di la Sílaba Final. Sé el Dios de este mundo.'",
            "Elena:     'Destrúyelo, Aris. Aunque eso te cueste todo.'",
        ]
        self.descent_idx   = 0
        self.descent_timer = 0

    # ------------------------------------------------------------------ #
    def _new_particle(self):
        return {
            "x":    random.uniform(0, config.SCREEN_WIDTH),
            "y":    random.uniform(0, config.SCREEN_HEIGHT),
            "vy":   random.uniform(0.2, 1.2),
            "size": random.uniform(1, 4),
            "life": random.uniform(0, 1),
            "col":  random.choice([(0, 100, 200), (120, 0, 200), (200, 40, 0)]),
        }

    def _listener(self):
        while self.audio_running:
            stream = p = None
            try:
                model  = Model("model")
                rec    = KaldiRecognizer(model, 16000, _GRAMMAR)
                p      = pyaudio.PyAudio()
                stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000,
                                input=True, frames_per_buffer=512)
                stream.start_stream()
                while self.audio_running:
                    data = stream.read(512, exception_on_overflow=False)
                    if not rec.AcceptWaveform(data):
                        partial = json.loads(rec.PartialResult()).get("partial", "")
                        if partial:
                            for w in ["sombra", "elena", "salir", "menu"]:
                                if w in partial:
                                    self.command_queue.put(w)
                                    rec.Reset()
                                    break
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
    def process_events(self, events):
        cx = config.SCREEN_WIDTH // 2
        skip_mouse = self._has_finger_events(events)
        for event in events:
            if event.type == pygame.KEYDOWN:
                if self.phase == "CHOICE":
                    if event.key == pygame.K_s:
                        self.command_queue.put("sombra")
                    elif event.key == pygame.K_e:
                        self.command_queue.put("elena")
                    elif event.key == pygame.K_ESCAPE:
                        self.audio_running = False
                        self.change_scene(config.STATE_MENU)
                elif self.phase in ("ENDING_SHADOW", "ENDING_ELENA"):
                    if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE):
                        if self.end_timer > 180:
                            self.audio_running = False
                            self.change_scene(config.STATE_MENU)
                elif self.phase == "DESCENT":
                    if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        self.descent_timer = 999
            elif skip_mouse and event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                continue
            elif self._is_tap_down(event):
                pos = self._event_to_logical_pos(event)
                if pos:
                    lx, ly, _ = pos
                    if self.phase == "CHOICE":
                        if lx < cx:
                            self.command_queue.put("sombra")
                        else:
                            self.command_queue.put("elena")
                    elif self.phase in ("ENDING_SHADOW", "ENDING_ELENA"):
                        if self.end_timer > 180:
                            self.audio_running = False
                            self.change_scene(config.STATE_MENU)
                    elif self.phase == "DESCENT":
                        self.descent_timer = 999

    # ------------------------------------------------------------------ #
    def update(self):
        self.update_fade()
        self.pulse = (math.sin(pygame.time.get_ticks() * 0.003) + 1) * 0.5

        # Partículas de fondo
        for p in self.particles:
            p["y"] += p["vy"]
            p["life"] += 0.01
            if p["y"] > config.SCREEN_HEIGHT or p["life"] > 1:
                self.particles[self.particles.index(p)] = self._new_particle()

        # Comandos de voz
        while not self.command_queue.empty():
            cmd = self.command_queue.get()
            if self.phase == "CHOICE":
                if cmd == "sombra":
                    self.choice_made = "shadow"
                    self.phase       = "ENDING_SHADOW"
                    self.glitch      = 1.0
                elif cmd == "elena":
                    self.choice_made = "elena"
                    self.phase       = "ENDING_ELENA"
                elif cmd in ("salir", "menu"):
                    self.audio_running = False
                    self.change_scene(config.STATE_MENU)

        # --- Fases ---
        if self.phase == "DESCENT":
            self.descent_timer += 1
            if self.descent_timer > 120:
                self.descent_timer = 0
                self.descent_idx  += 1
                if self.descent_idx >= len(self.descent_lines):
                    self.phase = "CHOICE"

        elif self.phase == "CHOICE":
            self.glitch = max(0, self.glitch - 0.02)

        elif self.phase == "ENDING_SHADOW":
            self.end_timer += 1
            self.glitch     = min(1.0, self.glitch + 0.008) # Glitch aumenta en final sombra
            if self.end_timer % 30 == 0:
                self.pulse += 0.5 # Corazón acelerado
            if self.end_timer > 400:
                self.audio_running = False
                self.change_scene(config.STATE_MENU)

        elif self.phase == "ENDING_ELENA":
            self.end_timer += 1
            if self.end_timer > 400:
                self.audio_running = False
                self.change_scene(config.STATE_MENU)

    # ------------------------------------------------------------------ #
    def _draw_nucleus(self):
        cx, cy = config.SCREEN_WIDTH // 2, config.SCREEN_HEIGHT // 2
        t = pygame.time.get_ticks()

        # Anillos pulsantes
        for i in range(5):
            r = int(80 + i * 55 + self.pulse * 20)
            alpha = max(0, 180 - i * 30)
            col = (max(0, 120 - i * 20), 0, max(0, 200 - i * 30))
            s = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(s, (*col, alpha), (r + 2, r + 2), r, 3)
            self.screen.blit(s, (cx - r - 2, cy - r - 2),
                             special_flags=pygame.BLEND_RGB_ADD)

        # Núcleo central
        core_col = (180, 0, 220) if self.choice_made == "shadow" else \
                   (0, 180, 255) if self.choice_made == "elena" else \
                   (80, 0, 120)
        pygame.draw.circle(self.screen, core_col, (cx, cy), int(40 + self.pulse * 15))

    def _glitch_overlay(self):
        if self.glitch <= 0:
            return
        n = int(self.glitch * 18)
        for _ in range(n):
            gx = random.randint(0, config.SCREEN_WIDTH)
            gy = random.randint(0, config.SCREEN_HEIGHT)
            gw = random.randint(20, 300)
            gh = random.randint(2, 12)
            col = (random.randint(100, 255), 0, random.randint(100, 255))
            pygame.draw.rect(self.screen, col, (gx, gy, gw, gh))
        
        # Efecto de "Digital Decay"
        if self.phase in ("CHOICE", "ENDING_SHADOW", "ENDING_ELENA"):
            for _ in range(int(self.glitch * 10)):
                area_x = random.randint(0, config.SCREEN_WIDTH - 50)
                area_y = random.randint(0, config.SCREEN_HEIGHT - 50)
                # Copiar y desplazar un bloque de la pantalla
                sub = self.screen.subsurface((area_x, area_y, 40, 40)).copy()
                self.screen.blit(sub, (area_x + random.randint(-15, 15), area_y + random.randint(-15, 15)))

    def draw(self):
        self.screen.fill((2, 0, 6))
        cx = config.SCREEN_WIDTH  // 2
        cy = config.SCREEN_HEIGHT // 2

        # Partículas de fondo
        for p in self.particles:
            alpha = int(min(255, p["life"] * 200))
            sz = max(1, int(p["size"]))
            s = pygame.Surface((sz * 2, sz * 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*p["col"], alpha), (sz, sz), sz)
            self.screen.blit(s, (int(p["x"]) - sz, int(p["y"]) - sz),
                             special_flags=pygame.BLEND_RGB_ADD)

        self._draw_nucleus()
        self._glitch_overlay()

        # --- DESCENSO ---
        if self.phase == "DESCENT":
            for i, line in enumerate(self.descent_lines[:self.descent_idx + 1]):
                col = config.LIGHT_BLUE if "Elena" in line else \
                      (180, 0, 220) if "SOMBRA" in line else config.WHITE
                surf = self.font_small.render(line, True, col)
                self.screen.blit(surf, (cx - surf.get_width() // 2,
                                        cy - 180 + i * 38))
            skip = self.font_small.render("[ ESPACIO ] Continuar", True, (50, 50, 50))
            self.screen.blit(skip, (cx - skip.get_width() // 2,
                                    config.SCREEN_HEIGHT - 60))

        # --- ELECCIÓN ---
        elif self.phase == "CHOICE":
            self.draw_centered_text(self.font_large, "EL POZO",
                                    (120, 0, 200), cx, 80, glitch=True)

            # Opción Sombra
            s_col = (220, 60, 220)
            self.draw_centered_text(self.font_medium,
                                    "[ S ]  — LA SOMBRA — ", s_col, cx - 280, cy - 40)
            self.draw_centered_text(self.font_small,
                                    "\"Di la Sílaba Final. Sé el Dios.\"",
                                    (160, 40, 160), cx - 280, cy + 10)

            # Divisor
            pygame.draw.line(self.screen, (60, 60, 60),
                             (cx, cy - 80), (cx, cy + 80), 2)

            # Opción Elena
            e_col = (80, 200, 255)
            self.draw_centered_text(self.font_medium,
                                    "[ E ]  — ELENA — ", e_col, cx + 280, cy - 40)
            self.draw_centered_text(self.font_small,
                                    "\"Destrúyelo. Aunque te cueste todo.\"",
                                    (40, 160, 200), cx + 280, cy + 10)

            hint = self.font_small.render(
                "Tecla [ S ] = Sombra    |    Tecla [ E ] = Elena    |    Voz: di el nombre",
                True, (50, 50, 50))
            self.screen.blit(hint, (cx - hint.get_width() // 2,
                                    config.SCREEN_HEIGHT - 50))

        # --- FINAL SOMBRA ---
        elif self.phase == "ENDING_SHADOW":
            alpha = min(255, self.end_timer * 2)
            over  = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT),
                                   pygame.SRCALPHA)
            over.fill((60, 0, 80, min(200, alpha)))
            self.screen.blit(over, (0, 0))

            lines = [
                "Pronuncias la Sílaba Final.",
                "El Vox Dei calla.",
                "El mundo... obedece.",
                "",
                "Reescribiste la realidad a tu imagen.",
                "Existes. El mundo existe.",
                "Pero ya no eres Aris Thorne.",
                "Eres la voz que lo creó todo.",
                "",
                "Elena nunca supo que sobreviviste.",
                "Nadie lo supo.",
            ]
            if self.end_timer > 80:
                for i, line in enumerate(lines):
                    col = (180, 80, 220) if i < 3 else config.WHITE
                    s = self.font_small.render(line, True, col)
                    fade_s = pygame.Surface(s.get_size(), pygame.SRCALPHA)
                    fade_s.blit(s, (0, 0))
                    fade_s.set_alpha(min(255, (self.end_timer - 80) * 3))
                    self.screen.blit(fade_s, (cx - s.get_width() // 2,
                                              120 + i * 38))
            if self.end_timer > 300:
                end_lbl = self.font_medium.render("FIN — EL DIOS SILENCIOSO",
                                                  True, (180, 80, 220))
                self.screen.blit(end_lbl, (cx - end_lbl.get_width() // 2, cy + 180))
                close = self.font_small.render("[ ENTER ] Volver al menú",
                                               True, (60, 60, 60))
                self.screen.blit(close, (cx - close.get_width() // 2,
                                         config.SCREEN_HEIGHT - 50))

        # --- FINAL ELENA ---
        elif self.phase == "ENDING_ELENA":
            alpha = min(255, self.end_timer * 2)
            over  = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT),
                                   pygame.SRCALPHA)
            over.fill((0, 60, 120, min(220, alpha)))
            self.screen.blit(over, (0, 0))

            lines = [
                "\"Elena...\"",
                "",
                "Canalizas todo lo que eres en una sola palabra.",
                "El Vox Dei tiembla.",
                "Tiembla. Y se rompe.",
                "",
                "La línea de tiempo original se restaura.",
                "Aris Thorne murió en el accidente del Sector 4.",
                "El mundo siguió.",
                "",
                "Elena Vance publicó su investigación.",
                "Nadie volvió a construir un Vox Dei.",
            ]
            if self.end_timer > 80:
                for i, line in enumerate(lines):
                    col = config.LIGHT_BLUE if "Elena" in line else \
                          (220, 220, 100) if line.startswith("\"") else config.WHITE
                    s = self.font_small.render(line, True, col)
                    s.set_alpha(min(255, (self.end_timer - 80) * 3))
                    self.screen.blit(s, (cx - s.get_width() // 2,
                                        100 + i * 38))
            if self.end_timer > 300:
                end_lbl = self.font_medium.render("FIN — EL ÚLTIMO ECO",
                                                  True, config.LIGHT_BLUE)
                self.screen.blit(end_lbl, (cx - end_lbl.get_width() // 2, cy + 200))
                close = self.font_small.render("[ ENTER ] Volver al menú",
                                               True, (60, 60, 60))
                self.screen.blit(close, (cx - close.get_width() // 2,
                                         config.SCREEN_HEIGHT - 50))

        self.screen.blit(self.vignette_surf, (0, 0))
        self._draw_objective_hud()
        self.draw_fade()

    def _get_objective(self):
        if self.phase == "DESCENT":
            return "Escucha las voces del Abismo"
        elif self.phase == "CHOICE":
            return "Elige: SOMBRA [S] o ELENA [E]"
        else:
            return "Contempla el desenlace..."

    def _draw_objective_hud(self):
        if self.phase in ("ENDING_SHADOW", "ENDING_ELENA"):
            return
        obj_w, obj_h = 560, 90
        obj_x = config.SCREEN_WIDTH - obj_w - 30
        obj_y = 30
        bg = pygame.Surface((obj_w, obj_h), pygame.SRCALPHA)
        bg.fill((10, 15, 20, 220))
        self.screen.blit(bg, (obj_x, obj_y))
        pygame.draw.rect(self.screen, config.LIGHT_BLUE,
                         (obj_x, obj_y, obj_w, obj_h), 2, border_radius=5)
        title = self.font_small.render("OBJETIVO ACTUAL:", True, config.LIGHT_BLUE)
        self.screen.blit(title, (obj_x + 15, obj_y + 15))
        surf = self.font_small.render("> " + self._get_objective(), True, config.TERMINAL_GREEN)
        self.screen.blit(surf, (obj_x + 20, obj_y + 50))
