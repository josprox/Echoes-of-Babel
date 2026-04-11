# main.py
import pygame
import sys
import os
import config
import database
# Importamos escenas desde sus archivos respectivos
from scenes import BootSequence, WarningScene, MenuScene, DemoEndScene, RetryScene, CURRENT_SESSION
from horror_loading import HorrorLoadingScene
from level_zero import LevelZeroScene
from level_one import LevelOneScene
from level_two import LevelTwoScene
from level_three import LevelThreeScene
from level_four import LevelFourScene

def resource_path(relative_path):
    """ Obtiene la ruta absoluta al recurso, compatible con PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def main():
    database.init_db()
    
    # Inicializar Pygame
    pygame.init()
    
    # Inicializar Audio (Opcional para entornos headless)
    try:
        pygame.mixer.pre_init(44100, -16, 2, 2048)
        pygame.mixer.init()
        print("[SISTEMA] Motor de audio iniciado correctamente.")
    except pygame.error as e:
        print(f"[ADVERTENCIA] No se pudo iniciar el audio: {e}")
        print("[INFO] El juego continuará en modo silencioso.")

    # Resolución lógica interna siempre 1920x1080
    LOGICAL_W, LOGICAL_H = config.SCREEN_WIDTH, config.SCREEN_HEIGHT
    logical_surface = pygame.Surface((LOGICAL_W, LOGICAL_H))

    # Ventana ajustada al escritorio (deja espacio para barra de título y taskbar)
    info = pygame.display.Info()
    desk_w, desk_h = info.current_w, info.current_h
    win_h = desk_h - 80  # margen para barra título + taskbar
    win_w = int(win_h * (LOGICAL_W / LOGICAL_H))
    if win_w > desk_w - 20:
        win_w = desk_w - 20
        win_h = int(win_w * (LOGICAL_H / LOGICAL_W))
    os.environ['SDL_VIDEO_CENTERED'] = '1'
    screen = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
    pygame.display.set_caption(config.TITLE)
    clock = pygame.time.Clock()

    music_file = resource_path("menu_theme.mp3") 
    if not os.path.exists(music_file): music_file = resource_path("menu_theme.ogg")
    if os.path.exists(music_file):
        try:
            pygame.mixer.music.load(music_file)
            pygame.mixer.music.set_volume(0.6)
        except Exception as e: print(f"Error musica: {e}")

    # Diccionario de Escenas
    scenes_dict = {
        config.STATE_BOOT:        BootSequence,
        config.STATE_WARNING:     WarningScene,
        config.STATE_MENU:        MenuScene,
        config.STATE_LEVEL_ZERO:  LevelZeroScene,
        "loading_screen":         lambda s: HorrorLoadingScene(s, CURRENT_SESSION["loading_target"]),
        config.STATE_LEVEL_1:     LevelOneScene,
        config.STATE_LEVEL_2:     LevelTwoScene,
        config.STATE_LEVEL_3:     LevelThreeScene,
        config.STATE_LEVEL_4:     LevelFourScene,
        config.STATE_DEMO_END:    DemoEndScene,
        config.STATE_RETRY:       RetryScene,
    }

    current_state = config.STATE_BOOT  # Empieza desde el prólogo
    
    active_scene = scenes_dict[current_state](logical_surface)

    running = True
    while running:
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                running = False

        # Música dinámica: apagar en todos los niveles de juego
        GAMEPLAY_STATES = {
            config.STATE_LEVEL_ZERO, config.STATE_LEVEL_1,
            config.STATE_LEVEL_2, config.STATE_LEVEL_3, config.STATE_LEVEL_4
        }
        if current_state in GAMEPLAY_STATES and pygame.mixer.music.get_busy():
            pygame.mixer.music.fadeout(1500)

        active_scene.process_events(events)
        active_scene.update()

        if active_scene.next_state is not None:
            if active_scene.next_state == config.STATE_QUIT:
                running = False
                continue

            # Reanudar música al volver al menú
            if current_state in GAMEPLAY_STATES and active_scene.next_state == config.STATE_MENU:
                if os.path.exists(music_file):
                    try: pygame.mixer.music.play(loops=-1, fade_ms=1000)
                    except: pass

            current_state = active_scene.next_state
            active_scene = scenes_dict[current_state](logical_surface)

        active_scene.draw()
        # Escalar superficie lógica al tamaño real de la ventana
        win_size = screen.get_size()
        scaled = pygame.transform.smoothscale(logical_surface, win_size)
        screen.blit(scaled, (0, 0))
        pygame.display.flip()
        clock.tick(config.FPS)

    pygame.mixer.quit()
    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()