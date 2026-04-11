# level_three.py
# Nivel 3 — LA FUNDICIÓN DE PALABRAS (Acción)
# Zona industrial del complejo. Ruido constante que bloquea el sonar.
# Mecánica clave: FUEGO — di "FUEGO" o pulsa F para escupir partículas que iluminan y dañan.
# Boss: El Capataz — un Oyente fusionado con maquinaria. Solo puedes dañarlo con FUEGO.

import math
import pygame
import config
from level_base import BaseLevelScene


class LevelThreeScene(BaseLevelScene):

    LEVEL_TITLE   = "LA FUNDICIÓN DE PALABRAS"
    NEXT_STATE    = config.STATE_LEVEL_4
    WORLD_WIDTH   = 2800
    WORLD_HEIGHT  = 2000
    SPAWN_X       = 200
    SPAWN_Y       = 1000

    BG_COLOR      = (8, 4, 2)
    GRID_COLOR    = (30, 16, 8)
    THEME_COLOR   = (255, 100, 0)   # Naranja fuego / industrial

    EXIT_RECT_DEF = (2550, 850, 200, 200)

    HOSTILE_FORM  = "cero"
    LEVEL_STATE   = config.STATE_LEVEL_3
    SAVE_PROGRESS = 75

    # --- Mapa: Habitaciones y Obstáculos ---
    ROOMS_DEF = [
        # Planta industrial principal
        (100, 600, 2600, 800),
        # Pasarelas superiores (catwalks)
        (100, 200, 700, 300),
        (950, 200, 700, 300),
        (1800, 200, 900, 300),
        # Fosos inferiores
        (100, 1400, 700, 500),
        (900, 1500, 800, 400),
        (1800, 1400, 900, 500),
    ]
    WALLS_DEF = [
        # Maquinaria en planta (izquierda → derecha)
        (340, 650, 220, 320),
        (680, 700, 180, 300),
        (880, 640, 220, 140),
        (1120, 660, 140, 260),
        # Pilares del área del Capataz (rodeando x=1400,y=1000)
        (1340, 820, 55, 55),
        (1560, 820, 55, 55),
        (1340, 1080, 55, 55),
        (1560, 1080, 55, 55),
        # Maquinaria derecha
        (1820, 660, 260, 280),
        (2120, 700, 200, 300),
        (2380, 640, 180, 220),
        # Bloqueos junto al portal de salida
        (2510, 720, 55, 90),
        (2726, 720, 75, 90),
        # Bordes de pasarelas (caída visible)
        (100, 490, 700, 28),
        (950, 490, 700, 28),
        (1800, 490, 900, 28),
        # Escombros en fosos
        (150, 1455, 100, 80),
        (380, 1560, 130, 80),
        (940, 1600, 80, 80),
        (1200, 1680, 120, 60),
        (1820, 1460, 120, 80),
        (2120, 1560, 140, 80),
    ]
    ROOM_FLOOR_COLOR = (22, 12, 5)    # Óxido oscuro (fundición)
    WALL_BLOCK_COLOR = (58, 30, 10)   # Metal óxido industrial

    INTRO_LINES = [
        "LA FUNDICIÓN DE PALABRAS",
        "Ruido industrial. Tu ECO tiene alcance reducido aquí.",
        "Usa FUEGO [ F ] para iluminar y quemar bloqueadores.",
        "El Capataz patrulla el centro. Atácalo con FUEGO.",
    ]

    GHOSTS_CONFIG = [
        # Espectros pasivos — trabajadores muertos
        {
            "x": 600, "y": 500,
            "hostile": False,
            "phrases": [
                "Las máquinas nunca se apagan.",
                "El Capataz grita cuando abre la boca.",
                "Solo el fuego llega a través del ruido.",
            ],
        },
        {
            "x": 800, "y": 1500,
            "hostile": False,
            "phrases": [
                "Fundimos palabras aquí. Literalmente.",
                "Los gritos de las máquinas tapan los nuestros.",
                "Hay un ascensor al fondo. Lleva al Pozo.",
            ],
        },
        {
            "x": 2200, "y": 400,
            "hostile": False,
            "phrases": [
                "Yo intenté escapar por arriba.",
                "El Capataz me atrapó.",
                "Si abre la boca... es tu única oportunidad.",
            ],
        },
        # El Capataz — Boss hostil
        {
            "x": 1400, "y": 1000,
            "hostile": True,
            "phrases": [
                "¡¡SILENCIO EN LA FUNDICIÓN!!",
                "CADA PALABRA TIENE UN PRECIO.",
                "VOX DEI ME DA FORMA.",
                "¡NADIE SALE SIN PERMISO!",
            ],
        },
        # Guardianes menores
        {
            "x": 1000, "y": 800,
            "hostile": True,
            "phrases": [
                "TURNO DE VIGILANCIA.",
                "INTRUSO EN SECTOR ROJO.",
            ],
        },
        {
            "x": 1800, "y": 1200,
            "hostile": True,
            "phrases": [
                "PURGA AUTORIZADA.",
                "ELIMINANDO ANOMALÍA.",
            ],
        },
    ]

    LORE_LOGS = [
        {
            "x": 450, "y": 1000,
            "title": "PLACA OPERACIONAL — MÓDULO PYRO",
            "lines": [
                "MÓDULO PYRO — PROTOTIPO V1.2",
                "Convierte resonancia vocal en plasma termal proyectado.",
                "Activación: voz 'FUEGO' o tecla F.",
                "NOTA: El fuego perfora la interferencia industrial.",
                "Luz generada dura ~3 segundos. Daña entidades hostiles.",
            ],
        },
        {
            "x": 1200, "y": 400,
            "title": "REPORTE TÉCNICO — EL CAPATAZ",
            "lines": [
                "Entidad Clase-Omega. Antiguamente: Ing. Jefe Marcos Vidal.",
                "Fusionado con el núcleo de la prensa hidráulica #7.",
                "Vulnerabilidad confirmada: apertura de cavidad oral (cada ~8 seg).",
                "Lanzamiento de FUEGO durante apertura = daño máximo.",
                "ATENCIÓN: No usar ECO cerca. Amplifica su rango de detección.",
            ],
        },
        {
            "x": 2100, "y": 1000,
            "title": "CARTA FINAL — MARCOS VIDAL",
            "lines": [
                "Si alguien lee esto, el experimento falló.",
                "El Vox Dei no amplifica la voz humana.",
                "La REEMPLAZA.",
                "Yo ya no soy yo. Soy su boca.",
                "Destruye el Pozo. Por favor.",
            ],
        },
    ]

    # Índice del boss en self.ghosts (coincide con orden en GHOSTS_CONFIG)
    _BOSS_IDX = 3

    def __init__(self, screen):
        super().__init__(screen)
        self.story_phase = 0
        self.story_panel_lines = [
            "ELENA — La fundición. El ruido industrial bloquea el sonar.",
            "El Capataz patrulla el centro. Usa FUEGO [F] para iluminarlo y dañarlo.",
        ]
        self.unlocks_banner = "Fase 0 · FUEGO [F] · ECO [ESPACIO]"

    def _get_objective(self):
        if self.story_phase == 0:
            return "Localiza al Capataz en el centro"
        elif self.story_phase == 1:
            return "Ataca al Capataz con FUEGO [F]"
        else:
            return "Llega al portal de salida"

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

    def update(self):
        super().update()
        boss = self.ghosts[self._BOSS_IDX]
        if self.story_phase == 0:
            dist = math.hypot(self.player.x - boss["x"], self.player.y - boss["y"])
            if dist < 600 or boss["hp"] < 100:
                self.story_phase = 1
                self.story_panel_lines = [
                    "ELENA — ¡Es el Capataz! Su única debilidad está en la boca.",
                    "Espera a que la abra y dispara FUEGO [F] en ese instante.",
                ]
                self.unlocks_banner = "Fase 1 · FUEGO cuando abra la boca · ECO [ESPACIO]"
        elif self.story_phase == 1 and boss["hp"] <= 0:
            self.story_phase = 2
            self.story_panel_lines = [
                "ELENA — El Capataz cayó. El ascensor al Pozo está despejado.",
                "Llega al portal de salida.",
            ]
            self.unlocks_banner = "Fase 2 · Portal de salida desbloqueado"

    def draw(self):
        super().draw()
        self._draw_objective_hud()
