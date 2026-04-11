# level_one.py
# Nivel 1 — LA CÁMARA ANECOICA (guion: oscuridad, ECO, pasillo, cadáver, cinta, Oyente, SILENCIO, conducto)

import pygame
import config
import database
from scenes import CURRENT_SESSION
from level_base import BaseLevelScene


class LevelOneScene(BaseLevelScene):

    LEVEL_TITLE   = "LA CÁMARA ANECOICA"
    NEXT_STATE    = config.STATE_LEVEL_2
    WORLD_WIDTH   = 4400
    WORLD_HEIGHT  = 1280
    SPAWN_X       = 200
    SPAWN_Y       = 650

    BG_COLOR      = (2, 2, 4)
    GRID_COLOR    = (8, 10, 8)
    THEME_COLOR   = (0, 160, 255)

    EXIT_RECT_DEF = (4120, 540, 180, 180)

    HOSTILE_FORM  = "cero"
    LEVEL_STATE   = config.STATE_LEVEL_1
    SAVE_PROGRESS = 30

    # Mapa alargado: celda → pasillo → escombros (sillas, pilares) → túnel → salida
    ROOMS_DEF = [
        (40, 380, 440, 520),      # Cámara anecoica (espuma, oscuridad)
        (480, 460, 980, 440),     # Pasillo largo húmedo
        (1460, 400, 1280, 520),   # Cruce / laboratorio derruido
        (2740, 420, 920, 480),    # Laberinto de escombros
        (3660, 440, 700, 440),    # Acceso a conductos
    ]

    WALLS_DEF = [
        # Celda — postes / tanques
        (100, 500, 65, 95), (340, 500, 65, 95),
        (100, 720, 65, 95), (340, 720, 65, 95),
        (200, 420, 120, 45),
        # Umbral celda
        (420, 560, 90, 160),
        # Pasillo — obstáculos
        (620, 520, 75, 200), (880, 560, 70, 180), (1120, 500, 80, 220),
        (1350, 580, 90, 140),
        # Sala superior — equipos caídos
        (1520, 220, 200, 55), (1780, 180, 160, 50), (2040, 240, 90, 280),
        (1580, 420, 320, 50),
        # Cruce central
        (1880, 560, 70, 160), (2180, 520, 70, 200),
        # Escombros — “sillas volcadas”, pilares
        (2820, 500, 95, 280), (3020, 460, 85, 320), (3240, 540, 100, 200),
        (2880, 720, 220, 55), (3140, 760, 260, 50),
        (3360, 480, 70, 340),
        # Cables / pilares colgantes (bloques)
        (2580, 360, 140, 60), (2700, 680, 100, 70),
        # Túnel a ventilación
        (3780, 500, 80, 300), (3960, 460, 70, 360), (4080, 520, 60, 240),
        (4200, 600, 180, 55),
    ]

    ROOM_FLOOR_COLOR = (14, 16, 24)
    WALL_BLOCK_COLOR = (28, 38, 62)

    INTRO_LINES = []
    GHOSTS_CONFIG = []

    LORE_LOGS = [
        {
            "x": 920,
            "y": 640,
            "title": "PLACA — MÓDULO ECO",
            "lines": [
                "MÓDULO ECO — prototipo Vox Dei.",
                "La onda revela geometría; también atrae Oyentes si abusas del sonido.",
                "Forma CERO. Palabra: ECO.",
            ],
        },
        {
            "x": 2380,
            "y": 680,
            "title": "MARCA EN EL SUELO",
            "lines": [
                "Arrastres de silla de ruedas. Algo pesado fue arrastrado hacia el fondo.",
                "El aire huele a ozono y a vendas quemadas.",
            ],
        },
    ]

    def __init__(self, screen):
        super().__init__(screen)
        self.intro_timer = 0
        self.story_phase = 0
        self._tape_was_shown = False
        self._saved_exit = False
        self._left_cell = False
        self.trip_zone = pygame.Rect(2480, 540, 360, 280)
        self.silence_hold = 0

        self.story_panel_lines = [
            "ELENA — Aris… despierta. No intentes abrir los ojos; el tejido está sellado al implante.",
            "Sientes el Vox Dei en la garganta. Di ECO para que el wireframe azul dibuje la celda.",
        ]
        self.unlocks_banner = "Fase 0 · Solo voz/tecla: [ ECO ]"

        self._exit_gate = pygame.Rect(3520, 430, 65, 440)
        self.wall_rects.append(self._exit_gate)

        self.ghosts.append({
            "x": 3200,
            "y": 600,
            "hostile": True,
            "phrases": ["…"],
            "phrase": "",
            "timer": 0,
            "drift_x": 0.0,
            "drift_y": 0.0,
            "alert": 0,
            "alerted": False,
            "hp": 9999,
            "chasing": False,
            "chase_speed": 2.35,
        })

    def _clear_voice_move(self):
        self.voice_move_forward = False
        self.voice_move_backward = False
        self.player.stop()

    def trigger_punishment(self):
        if self.story_phase == 3:
            self.last_cmd_display = "AGUANTA…"
            return
        super().trigger_punishment()

    def _after_first_eco(self):
        self.story_phase = 1
        self.story_panel_lines = [
            "ELENA — Bien. La puerta de contención fue arrancada; debes avanzar a ciegas.",
            "Di AVANZAR, ADELANTE o SEGUIR para caminar en la dirección que miras; PARAR o ALTO para frenar.",
            "También: GIRA IZQUIERDA / GIRA DERECHA. WASD sigue siendo opcional.",
        ]
        self.unlocks_banner = (
            "Fase 1 · Crucero por voz · ARRIBA/ABAJO/IZQUIERDA/DERECHA · LENTO/DESPACIO · ECO · GUARDAR")

    def _open_tape(self):
        self.active_lore = {
            "title": "CIENTÍFICO MUERTO — CINTA",
            "lines": [
                "Día 2… Se han llevado mis ojos. El Director ordenó que nos los quitaran.",
                "Dicen que ver es un pecado. Dicen que ahora solo debemos escuchar.",
                "Dios… el motor de realidad no para de gritar…",
            ],
        }
        self._tape_was_shown = True
        self.last_cmd_display = "ESCUCHAR"

    def _begin_oyente(self):
        self.story_phase = 3
        self._clear_voice_move()
        for g in self.ghosts:
            if g["hostile"]:
                g["x"] = self.player.x + 480
                g["y"] = self.player.y
                g["chasing"] = True
        self.story_panel_lines = [
            "ELENA — ¡Shhh! Es uno de ellos. Escuchó la cinta. Te está buscando.",
            "Di SILENCIO (o tecla .) — apaga el zumbido del implante.",
        ]
        self.unlocks_banner = "Fase 3 · [ SILENCIO ] — quedarte quieto: PARAR / ALTO"

    def _apply_silencio(self):
        self.story_phase = 4
        self.silence_hold = 28
        self._clear_voice_move()
        for g in self.ghosts:
            if g["hostile"]:
                g["chasing"] = False
                g["x"] = 4000
                g["y"] = 180
        self.story_panel_lines = [
            "ELENA — Se ha ido. Estuvo demasiado cerca…",
            "Hacia las ventilaciones: sigue el pulso azul del portal. Croc, croc — cada paso te acerca al pabellón.",
        ]
        self.unlocks_banner = "Fase 4 · Conducto despejado — portal al sector médico"
        self.last_cmd_display = "SILENCIO"
        if self._exit_gate in self.wall_rects:
            self.wall_rects.remove(self._exit_gate)

    def execute_command(self, cmd):
        if cmd in ("menu", "salir", "guardar"):
            super().execute_command(cmd)
            return

        if self.story_phase == 0:
            if cmd == "eco":
                if self.player.char_type == "cero":
                    super().execute_command("eco")
                    self._after_first_eco()
                else:
                    self.last_cmd_display = "SOLO FORMA CERO"
            else:
                self.last_cmd_display = "DI: ECO"
            return

        if self.story_phase == 2:
            if cmd == "escuchar":
                self._open_tape()
            else:
                self.last_cmd_display = "ESCUCHAR"
            return

        if self.story_phase == 3:
            if cmd == "silencio":
                self._apply_silencio()
            elif cmd in ("parar", "detenerse", "alto", "quieto", "espera"):
                super().execute_command(cmd)
            else:
                self.last_cmd_display = "SILENCIO"
            return

        super().execute_command(cmd)

    def process_events(self, events):
        if self.story_phase == 0:
            for event in events:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE:
                        if self.player.char_type == "cero":
                            self.trigger_echo()
                            self._after_first_eco()
                    elif event.key == pygame.K_ESCAPE:
                        self.audio_running = False
                        self.change_scene(config.STATE_MENU)
            # Permite movimiento WASD; filtra ESPACIO para no doblar el ECO
            _skip0 = {pygame.K_SPACE, pygame.K_ESCAPE}
            super().process_events([e for e in events
                                     if not (e.type == pygame.KEYDOWN and e.key in _skip0)])
            return

        if self.story_phase == 2:
            for event in events:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_e:
                        self._open_tape()
                    elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        if self.active_lore is not None:
                            self.active_lore = None
                    elif event.key == pygame.K_ESCAPE:
                        if self.active_lore is not None:
                            self.active_lore = None
                        else:
                            self.audio_running = False
                            self.change_scene(config.STATE_MENU)
            # Permite movimiento; filtra teclas ya gestionadas para evitar conflictos
            _skip2 = {pygame.K_e, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE}
            super().process_events([e for e in events
                                     if not (e.type == pygame.KEYDOWN and e.key in _skip2)])
            return

        if self.story_phase == 3:
            for event in events:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_PERIOD:
                        self._apply_silencio()
                    elif event.key == pygame.K_ESCAPE:
                        self.audio_running = False
                        self.change_scene(config.STATE_MENU)
            # Permite movimiento; filtra teclas ya gestionadas
            _skip3 = {pygame.K_PERIOD, pygame.K_ESCAPE}
            super().process_events([e for e in events
                                     if not (e.type == pygame.KEYDOWN and e.key in _skip3)])
            return

        super().process_events(events)

    def update(self):
        if self.silence_hold > 0:
            self.silence_hold -= 1
            self.base_vision = 30
        else:
            self.base_vision = 80

        super().update()

        if self.story_phase == 1:
            if not self._left_cell and self.player.x > 520:
                self._left_cell = True
                self.story_panel_lines = [
                    "ELENA — El pasillo no está despejado. Tropiezos, pilares, cables colgando.",
                    "Repite ECO si te pierdes. Avanza con calma: LENTO o DESPACIO si quieres menos ruido.",
                ]

            phit = pygame.Rect(int(self.player.x) - 14, int(self.player.y) - 14, 28, 28)
            if phit.colliderect(self.trip_zone):
                self.story_phase = 2
                self._clear_voice_move()
                self._tape_was_shown = False
                self.active_lore = None
                self.story_panel_lines = [
                    "ELENA — Tu pie chocó con algo blando, rígido… un cuerpo en bata destrozada.",
                    "Di ESCUCHAR o pulsa [ E ] para decodificar frecuencias residuales en el polvo.",
                ]
                self.unlocks_banner = "Fase 2 · [ ESCUCHAR ]"

        if self.story_phase == 2 and self._tape_was_shown and self.active_lore is None:
            self._begin_oyente()

        if self.story_phase >= 4 and self.exit_reached and not self._saved_exit:
            self._saved_exit = True
            database.save_game(
                CURRENT_SESSION["slot"], 45,
                self.player.x, self.player.y, self.player.char_type,
                self.player.hp, config.STATE_LEVEL_2)

    def _get_objective(self):
        tasks = [
            "Di ECO [ESPACIO] para ver la celda",
            "Avanza hacia el Sector C",
            "Usa ESCUCHAR [E] en el cadáver",
            "SILENCIO [.] — quieto, te persiguen",
            "Llega al portal de ventilación",
        ]
        return tasks[min(self.story_phase, len(tasks) - 1)]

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
        if self.story_phase == 3 and self.silence_hold == 0:
            veil = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 125))
            self.screen.blit(veil, (0, 0))
        self._draw_objective_hud()
