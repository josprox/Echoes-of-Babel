# main.py
import asyncio
import pygame
import sys
import os
import config
import database
from platform_compat import IS_WEB, IS_MOBILE
if IS_WEB:
    from web_speech import note_user_interaction, poll_web_voice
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

async def main():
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

    info = pygame.display.Info()
    desk_w, desk_h = info.current_w, info.current_h
    if desk_w <= 1 or desk_h <= 1:
        desk_w, desk_h = 1920, 1080

    if IS_WEB:
        if IS_MOBILE:
            # Móvil: usar todo el ancho disponible para maximizar área de juego
            win_w = max(desk_w - 4, 320)
            win_h = int(win_w * (LOGICAL_H / LOGICAL_W))
            if win_h > desk_h - 8:
                win_h = max(desk_h - 8, 240)
                win_w = int(win_h * (LOGICAL_W / LOGICAL_H))
        else:
            win_h = min(max(desk_h, 400) - 24, 900)
            win_w = int(win_h * (LOGICAL_W / LOGICAL_H))
            if win_w > desk_w - 16:
                win_w = max(desk_w - 16, 320)
                win_h = int(win_w * (LOGICAL_H / LOGICAL_W))
        ww, wh = max(320, win_w), max(240, win_h)
        try:
            _scaled = getattr(pygame, "SCALED", 0)
            if _scaled:
                screen = pygame.display.set_mode((ww, wh), _scaled)
            else:
                screen = pygame.display.set_mode((ww, wh))
        except TypeError:
            screen = pygame.display.set_mode((ww, wh))
    else:
        win_h = desk_h - 80
        win_w = int(win_h * (LOGICAL_W / LOGICAL_H))
        if win_w > desk_w - 20:
            win_w = desk_w - 20
            win_h = int(win_w * (LOGICAL_H / LOGICAL_W))
        os.environ['SDL_VIDEO_CENTERED'] = '1'
        screen = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
    pygame.display.set_caption(config.TITLE)
    clock = pygame.time.Clock()

    mp3_path = resource_path("menu_theme.mp3")
    ogg_path = resource_path("menu_theme.ogg")
    if IS_WEB:
        # En navegador OGG suele ir mejor que MP3 con SDL_mixer/WASM.
        if os.path.exists(ogg_path):
            music_file = ogg_path
        elif os.path.exists(mp3_path):
            music_file = mp3_path
        else:
            music_file = mp3_path
    else:
        if os.path.exists(mp3_path):
            music_file = mp3_path
        else:
            music_file = ogg_path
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

    current_state = config.STATE_BOOT
    active_scene = scenes_dict[current_state](logical_surface)

    web_user_engaged = False
    web_touch_types = (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.KEYDOWN)
    for _ft_attr in ("FINGERDOWN", "FINGERUP", "FINGERMOTION"):
        _ft_val = getattr(pygame, _ft_attr, None)
        if _ft_val is not None:
            web_touch_types = web_touch_types + (_ft_val,)

    running = True
    while running:
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                running = False
            if IS_WEB and event.type in web_touch_types:
                web_user_engaged = True
                note_user_interaction()

        GAMEPLAY_STATES = {
            config.STATE_LEVEL_ZERO, config.STATE_LEVEL_1,
            config.STATE_LEVEL_2, config.STATE_LEVEL_3, config.STATE_LEVEL_4
        }
        if current_state in GAMEPLAY_STATES and pygame.mixer.music.get_busy():
            pygame.mixer.music.fadeout(1500)

        active_scene.process_events(events)
        if IS_WEB:
            try:
                poll_web_voice(active_scene)
            except Exception:
                pass
        active_scene.update()

        if active_scene.next_state is not None:
            if active_scene.next_state == config.STATE_QUIT:
                running = False
                continue

            if current_state in GAMEPLAY_STATES and active_scene.next_state == config.STATE_MENU:
                if os.path.exists(music_file):
                    try: pygame.mixer.music.play(loops=-1, fade_ms=1000)
                    except: pass

            current_state = active_scene.next_state
            active_scene = scenes_dict[current_state](logical_surface)

        if IS_WEB and web_user_engaged and current_state == config.STATE_MENU:
            if os.path.exists(music_file) and pygame.mixer.get_init():
                if not pygame.mixer.music.get_busy():
                    try:
                        pygame.mixer.music.play(-1, fade_ms=1200)
                    except Exception:
                        pass

        active_scene.draw()
        win_size = screen.get_size()
        ww, wh = win_size[0], win_size[1]
        if ww < 2 or wh < 2:
            ww, wh = max(ww, 320), max(wh, 240)
        scaled = pygame.transform.smoothscale(logical_surface, (ww, wh))
        screen.blit(scaled, (0, 0))
        pygame.display.flip()
        clock.tick(config.FPS)
        await asyncio.sleep(0)

    pygame.mixer.quit()
    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    asyncio.run(main())
