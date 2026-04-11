# level_two.py
# Nivel 2 — EL PABELLÓN MÉDICO (guion: caída del conducto, goteras, acústica hostil, compuerta, SOMBRA, FUEGO)

import pygame
import config
import database
from scenes import CURRENT_SESSION
from level_base import BaseLevelScene


class LevelTwoScene(BaseLevelScene):

    LEVEL_TITLE      = "EL PABELLÓN MÉDICO"
    NEXT_STATE       = config.STATE_LEVEL_3
    WORLD_WIDTH      = 6000
    WORLD_HEIGHT     = 1680
    SPAWN_X          = 320
    SPAWN_Y          = 900

    BG_COLOR         = (4, 3, 6)
    GRID_COLOR       = (14, 10, 18)
    THEME_COLOR      = (160, 70, 200)

    EXIT_RECT_DEF    = (5580, 780, 200, 200)

    HOSTILE_FORM     = "cero"
    OYENTE_DETECTION = True
    LEVEL_STATE      = config.STATE_LEVEL_2
    SAVE_PROGRESS    = 70

    # Ala alargada: eje principal + alas (quirófano, morgue, farmacia…)
    ROOMS_DEF = [
        (40, 640, 5920, 400),      # Corredor principal
        (40, 120, 620, 480),       # Ala norte A
        (780, 120, 620, 480),
        (1520, 120, 720, 480),
        (2320, 120, 720, 480),
        (3120, 120, 780, 480),
        (3980, 120, 620, 480),
        (4680, 120, 720, 480),
        (40, 1080, 620, 520),      # Ala sur
        (780, 1080, 620, 500),
        (1520, 1080, 720, 520),
        (2320, 1080, 720, 520),
        (3120, 1080, 780, 520),
        (3980, 1080, 620, 520),
        (4680, 1080, 720, 520),
    ]

    WALLS_DEF = [
        # Corredor — camillas, carros, charcos (bloques)
        (420, 680, 90, 280), (720, 700, 85, 260), (1040, 670, 95, 300),
        (1380, 710, 110, 240), (1720, 680, 85, 290), (2060, 695, 90, 270),
        (2420, 670, 100, 310), (2780, 720, 95, 220), (3120, 685, 88, 280),
        (3460, 705, 100, 250), (3820, 675, 92, 300), (4180, 690, 88, 270),
        (4520, 700, 95, 260), (4880, 680, 90, 290), (5220, 710, 85, 240),
        (5560, 695, 80, 270),
        # Recepción norte
        (120, 160, 180, 90), (120, 420, 280, 75), (320, 200, 110, 260),
        # Quirófano
        (1680, 150, 140, 95), (1920, 190, 95, 280),
        # Farmacia sur
        (2440, 1140, 150, 200), (2640, 1150, 110, 95),
        # Aislamiento — camas
        (4920, 160, 120, 360), (5120, 160, 120, 360), (5320, 160, 110, 200),
        # Pilares centrales
        (2900, 660, 70, 360), (3500, 650, 70, 380), (4300, 665, 70, 350),
    ]

    ROOM_FLOOR_COLOR = (12, 9, 18)
    WALL_BLOCK_COLOR = (42, 28, 55)

    INTRO_LINES = []

    GHOSTS_CONFIG = [
        {"x": 1100, "y": 420, "hostile": True, "phrases": ["…¿Quién anda ahí?", "Escucho el agua… o pasos."]},
        {"x": 2100, "y": 1120, "hostile": True, "phrases": ["El silencio es la ley.", "Cada gota miente."]},
        {"x": 2900, "y": 480, "hostile": True, "phrases": ["Ningún sonido escapa.", "Sector C despierto."]},
        {"x": 3700, "y": 920, "hostile": True, "phrases": ["Oí la compuerta…", "¿Quién golpea el acero?"]},
        {"x": 4900, "y": 520, "hostile": True, "phrases": ["INTRUSO.", "La sangre huele fuerte."]},
    ]

    LORE_LOGS = [
        {
            "x": 950,
            "y": 820,
            "title": "GOTERAS — AVISO",
            "lines": [
                "Plop… plop… La acústica aquí es una trampa: cada gota suena a paso.",
                "Si te detienes por paranoia, bien; si corres, los Oyentes te oirán.",
            ],
        },
        {
            "x": 2200,
            "y": 820,
            "title": "NOTA CLÍNICA",
            "lines": [
                "Hipersensibilidad por Vox Dei. Los Oyentes no sufren el sonido: lo usan para cazar.",
            ],
        },
        {
            "x": 3600,
            "y": 820,
            "title": "ELENA — MENSAJE",
            "lines": [
                "Aris: no uses la Sombra más de la cuenta. El fallo del sistema te quema por dentro.",
                "Ve despacio. — E. Vance",
            ],
        },
        {
            "x": 5000,
            "y": 820,
            "title": "ENFERMERA — DIARIO",
            "lines": [
                "Día 14. El ala B sellada. Los pacientes ya no caminan: escuchan. Solo escuchan.",
            ],
        },
    ]

    def __init__(self, screen):
        super().__init__(screen)
        self.intro_timer = 0
        self.story_phase = 0
        self.door_rect = pygame.Rect(4540, 580, 130, 480)
        self.wall_rects.append(self.door_rect)
        self.door_sealed = True
        self.pulse_echo_color = None
        self.end_demo_timer = 0
        self.flash_white = 0
        self._fin_saved = False
        self._story_trigger_x = 3920

        self.story_panel_lines = [
            "ELENA — Caíste del conducto. Estamos en el ala médica; la arquitectura confunde el oído.",
            "Gotas, metal, pasos lejanos… Avanza con voz: AVANZAR / ADELANTE, o LENTO para sigilo.",
            "Los Oyentes patrullan salas contiguas — CORRER o CORRE te delata antes.",
        ]
        self.unlocks_banner = (
            "Voz: crucero AVANZAR·PARAR · GIRA IZQUIERDA/DERECHA · LENTO/DESPACIO · ECO · SILENCIO heredado")

    def process_events(self, events):
        filt = []
        for e in events:
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_TAB and self.story_phase < 2:
                    self.last_cmd_display = "ACÉRCATE A LA COMPUERTA SELLADA"
                    continue
                if e.key == pygame.K_f and self.door_sealed and self.story_phase < 3:
                    self.last_cmd_display = "PRIMERO: SOMBRA (voz o TAB)"
                    continue
            filt.append(e)
        super().process_events(filt)

    def execute_command(self, cmd):
        if cmd in ("menu", "salir", "guardar"):
            super().execute_command(cmd)
            return

        if cmd in ("sombra", "cambiar a sombra") and self.story_phase < 2:
            self.last_cmd_display = "SIGUE EL PASILLO HASTA LA COMPUERTA"
            return

        if self.story_phase == 2 and cmd in ("sombra", "cambiar a sombra"):
            super().execute_command("cambiar a sombra")
            self.story_phase = 3
            self.pulse_echo_color = (220, 35, 55)
            self.story_panel_lines = [
                "SOMBRA — ¡Así está mejor, Arquitecto! El odio genera su propia frecuencia.",
                "La compuerta es solo ruido esperando órdenes. Di FUEGO.",
            ]
            self.unlocks_banner = "Fase 3 · Radar escarlata · FUEGO (voz o F)"
            self.last_cmd_display = "SOMBRA"
            return

        if cmd == "fuego" and self.door_sealed:
            if self.story_phase < 3:
                self.last_cmd_display = "PRIMERO: SOMBRA"
                return
            super().execute_command("fuego")
            self._burst_door()
            return

        super().execute_command(cmd)

    def _burst_door(self):
        self.door_sealed = False
        if self.door_rect in self.wall_rects:
            self.wall_rects.remove(self.door_rect)
        self.player.hp = max(12, self.player.hp - 28)
        self.flash_white = 16
        self.story_panel_lines = [
            "ELENA — ¡¿Qué has hecho?! El acero gritó; dos aullidos responden en el techo y en el pasillo.",
            "¡Aris, levántate o corre! — (Fin del extracto demo)",
        ]
        self.unlocks_banner = "Acceso al siguiente sector desbloqueado"
        self.end_demo_timer = 42
        if not self._fin_saved:
            self._fin_saved = True
            database.save_game(
                CURRENT_SESSION["slot"], 100,
                self.player.x, self.player.y, self.player.char_type,
                self.player.hp, config.STATE_LEVEL_2)

    def update(self):
        super().update()
        if self.story_phase == 0 and self.player.x >= self._story_trigger_x:
            self.story_phase = 2
            self.story_panel_lines = [
                "ELENA — Contención primaria. Sellada desde el exterior. No hay bypass de audio… atrapados.",
                "SOMBRA — Elena te hace cobarde. Di SOMBRA o TAB: somos la llave que rompe el sello.",
            ]
            self.unlocks_banner = "Fase 2 · [ SOMBRA ] / TAB · Elena: tu cuerpo no aguantará mucho"

        if self.flash_white > 0:
            self.flash_white -= 1

        if self.end_demo_timer > 0:
            self.end_demo_timer -= 1
            if self.end_demo_timer <= 0:
                self.audio_running = False
                self.change_scene(config.STATE_LEVEL_3)

    def _get_objective(self):
        if self.end_demo_timer > 0 or (self.story_phase >= 3 and not self.door_sealed):
            return "¡Sal del pabellón médico!"
        elif self.story_phase >= 3 and self.door_sealed:
            return "Rompe la compuerta con FUEGO [F]"
        elif self.story_phase == 2:
            return "Actívate con SOMBRA [TAB]"
        else:
            return "Avanza hasta la compuerta sellada"

    def _draw_objective_hud(self):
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

    def draw(self):
        super().draw()
        if self.flash_white > 0:
            w = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
            a = min(255, self.flash_white * 22)
            w.fill((255, 255, 255, a))
            self.screen.blit(w, (0, 0))
        self._draw_objective_hud()
