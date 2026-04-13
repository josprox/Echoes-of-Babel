# level_zero.py
import pygame
import config
import random
import math
import array
import threading
import queue
import json
import time
from scenes import Scene, CURRENT_SESSION
from platform_compat import AUDIO_AVAILABLE, IS_WEB, IS_MOBILE

if AUDIO_AVAILABLE:
    import pyaudio
    from vosk import Model, KaldiRecognizer

class LevelZeroScene(Scene):
    def __init__(self, screen):
        super().__init__(screen)
        
        # --- ESTADOS DEL NIVEL ---
        self.phase = "EXPLORE"
        self.phase_timer = 0
        self.anim_timer = 0 
        
        # Centro de la pantalla (Quirófano)
        self.cx = config.SCREEN_WIDTH // 2
        self.cy = config.SCREEN_HEIGHT // 2

        # --- JUGADOR ---
        self.player_x = self.cx - 3000
        self.player_y = self.cy
        self.player_speed = 5
        self.player_state = "stand" 
        self.player_blood = False
        self.player_blind = False

        # --- NARRATIVA Y MISIONES ---
        self.story_step = 0 
        self.pending_story_trigger = None # Guarda la acción para cuando se cierre la nota
        
        # --- LÓGICA DE PUERTAS ---
        self.door0_state = "closed" 
        self.door0_y = 0
        self.door1_state = "closed" 
        self.door1_y = 0
        self.door2_state = "closed" 
        self.door2_y = 0

        # --- ENTORNO ---
        self.bed_rect = pygame.Rect(self.cx - 50, self.cy - 100, 100, 200)
        
        # --- NPCS E INTERACTUABLES ---
        self.npcs = {
            "grabadora": {"name": "Grabadora Personal", "x": self.cx - 2900, "y": self.cy - 100, "color": config.YELLOW_ICON, "tx": self.cx - 2900, "ty": self.cy - 100},
            "nota": {"name": "Nota Manuscrita", "x": self.cx - 2550, "y": self.cy + 150, "color": config.YELLOW_ICON, "tx": self.cx - 2550, "ty": self.cy + 150},
            "plano": {"name": "Plano del Proyecto", "x": self.cx - 1600, "y": self.cy - 80, "color": config.YELLOW_ICON, "tx": self.cx - 1600, "ty": self.cy - 80},
            "terminal": {"name": "Terminal de Acceso", "x": self.cx - 660, "y": self.cy - 60, "color": config.YELLOW_ICON, "tx": self.cx - 660, "ty": self.cy - 60},
            "elena": {"name": "Dra. Elena Vance", "x": self.cx - 250, "y": self.cy + 150, "color": config.LIGHT_BLUE, "tx": self.cx - 250, "ty": self.cy + 150},
            "asistente": {"name": "Asistente Médico", "x": self.cx + 250, "y": self.cy - 50, "color": (150, 150, 150), "tx": self.cx + 250, "ty": self.cy - 50, "anim_x": 0, "anim_y": 0}
        }
        
        self.assistant_item = None 

        # --- OBJETOS INTERACTIVOS ---
        self.items = [
            {"id": "anestesia", "name": "Anestesia Local", "x": self.cx - 450, "y": self.cy - 100, "collected": False},
            {"id": "bisturi", "name": "Bisturí Láser", "x": self.cx + 450, "y": self.cy - 100, "collected": False},
            {"id": "chip", "name": "Implante Vox Dei", "x": self.cx, "y": self.cy - 300, "collected": False}
        ]
        self.items_collected = 0
        self.near_interactable = None 

        # --- SISTEMA DE DIÁLOGO Y NOTAS ---
        self.dialogue_queue = []
        self.current_dialogue = None
        self.dialogue_char_idx = 0
        self.dialogue_timer = 0
        self.typing_active = False
        
        self.reading_note = None 

        # --- SISTEMA DE ENTRADA (HÍBRIDO: VOZ Y TECLADO) ---
        self.user_input = ""
        self.command_queue = queue.Queue()
        self.audio_running = AUDIO_AVAILABLE
        if self.audio_running:
            threading.Thread(target=self.audio_task, daemon=True).start()
        
        # --- EFECTOS VISUALES ---
        self.sprites = self._generate_sprites()
        self.particles = []
        self.camera_shake = 0
        self.damage_flash = 0
        self.glitch_intensity = 0.0
        self.surgery_darkness = 0 
        self.blackout_alpha = 0.0  

        # --- AUDIO GENERADO ---
        self.snd_door = self._gen_beep(100, 0.4, 0.3)
        self.snd_type = self._gen_beep(800, 0.02, 0.1)
        self.snd_pickup = self._gen_beep(1200, 0.1, 0.2)
        self.snd_cut = self._gen_flesh_cut()
        self.snd_scream = self._gen_scream()
        self.snd_error = self._gen_beep(150, 0.15, 0.3)
        self.snd_whisper = self._gen_beep(200, 0.5, 0.4)

        # --- Touch controls (mobile web) ---
        self._touch_move_dir = None
        self._touch_move_finger = None
        self._DPAD_CX, self._DPAD_CY, self._DPAD_R = 220, 840, 170
        self._DPAD_DEAD = 45
        self._ACT_BTNS = [
            ("interact", (1480, 800, 200, 120)),
            ("close",    (1480, 660, 200, 120)),
        ]
        self._touch_overlay = None
        if IS_MOBILE:
            self._touch_overlay = self._create_touch_overlay_lz()

        self._add_dialogue("SISTEMA", "NUEVO OBJETIVO: Escucha la última bitácora en tu Grabadora Personal.", config.TERMINAL_GREEN)

    def audio_task(self):
        while self.audio_running:
            stream = None
            p = None
            try:
                model = Model("model")
                grammar = '["a", "be", "ve", "uve", "e", "ele", "el", "b", "l", "borrar", "babel", "papel", "bubble", "pabel", "vabel", "mabel", "vavel", "bábel", "travel", "[unk]"]'
                rec = KaldiRecognizer(model, 16000, grammar)
                p = pyaudio.PyAudio()
                stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=4096)
                stream.start_stream()
                
                last_processed_idx = 0
                
                def process_word(w):
                    if w in ["be", "ve", "uve", "b"]: self.command_queue.put("B")
                    elif w == "a": self.command_queue.put("A")
                    elif w == "e": self.command_queue.put("E")
                    elif w in ["ele", "el", "l"]: self.command_queue.put("L")
                    elif w == "borrar": self.command_queue.put("DEL")
                    elif any(x in w for x in ["babel", "papel", "bubble", "pabel", "vabel", "mabel", "vavel", "bábel", "travel"]):
                        self.command_queue.put("BABEL_FULL")

                while self.audio_running:
                    data = stream.read(4096, exception_on_overflow=False)
                    
                    if rec.AcceptWaveform(data):
                        res_dict = json.loads(rec.Result())
                        words = res_dict.get("text", "").lower().split()
                        for i in range(last_processed_idx, len(words)):
                            process_word(words[i])
                        last_processed_idx = 0 
                    else:
                        partial_dict = json.loads(rec.PartialResult())
                        words = partial_dict.get("partial", "").lower().split()
                        if len(words) > last_processed_idx:
                            for i in range(last_processed_idx, len(words)):
                                process_word(words[i])
                            last_processed_idx = len(words)
                            
            except Exception:
                time.sleep(0.5)
            finally:
                if stream: 
                    try: stream.stop_stream(); stream.close()
                    except Exception: pass
                if p: 
                    try: p.terminate()
                    except Exception: pass

    def _gen_beep(self, freq, duration, vol):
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

    def _gen_flesh_cut(self):
        sample_rate = 44100
        duration = 0.5
        n_samples = int(sample_rate * duration)
        buf = array.array('h', [0] * n_samples)
        for i in range(n_samples):
            t = i / sample_rate
            saw = (i % 100) / 100.0 * 2 - 1
            env = math.exp(-t * 5)
            val = int(saw * 32767 * 0.8 * env)
            buf[i] = val
        return pygame.mixer.Sound(buffer=buf)

    def _gen_scream(self):
        sample_rate = 44100
        duration = 1.5
        n_samples = int(sample_rate * duration)
        buf = array.array('h', [0] * n_samples)
        for i in range(n_samples):
            t = i / sample_rate
            freq = max(50, 1500 - (t * 1000))
            saw = (i % int(sample_rate/freq)) / (sample_rate/freq) * 2 - 1 if freq > 0 else 0
            noise = random.uniform(-1, 1)
            env = math.exp(-t * 2)
            val = int(((saw * 0.6) + (noise * 0.4)) * 32767 * env * 1.5)
            buf[i] = max(-32767, min(32767, val))
        return pygame.mixer.Sound(buffer=buf)

    def _generate_sprites(self):
        c = {
            '0': None, 'a': (200, 200, 200), 'd': (100, 100, 100), 'e': (50, 50, 50),
            'g': (0, 200, 100), 'c': (0, 255, 255), 'r': (180, 0, 0), 'w': (255, 255, 255)
        }
        maps = {
            "anestesia": [
                "0000a0000", "0000a0000", "0000a0000", "00daaad00",
                "00dggg000", "00dggg000", "00dggg000", "00daaad00", "0ddddddd0"
            ],
            "bisturi": [
                "000000w00", "00000aw00", "0000aaw00", "000aa0000",
                "00da00000", "0dd000000", "dd0000000"
            ],
            "chip": [
                "eeedeedee", "eddddddde", "eddcwcdee", "edcwwwcde",
                "eddcwcdee", "eddddddde", "eeedeedee"
            ]
        }
        res = {}
        for name, smap in maps.items():
            max_width = max(len(row) for row in smap)
            surf = pygame.Surface((max_width * 5, len(smap) * 5), pygame.SRCALPHA)
            for row_idx, row in enumerate(smap):
                for col_idx, char in enumerate(row):
                    color = c.get(char)
                    if color:
                        pygame.draw.rect(surf, color, (col_idx*5, row_idx*5, 5, 5))
            res[name] = surf
        return res

    def _add_dialogue(self, speaker, text, color, action=None):
        self.dialogue_queue.append({"speaker": speaker, "text": text, "color": color, "action": action})

    def _trigger_pending_story(self):
        """ Ejecuta la acción que quedó en pausa hasta cerrar una nota. """
        if self.pending_story_trigger == "nota":
            self._add_dialogue("SISTEMA", "Puerta de la Oficina abierta. Desciende por las escaleras a los Archivos.", config.TERMINAL_GREEN, action="open_door0")
        elif self.pending_story_trigger == "plano":
            self._add_dialogue("SISTEMA", "Puerta de los Archivos abierta. Sal al Pasillo de Descontaminación.", config.TERMINAL_GREEN, action="open_door1")
        self.pending_story_trigger = None

    def _spawn_blood(self, x, y, amount):
        for _ in range(amount):
            self.particles.append({
                "x": x + random.randint(-15, 15), "y": y + random.randint(-15, 15),
                "vx": (random.random() - 0.5) * 10, "vy": (random.random() - 0.5) * 10,
                "life": 1.0, "color": config.RED_BLOOD
            })

    # ---- Touch controls (mobile web) ---- #
    def _create_touch_overlay_lz(self):
        overlay = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
        cx, cy, r = self._DPAD_CX, self._DPAD_CY, self._DPAD_R
        tc = config.LIGHT_BLUE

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
        labels = {"interact": "INTERACTUAR", "close": "CERRAR"}
        for name, rect_def in self._ACT_BTNS:
            br = pygame.Rect(*rect_def)
            pygame.draw.rect(overlay, (255, 255, 255, 22), br, border_radius=14)
            pygame.draw.rect(overlay, (255, 255, 255, 55), br, 2, border_radius=14)
            txt = btn_font.render(labels.get(name, name), True, tc)
            overlay.blit(txt, (br.centerx - txt.get_width() // 2,
                               br.centery - txt.get_height() // 2))
        return overlay

    def _lz_on_touch_down(self, lx, ly, finger_id):
        dx = lx - self._DPAD_CX
        dy = ly - self._DPAD_CY
        dist = (dx * dx + dy * dy) ** 0.5
        if dist < self._DPAD_R:
            self._touch_move_finger = finger_id
            if dist < self._DPAD_DEAD:
                self._touch_move_dir = None
            elif abs(dx) > abs(dy):
                self._touch_move_dir = (1 if dx > 0 else -1, 0)
            else:
                self._touch_move_dir = (0, 1 if dy > 0 else -1)
            return
        for name, rect_def in self._ACT_BTNS:
            br = pygame.Rect(*rect_def)
            if br.collidepoint(int(lx), int(ly)):
                if name == "interact":
                    self._touch_interact()
                elif name == "close":
                    self._touch_close()
                return

    def _lz_on_touch_move(self, lx, ly, finger_id):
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

    def _lz_on_touch_up(self, finger_id):
        if finger_id == self._touch_move_finger:
            self._touch_move_finger = None
            self._touch_move_dir = None

    def _touch_interact(self):
        """Simulates pressing E / SPACE / ENTER depending on context."""
        if self.reading_note:
            self.reading_note = None
            self.snd_pickup.play()
            self._trigger_pending_story()
            return
        if self.current_dialogue:
            return
        if self.phase == "EXPLORE" and self.near_interactable:
            evt = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e, unicode="e")
            pygame.event.post(evt)
        elif self.phase == "SURGERY_START":
            evt = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, unicode="a")
            pygame.event.post(evt)
        elif self.phase == "SURGERY_A_DONE":
            evt = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c, unicode="c")
            pygame.event.post(evt)

    def _touch_close(self):
        """Simulates pressing ESC."""
        if self.reading_note:
            self.reading_note = None
            self.snd_pickup.play()
            self._trigger_pending_story()
        else:
            self.change_scene(config.STATE_WARNING)

    def _draw_touch_controls_lz(self):
        if not IS_MOBILE or self._touch_overlay is None:
            return
        self.screen.blit(self._touch_overlay, (0, 0))
        if self._touch_move_dir is not None:
            ddx, ddy = self._touch_move_dir
            hx = self._DPAD_CX + ddx * 85
            hy = self._DPAD_CY + ddy * 85
            hs = pygame.Surface((86, 86), pygame.SRCALPHA)
            pygame.draw.circle(hs, (*config.LIGHT_BLUE, 75), (43, 43), 42)
            self.screen.blit(hs, (int(hx) - 43, int(hy) - 43))

    def process_events(self, events):
        # --- Touch input (todas las plataformas) ---
        skip_mouse = self._has_finger_events(events)
        for event in events:
            if skip_mouse and event.type in (
                    pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP,
                    pygame.MOUSEMOTION):
                continue
            pos = self._event_to_logical_pos(event)
            if pos is not None:
                lx, ly, fid = pos
                if self._is_tap_down(event):
                    self._lz_on_touch_down(lx, ly, fid)
                elif self._is_drag(event):
                    self._lz_on_touch_move(lx, ly, fid)
                elif self._is_tap_up(event):
                    self._lz_on_touch_up(fid)

        for event in events:
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.reading_note:
                        self.reading_note = None 
                        self.snd_pickup.play()
                        self._trigger_pending_story()
                    else:
                        self.change_scene(config.STATE_WARNING)

                if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    if self.reading_note:
                        self.reading_note = None
                        self.snd_pickup.play()
                        self._trigger_pending_story()
                        continue

                # --- SISTEMA DE TECLADO PARA LA SÍLABA ---
                if self.phase == "INPUT_BABEL" and not self.typing_active and not self.dialogue_queue:
                    if event.key == pygame.K_BACKSPACE:
                        self.user_input = self.user_input[:-1]
                        if self.snd_type and pygame.mixer.get_init(): self.snd_type.play()
                    elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        if self.user_input == "BABEL":
                            self.phase = "DISASTER"
                            if self.snd_scream and pygame.mixer.get_init(): self.snd_scream.play()
                        else:
                            self.user_input = ""
                            if self.snd_error and pygame.mixer.get_init(): self.snd_error.play()
                    elif event.unicode.isalpha() and len(self.user_input) < 5:
                        self.user_input += event.unicode.upper()
                        if self.snd_type and pygame.mixer.get_init(): self.snd_type.play()

                # --- INTERACCIÓN CON 'E' ---
                if event.key == pygame.K_e and self.phase == "EXPLORE" and not self.reading_note:
                    if self.current_dialogue: continue
                        
                    if self.near_interactable == "grabadora":
                        self.story_step = 1
                        self._add_dialogue("GRABACIÓN (DR. THORNE)", "Bitácora de voz. Todo está listo en el quirófano principal.", (150, 150, 150))
                        self._add_dialogue("GRABACIÓN (DR. THORNE)", "El Vox Dei está ensamblado... pero no puedo evitar temblar. Si fallo, la resonancia matará a todos en el Sector 4.", (150, 150, 150))
                        
                    elif self.near_interactable == "nota":
                        self.story_step = 2
                        if self.snd_pickup and pygame.mixer.get_init(): self.snd_pickup.play()
                        self.reading_note = {
                            "title": "NOTA MANUSCRITA (Aris Thorne)",
                            "body": "No puedo dormir.\n\nEl zumbido en los muros no se detiene. Elena dice que son las tuberías, pero yo sé que es el idioma.\n\nMe están llamando.\n\nEl Vox Dei tiene que funcionar. Tengo que silenciar esto cueste lo que cueste.",
                            "type": "handwritten"
                        }
                        self.pending_story_trigger = "nota" 
                        
                    elif self.near_interactable == "plano":
                        self.story_step = 3
                        if self.snd_pickup and pygame.mixer.get_init(): self.snd_pickup.play()
                        self.reading_note = {
                            "title": "ESQUEMAS: IMPLANTE VOX DEI",
                            "body": "ADVERTENCIA DE DISEÑO:\n\nEl implante neural 'Vox Dei' está diseñado para decodificar ondas estacionarias del universo.\n\nSin embargo, la carga sensorial requiere extirpar los nervios ópticos del paciente para redirigir la energía al córtex auditivo.\n\nEl fracaso en la calibración vocal resultará en una implosión cognitiva inmediata.",
                            "type": "official"
                        }
                        self.pending_story_trigger = "plano" 

                    elif self.near_interactable == "terminal":
                        self.story_step = 4
                        self._add_dialogue("SISTEMA", "Reconocimiento biométrico aceptado. Bienvenido, Arquitecto Thorne.", config.TERMINAL_GREEN)
                        self._add_dialogue("SISTEMA", "RECOMENDACIÓN MÉDICA: La conexión directa del 'Vox Dei' al SNC tiene una tasa de mortalidad del 89%.", config.TERMINAL_AMBER)
                        self._add_dialogue("SISTEMA", "ADVERTENCIA: Las vibraciones ultrasónicas causarán necrosis ocular severa. ¿Anular protocolos?", config.TERMINAL_AMBER)
                        self._add_dialogue("DR. ARIS THORNE", "Anula los protocolos de seguridad. Abre la puerta del Quirófano.", (180, 180, 180), action="open_door2")
                        self._add_dialogue("SISTEMA", "Protocolos anulados. Compuerta del Quirófano Principal abierta. Proceda.", config.TERMINAL_GREEN)

                    elif self.near_interactable == "elena":
                        self.story_step = 5
                        self._add_dialogue("DRA. ELENA VANCE", "Aris... Las advertencias no exageran. El Vox Dei no está listo para el tejido humano.", (180, 180, 180))
                        self._add_dialogue("DR. ARIS THORNE", "El lenguaje primordial está en la estática, Elena. Si no anclo el receptor directo a mi tráquea, moriremos.", (180, 180, 180))
                        self._add_dialogue("DRA. ELENA VANCE", "Te vas a destrozar la garganta. La sobrecarga sensorial te quemará los nervios ópticos desde adentro.", (180, 180, 180))
                        self._add_dialogue("DR. ARIS THORNE", "Es el precio por escuchar la voz de Dios. Dile al asistente que prepare la mesa.", (180, 180, 180))
                    
                    elif self.near_interactable == "asistente":
                        self.story_step = 6
                        self._add_dialogue("ASISTENTE MÉDICO", "Doctor Thorne. El quirófano está esterilizado y los servidores rindiendo al 100%.", (150, 150, 150))
                        self._add_dialogue("ASISTENTE MÉDICO", "La anestesia, el bisturí láser y el implante están sobre las mesas de acero. Recójalos para su cirugía.", (150, 150, 150))
                    
                    elif self.near_interactable in ["anestesia", "bisturi", "chip"]:
                        for item in self.items:
                            if item["id"] == self.near_interactable and not item["collected"]:
                                item["collected"] = True
                                self.items_collected += 1
                                if self.snd_pickup and pygame.mixer.get_init(): self.snd_pickup.play()
                                self.near_interactable = None
                                
                                if self.items_collected == 3:
                                    self.story_step = 7
                                    self._add_dialogue("SISTEMA", "Equipo quirúrgico completo. Acércate a la camilla central y presiona [ E ] para acostarte.", config.TERMINAL_GREEN)
                                break
                    
                    elif self.near_interactable == "bed":
                        self.phase = "SURGERY_START"
                        self.player_state = "bed"
                        self.player_x = self.cx
                        self.player_y = self.cy
                        self.surgery_darkness = 50
                        
                        self.npcs["elena"]["tx"] = self.cx - 50
                        self.npcs["elena"]["ty"] = self.cy - 10
                        self.npcs["asistente"]["tx"] = self.cx + 50
                        self.npcs["asistente"]["ty"] = self.cy - 10
                        self.assistant_item = "anestesia"

                        self._add_dialogue("DRA. ELENA VANCE", "Inyectando anestesia local. Que Dios nos perdone por lo que vamos a hacer.", (180, 180, 180))
                        self._add_dialogue("SISTEMA", "[!] PROCEDIMIENTO 1: Presiona [ A ] para usar el bisturí y anclar físicamente el Vox Dei a tu tráquea.", config.TERMINAL_AMBER)

                # --- CIRUGÍA ---
                elif self.phase == "SURGERY_START" and event.key == pygame.K_a:
                    self.phase = "SURGERY_A_ANIM" 
                    self.anim_timer = 0
                    self.assistant_item = "bisturi"
                    self.dialogue_queue.clear()
                    self.current_dialogue = None

                elif self.phase == "SURGERY_A_DONE" and event.key == pygame.K_c:
                    self.phase = "SURGERY_C_ANIM"
                    self.anim_timer = 0
                    self.assistant_item = "chip"
                    self.dialogue_queue.clear()
                    self.current_dialogue = None


    def update(self):
        self.update_fade()
        
        # --- GESTIÓN DE INPUT DE VOZ ---
        while not self.command_queue.empty():
            cmd = self.command_queue.get()
            if self.phase == "INPUT_BABEL" and not self.dialogue_queue and not self.typing_active:
                if cmd in ["B", "A", "E", "L"]:
                    if len(self.user_input) < 5:
                        self.user_input += cmd
                        if self.snd_type: self.snd_type.play()
                        if self.user_input == "BABEL":
                            self.phase = "DISASTER"
                            if self.snd_scream: self.snd_scream.play()
                elif cmd == "DEL":
                    if len(self.user_input) > 0:
                        self.user_input = self.user_input[:-1]
                        self.snd_type.play()
                elif cmd == "BABEL_FULL":
                    self.user_input = "BABEL"
                    self.phase = "DISASTER"
                    self.snd_scream.play()

        # --- LERP DE NPCS ---
        for key, npc in self.npcs.items():
            if "tx" in npc:
                npc["x"] += (npc["tx"] - npc["x"]) * 0.08
                npc["y"] += (npc["ty"] - npc["y"]) * 0.08
            
            if "anim_x" in npc:
                npc["anim_x"] *= 0.8
                npc["anim_y"] *= 0.8

        # --- ANIMACIÓN DE PUERTAS Y BLOQUEOS ---
        if self.player_x > self.cx - 2350 and self.door0_state in ["opening", "open"]:
            self.door0_state = "closing"
            self.snd_door.play()
        if self.door0_state == "opening" and self.door0_y < 300: self.door0_y += 5
        elif self.door0_state == "opening" and self.door0_y >= 300: self.door0_state = "open"
        elif self.door0_state == "closing" and self.door0_y > 0: self.door0_y -= 15
        elif self.door0_state == "closing" and self.door0_y <= 0: self.door0_state = "closed_forever"

        if self.player_x > self.cx - 1350 and self.door1_state in ["opening", "open"]:
            self.door1_state = "closing"
            self.snd_door.play()
        if self.door1_state == "opening" and self.door1_y < 300: self.door1_y += 5
        elif self.door1_state == "opening" and self.door1_y >= 300: self.door1_state = "open"
        elif self.door1_state == "closing" and self.door1_y > 0: self.door1_y -= 15
        elif self.door1_state == "closing" and self.door1_y <= 0: self.door1_state = "closed_forever"

        if self.player_x > self.cx - 550 and self.door2_state in ["opening", "open"]:
            self.door2_state = "closing"
            self.snd_door.play()
        if self.door2_state == "opening" and self.door2_y < 200: self.door2_y += 5
        elif self.door2_state == "opening" and self.door2_y >= 200: self.door2_state = "open"
        elif self.door2_state == "closing" and self.door2_y > 0: self.door2_y -= 15
        elif self.door2_state == "closing" and self.door2_y <= 0: self.door2_state = "closed_forever"
        
        # --- CINEMÁTICAS DE CIRUGÍA ---
        if self.phase == "SURGERY_A_ANIM":
            self.anim_timer += 1
            self.npcs["asistente"]["anim_x"] = -30
            self.npcs["asistente"]["anim_y"] = -10
            
            if self.anim_timer == 20:
                self.snd_cut.play()
                self.damage_flash = 255
                self.camera_shake = 20
                self.player_blood = True
                self.surgery_darkness = 150
                self._spawn_blood(self.cx, self.cy - 10, 80)
                
            if self.anim_timer > 60:
                self.phase = "SURGERY_A_DONE"
                self._add_dialogue("DR. ARIS THORNE", "¡AAGGHH! ¡QUEMA!", config.RED_BLOOD)
                self.snd_whisper.play()
                self._add_dialogue("LA SOMBRA", "(Bien... deja que el metal frío abra paso a las verdaderas palabras...)", (150, 0, 150))
                self._add_dialogue("SISTEMA", "[!] DAÑO VOCAL CRÍTICO. PROCEDIMIENTO 2: Presiona [ C ] para extirpar los nervios ópticos y evitar aneurisma.", config.TERMINAL_AMBER)

        elif self.phase == "SURGERY_C_ANIM":
            self.anim_timer += 1
            self.npcs["asistente"]["anim_x"] = -30
            self.npcs["asistente"]["anim_y"] = -20

            if self.anim_timer == 20:
                self.snd_cut.play()
                self.damage_flash = 255
                self.camera_shake = 30
                self.player_blind = True
                self.surgery_darkness = 220 
                self._spawn_blood(self.cx - 15, self.cy - 30, 50)
                self._spawn_blood(self.cx + 15, self.cy - 30, 50)

            if self.anim_timer > 60:
                self.phase = "INPUT_BABEL"
                self._add_dialogue("DR. ARIS THORNE", "Mis ojos... Elena, ya no veo nada... Pero el zumbido... las frecuencias son hermosas.", (180, 180, 180))
                self.snd_whisper.play()
                self._add_dialogue("LA SOMBRA", "(Ya no los necesitas para ver el rostro de la creación.)", (150, 0, 150))
                self._add_dialogue("DRA. ELENA VANCE", "¡ARIS, TUS SIGNOS VITALES! ¡LOS SERVIDORES COLAPSAN! ¡NO LO HAGAS!", (180, 180, 180))
                self._add_dialogue("SISTEMA", "ENLACE VOCAL DIRECTO ESTABLECIDO. ESPERANDO SÍLABA MAESTRA...", config.RED_BLOOD)

        # --- GESTIÓN DE DIÁLOGOS (AUMENTO DE VELOCIDAD) ---
        if self.current_dialogue is None and self.dialogue_queue:
            self.current_dialogue = self.dialogue_queue.pop(0)
            self.dialogue_char_idx = 0
            self.typing_active = True
            
            action = self.current_dialogue.get("action")
            if action == "open_door0" and self.door0_state == "closed":
                self.door0_state = "opening"
                self.snd_door.play()
            elif action == "open_door1" and self.door1_state == "closed":
                self.door1_state = "opening"
                self.snd_door.play()
            elif action == "open_door2" and self.door2_state == "closed":
                self.door2_state = "opening"
                self.snd_door.play()
            
        if self.typing_active and self.current_dialogue:
            self.dialogue_timer -= 1
            if self.dialogue_timer <= 0:
                self.dialogue_char_idx += 2 # Avanza de 2 en 2 caracteres para mayor velocidad
                self.dialogue_timer = 1 # Timer súper rápido
                if self.dialogue_char_idx % 4 == 0 or self.dialogue_char_idx % 4 == 1: 
                    self.snd_type.play() 
                
                if self.dialogue_char_idx >= len(self.current_dialogue["text"]):
                    self.dialogue_char_idx = len(self.current_dialogue["text"])
                    self.typing_active = False
                    self.dialogue_timer = 150 # Tiempo de espera para leer el texto completo

        elif not self.typing_active and self.current_dialogue:
            self.dialogue_timer -= 1
            if self.dialogue_timer <= 0:
                self.current_dialogue = None

        # --- LÓGICA DE EXPLORACIÓN Y FÍSICAS ---
        if self.phase == "EXPLORE" and not self.reading_note:
            keys = pygame.key.get_pressed()
            dx, dy = 0, 0
            if not self.current_dialogue:
                if self._touch_move_dir is not None:
                    tdx, tdy = self._touch_move_dir
                    dx = tdx * self.player_speed
                    dy = tdy * self.player_speed
                else:
                    if keys[pygame.K_w] or keys[pygame.K_UP]: dy -= self.player_speed
                    if keys[pygame.K_s] or keys[pygame.K_DOWN]: dy += self.player_speed
                    if keys[pygame.K_a] or keys[pygame.K_LEFT]: dx -= self.player_speed
                    if keys[pygame.K_d] or keys[pygame.K_RIGHT]: dx += self.player_speed
            
            nx = self.player_x + dx
            ny = self.player_y + dy
            
            in_office = (self.cx - 3200 <= nx <= self.cx - 2400) and (self.cy - 250 <= ny <= self.cy + 250)
            in_stairs = (self.cx - 2400 <= nx <= self.cx - 1800) and (self.cy - 100 <= ny <= self.cy + 100)
            in_archive = (self.cx - 1800 <= nx <= self.cx - 1400) and (self.cy - 150 <= ny <= self.cy + 150)
            in_corridor = (self.cx - 1400 <= nx <= self.cx - 600) and (self.cy - 100 <= ny <= self.cy + 100)
            in_room = (self.cx - 600 <= nx <= self.cx + 600) and (self.cy - 400 <= ny <= self.cy + 400)
            colision = False

            if not (in_office or in_stairs or in_archive or in_corridor or in_room): colision = True
                
            player_rect = pygame.Rect(nx - 24, ny - 24, 48, 48)
            
            door0_rect = pygame.Rect(self.cx - 2410, self.cy - 150, 20, 300 - self.door0_y)
            door1_rect = pygame.Rect(self.cx - 1410, self.cy - 150, 20, 300 - self.door1_y)
            door2_rect = pygame.Rect(self.cx - 610, self.cy - 100, 20, 200 - self.door2_y)

            if self.door0_state != "open" and player_rect.colliderect(door0_rect): colision = True
            if self.door1_state != "open" and player_rect.colliderect(door1_rect): colision = True
            if self.door2_state != "open" and player_rect.colliderect(door2_rect): colision = True

            if player_rect.colliderect(self.bed_rect): colision = True
                
            mesas_rects = [
                pygame.Rect(self.cx - 2950, self.cy - 120, 150, 80),
                pygame.Rect(self.cx - 2600, self.cy + 120, 100, 60), 
                pygame.Rect(self.cx - 1650, self.cy - 120, 120, 80), 
                pygame.Rect(self.cx - 500, self.cy - 120, 100, 80),  
                pygame.Rect(self.cx + 400, self.cy - 120, 100, 80),
                pygame.Rect(self.cx - 60, self.cy - 350, 120, 80)
            ]
            for mr in mesas_rects:
                if player_rect.colliderect(mr):
                    colision = True
                    break
            
            if not colision:
                self.player_x = nx
                self.player_y = ny
                
            self.player_state = "walk" if dx != 0 or dy != 0 else "stand"

            self.near_interactable = None
            if self.story_step == 0:
                if math.hypot(self.player_x - self.npcs["grabadora"]["x"], self.player_y - self.npcs["grabadora"]["y"]) < 100: self.near_interactable = "grabadora"
            elif self.story_step == 1:
                if math.hypot(self.player_x - self.npcs["nota"]["x"], self.player_y - self.npcs["nota"]["y"]) < 100: self.near_interactable = "nota"
            elif self.story_step == 2:
                if math.hypot(self.player_x - self.npcs["plano"]["x"], self.player_y - self.npcs["plano"]["y"]) < 100: self.near_interactable = "plano"
            elif self.story_step == 3:
                if math.hypot(self.player_x - self.npcs["terminal"]["x"], self.player_y - self.npcs["terminal"]["y"]) < 100: self.near_interactable = "terminal"
            elif self.story_step == 4:
                if math.hypot(self.player_x - self.npcs["elena"]["x"], self.player_y - self.npcs["elena"]["y"]) < 120: self.near_interactable = "elena"
            elif self.story_step == 5:
                if math.hypot(self.player_x - self.npcs["asistente"]["x"], self.player_y - self.npcs["asistente"]["y"]) < 120: self.near_interactable = "asistente"
            elif self.story_step == 6:
                for item in self.items:
                    if not item["collected"]:
                        if math.hypot(self.player_x - item["x"], self.player_y - item["y"]) < 90:
                            self.near_interactable = item["id"]; break
            elif self.story_step == 7:
                if math.hypot(self.player_x - self.cx, self.player_y - self.cy) < 150: self.near_interactable = "bed"

        # --- LÓGICA DE DESASTRE Y TRANSICIÓN A HORROR LOADING ---
        elif self.phase == "DISASTER":
            self.phase_timer += 1
            self.camera_shake = 30
            self.glitch_intensity = 1.0
            self.blackout_alpha += 0.8 
            
            # Al terminar el apagón en la cirugía, redirigimos a la escena HorrorLoading!
            if self.blackout_alpha >= 255: 
                CURRENT_SESSION["loading_target"] = config.STATE_WARNING
                CURRENT_SESSION["after_warning"]  = config.STATE_LEVEL_1  # tras la advertencia → nivel 1
                self.audio_running = False
                self.change_scene("loading_screen") 

        # Efectos de la cámara
        if self.camera_shake > 0: self.camera_shake *= 0.8
        if self.damage_flash > 0: self.damage_flash -= 15
        
        for p in self.particles:
            p["life"] -= 0.05
            p["x"] += p["vx"]
            p["y"] += p["vy"]
        self.particles = [p for p in self.particles if p["life"] > 0]

    # --- DIBUJADO DE LA ESCENA ---
    def draw(self):
        self.screen.fill(config.BLACK)
        
        cam_x = self.player_x if self.phase == "EXPLORE" else self.cx
        cam_y = self.player_y if self.phase == "EXPLORE" else self.cy
        
        sx = config.SCREEN_WIDTH // 2 - cam_x + (random.random() - 0.5) * self.camera_shake
        sy = config.SCREEN_HEIGHT // 2 - cam_y + (random.random() - 0.5) * self.camera_shake
        
        if self.phase in ["EXPLORE", "SURGERY_START", "SURGERY_A_ANIM", "SURGERY_A_DONE", "SURGERY_C_ANIM", "INPUT_BABEL", "DISASTER"]:
            self._draw_room(sx, sy)
            self._draw_ui()
            
            if self.reading_note:
                self._draw_note_overlay()
            
            if self.phase == "INPUT_BABEL" and not self.typing_active and not self.dialogue_queue:
                self._draw_input_interface()

            if self.blackout_alpha > 0 and self.phase == "DISASTER":
                dark = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT))
                dark.fill((0, 0, 0))
                dark.set_alpha(min(255, int(self.blackout_alpha)))
                self.screen.blit(dark, (0, 0))

        self._draw_touch_controls_lz()
        self.draw_fade()

    def _draw_room(self, sx, sy):
        # 1. Oficina de Aris
        office_rect = pygame.Rect(self.cx - 3200 + sx, self.cy - 250 + sy, 800, 500)
        pygame.draw.rect(self.screen, (20, 25, 30), office_rect) 
        pygame.draw.rect(self.screen, (40, 50, 60), office_rect, 10) 
        
        pygame.draw.rect(self.screen, (80, 30, 30), (self.cx - 3000 + sx, self.cy - 100 + sy, 400, 200))
        pygame.draw.rect(self.screen, (100, 70, 50), (self.cx - 2950 + sx, self.cy - 120 + sy, 150, 80), border_radius=4)
        pygame.draw.rect(self.screen, (90, 60, 40), (self.cx - 2600 + sx, self.cy + 120 + sy, 100, 60), border_radius=4)
        
        grab_x, grab_y = self.npcs["grabadora"]["x"] + sx, self.npcs["grabadora"]["y"] + sy
        pygame.draw.rect(self.screen, (50, 50, 50), (grab_x - 10, grab_y - 5, 20, 10))
        pygame.draw.circle(self.screen, config.RED_BLOOD if (pygame.time.get_ticks() // 500) % 2 == 0 else (50,0,0), (grab_x, grab_y), 3)
        if self.near_interactable == "grabadora" and not self.current_dialogue:
            prompt = self.font_small.render("[ E ] Escuchar Grabadora", True, config.GREEN_GLOW)
            self.screen.blit(prompt, (grab_x - prompt.get_width()//2, grab_y - 30))

        nota_x, nota_y = self.npcs["nota"]["x"] + sx, self.npcs["nota"]["y"] + sy
        pygame.draw.rect(self.screen, (255, 250, 240), (nota_x - 10, nota_y - 8, 20, 16)) 
        if self.near_interactable == "nota" and not self.current_dialogue:
            prompt = self.font_small.render("[ E ] Leer Nota", True, config.GREEN_GLOW)
            self.screen.blit(prompt, (nota_x - prompt.get_width()//2, nota_y - 30))

        pygame.draw.rect(self.screen, (10, 10, 15), (self.cx - 2410 + sx, self.cy - 150 + sy, 20, 300))
        pygame.draw.rect(self.screen, (100, 110, 120), (self.cx - 2410 + sx, self.cy - 150 + sy - self.door0_y, 20, 300))

        # 2. Escaleras
        stairs_rect = pygame.Rect(self.cx - 2400 + sx, self.cy - 100 + sy, 600, 200)
        for step in range(12):
            step_x = stairs_rect.left + step * 50
            color_val = max(10, 80 - step * 5) 
            pygame.draw.rect(self.screen, (color_val, color_val, color_val + 10), (step_x, stairs_rect.top, 50, 200))
            pygame.draw.line(self.screen, (10, 10, 15), (step_x, stairs_rect.top), (step_x, stairs_rect.bottom), 2)
        pygame.draw.rect(self.screen, (30, 40, 50), stairs_rect, 10) 

        # 3. Sala de Archivos
        archive_rect = pygame.Rect(self.cx - 1800 + sx, self.cy - 150 + sy, 400, 300)
        pygame.draw.rect(self.screen, (30, 35, 40), archive_rect) 
        pygame.draw.rect(self.screen, (40, 50, 60), archive_rect, 10) 
        
        pygame.draw.rect(self.screen, (80, 80, 90), (self.cx - 1650 + sx, self.cy - 120 + sy, 120, 80), border_radius=4)
        plano_x, plano_y = self.npcs["plano"]["x"] + sx, self.npcs["plano"]["y"] + sy
        pygame.draw.rect(self.screen, (150, 200, 255), (plano_x - 15, plano_y - 10, 30, 20))
        if self.near_interactable == "plano" and not self.current_dialogue:
            prompt = self.font_small.render("[ E ] Leer Planos", True, config.GREEN_GLOW)
            self.screen.blit(prompt, (plano_x - prompt.get_width()//2, plano_y - 30))

        pygame.draw.rect(self.screen, (10, 10, 15), (self.cx - 1410 + sx, self.cy - 150 + sy, 20, 300))
        pygame.draw.rect(self.screen, (100, 110, 120), (self.cx - 1410 + sx, self.cy - 150 + sy - self.door1_y, 20, 300))

        # 4. Pasillo de Descontaminación
        corr_rect = pygame.Rect(self.cx - 1400 + sx, self.cy - 100 + sy, 800, 200)
        pygame.draw.rect(self.screen, (80, 90, 100), corr_rect) 
        pygame.draw.rect(self.screen, (30, 40, 50), corr_rect, 12) 
        for x in range(corr_rect.left, corr_rect.right, 50):
            pygame.draw.line(self.screen, (60, 70, 80), (x, corr_rect.top), (x, corr_rect.bottom), 2)

        holo_x = self.cx - 1100 + sx
        holo_y = self.cy - 95 + sy
        pygame.draw.rect(self.screen, (150, 0, 0, 100), (holo_x, holo_y, 250, 30), border_radius=4)
        self.draw_centered_text(self.font_small, "ZONA DE RIESGO OMEGA", config.WHITE, holo_x + 125, holo_y + 15, shadow=False)
            
        # Terminal de acceso dinámico
        term_x = self.npcs["terminal"]["x"] + sx
        term_y = self.npcs["terminal"]["y"] + sy
        pygame.draw.rect(self.screen, (60, 60, 70), (term_x - 15, term_y - 15, 30, 30), border_radius=4)
        pygame.draw.circle(self.screen, (0, 255, 0) if self.door2_state != "closed" else (255, 0, 0), (term_x, term_y), 5)
        if self.near_interactable == "terminal" and not self.current_dialogue:
            prompt = self.font_small.render("[ E ] Autorizar Acceso", True, config.GREEN_GLOW)
            self.screen.blit(prompt, (term_x - prompt.get_width()//2, term_y - 40))

        pygame.draw.rect(self.screen, (10, 10, 15), (self.cx - 610 + sx, self.cy - 100 + sy, 20, 200))
        pygame.draw.rect(self.screen, (150, 160, 180), (self.cx - 610 + sx, self.cy - 100 + sy - self.door2_y, 20, 200))

        # 5. Quirófano Realista
        floor_rect = pygame.Rect(self.cx - 600 + sx, self.cy - 400 + sy, 1200, 800)
        pygame.draw.rect(self.screen, (240, 245, 250), floor_rect) 
        pygame.draw.rect(self.screen, (40, 50, 60), floor_rect, 12) 
        
        for x in range(floor_rect.left, floor_rect.right, 60):
            pygame.draw.line(self.screen, (220, 225, 230), (x, floor_rect.top), (x, floor_rect.bottom), 2)
        for y in range(floor_rect.top, floor_rect.bottom, 60):
            pygame.draw.line(self.screen, (220, 225, 230), (floor_rect.left, y), (floor_rect.right, y), 2)
            
        pygame.draw.rect(self.screen, (100, 105, 110), (self.cx - 200 + sx, self.cy - 200 + sy, 80, 80), border_radius=5)
        pygame.draw.rect(self.screen, (100, 105, 110), (self.cx + 120 + sx, self.cy + 150 + sy, 80, 80), border_radius=5)

        time_pulse = math.sin(pygame.time.get_ticks() * 0.003) * 5
        pygame.draw.circle(self.screen, (0, 200, 255, 50), (self.cx + sx, self.cy + sy), 180 + time_pulse)
        for r in [90, 140, 180]:
            pygame.draw.circle(self.screen, (0, 150, 255), (self.cx + sx, self.cy + sy), r, 2)

        tables = [
            (self.cx - 500, self.cy - 120, 100, 80), 
            (self.cx + 400, self.cy - 120, 100, 80), 
            (self.cx - 60, self.cy - 350, 120, 80)   
        ]
        for t in tables:
            pygame.draw.rect(self.screen, (200, 205, 210), (t[0]+sx-5, t[1]+sy+5, t[2], t[3]), border_radius=5)
            pygame.draw.rect(self.screen, (180, 190, 200), (t[0]+sx, t[1]+sy, t[2], t[3]), border_radius=5)
            pygame.draw.rect(self.screen, (150, 160, 170), (t[0]+sx, t[1]+sy, t[2], t[3]), 3, border_radius=5)

        pygame.draw.rect(self.screen, (20, 20, 20), (self.cx - 30 + sx, self.cy - 340 + sy, 60, 40))
        sine_y = math.sin(pygame.time.get_ticks() * 0.01) * 10
        pygame.draw.line(self.screen, (0, 255, 0), (self.cx - 30 + sx, self.cy - 320 + sy), (self.cx + 30 + sx, self.cy - 320 + sy + sine_y), 2)

        pygame.draw.rect(self.screen, (200, 210, 220), (self.bed_rect.x+sx, self.bed_rect.y+sy, self.bed_rect.width, self.bed_rect.height), border_radius=10)
        pygame.draw.rect(self.screen, (160, 170, 180), (self.bed_rect.x+sx+10, self.bed_rect.y+sy+10, self.bed_rect.width-20, self.bed_rect.height-20)) 

        if self.player_blood:
            pygame.draw.circle(self.screen, (140, 0, 0), (self.cx + sx, self.cy - 10 + sy), 30)
        if self.player_blind:
            pygame.draw.circle(self.screen, (100, 0, 0), (self.cx - 15 + sx, self.cy - 30 + sy), 20)
            pygame.draw.circle(self.screen, (100, 0, 0), (self.cx + 15 + sx, self.cy - 30 + sy), 20)

        for key, npc in self.npcs.items():
            if key in ["terminal", "grabadora", "plano", "nota"]: continue 
            
            anim_x = npc.get("anim_x", 0)
            anim_y = npc.get("anim_y", 0)
            
            nx, ny = npc["x"] + sx + anim_x, npc["y"] + sy + anim_y
            pygame.draw.ellipse(self.screen, (200, 205, 210), (nx - 18, ny + 10, 36, 12))
            
            pygame.draw.circle(self.screen, npc["color"], (nx, ny), 16) 
            pygame.draw.circle(self.screen, (240, 210, 190), (nx, ny - 5), 10) 
            pygame.draw.rect(self.screen, config.WHITE, (nx - 8, ny - 10, 16, 6)) 
            
            if key == "asistente" and self.assistant_item:
                spr = self.sprites.get(self.assistant_item)
                if spr: self.screen.blit(spr, (nx - 25, ny - 15))
            
            if self.near_interactable == key and not self.current_dialogue:
                prompt = self.font_small.render(f"[ E ] Hablar con {npc['name']}", True, config.GREEN_GLOW)
                self.screen.blit(prompt, (nx - prompt.get_width()//2, ny - 45))

        for item in self.items:
            if not item["collected"]:
                ix, iy = item["x"] + sx, item["y"] + sy
                pygame.draw.ellipse(self.screen, (150, 160, 170), (ix - 15, iy + 10, 30, 10))
                sprite = self.sprites.get(item["id"])
                if sprite: self.screen.blit(sprite, (ix - sprite.get_width()//2, iy - sprite.get_height()//2))
                
                if self.near_interactable == item["id"] and not self.current_dialogue:
                    prompt = self.font_small.render("[ E ] Recoger " + item["name"], True, config.GREEN_GLOW)
                    self.screen.blit(prompt, (ix - prompt.get_width()//2, iy - 40))

        px, py = self.player_x + sx, self.player_y + sy
        if self.player_state in ["stand", "walk"]:
            pygame.draw.ellipse(self.screen, (180, 185, 190), (px - 20, py + 12, 40, 14))
            anim = math.sin(pygame.time.get_ticks() * 0.015) * 4 if self.player_state == "walk" else 0
            pygame.draw.circle(self.screen, config.WHITE, (px, py), 18) 
            pygame.draw.circle(self.screen, (240, 210, 190), (px, py - 5 + anim), 12) 
            pygame.draw.circle(self.screen, (60, 40, 20), (px, py - 8 + anim), 10) 
            
        elif self.player_state == "bed":
            pygame.draw.rect(self.screen, config.WHITE, (px - 18, py - 30, 36, 70), border_radius=8)
            pygame.draw.circle(self.screen, (60, 40, 20), (px, py - 35), 18)
            pygame.draw.circle(self.screen, (240, 210, 190), (px, py - 35), 14)
            pygame.draw.circle(self.screen, (60, 40, 20), (px, py - 44), 12) 
            
            if self.player_blood:
                pygame.draw.rect(self.screen, (120, 0, 0), (px - 6, py - 20, 12, 6)) 
                pygame.draw.circle(self.screen, config.GLITCH_COLOR, (px, py - 17), 2)
            if self.player_blind:
                pygame.draw.rect(self.screen, (20, 20, 20), (px - 12, py - 40, 24, 8)) 

        if self.near_interactable == "bed" and not self.current_dialogue:
            prompt = self.font_small.render("[ E ] Acostarse en Camilla", True, config.YELLOW_ICON)
            self.screen.blit(prompt, (self.bed_rect.centerx + sx - prompt.get_width()//2, self.bed_rect.top + sy - 30))

        for p in self.particles:
            pygame.draw.circle(self.screen, p["color"], (int(p["x"]+sx), int(p["y"]+sy)), int(4 * p["life"]))

        if self.surgery_darkness > 0:
            dark_surf = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT))
            dark_surf.fill((0, 0, 0))
            dark_surf.set_alpha(self.surgery_darkness)
            self.screen.blit(dark_surf, (0, 0))

        if self.damage_flash > 0:
            flash_surf = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT))
            flash_surf.fill((200, 0, 0))
            flash_surf.set_alpha(self.damage_flash)
            self.screen.blit(flash_surf, (0, 0))

        if self.glitch_intensity > 0:
            for _ in range(20):
                gx, gy = random.randint(0, config.SCREEN_WIDTH), random.randint(0, config.SCREEN_HEIGHT)
                gw, gh = random.randint(50, 300), random.randint(10, 30)
                color = random.choice([config.RED_BLOOD, config.GLITCH_COLOR, config.WHITE])
                s = pygame.Surface((gw, gh))
                s.fill(color)
                s.set_alpha(100)
                self.screen.blit(s, (gx, gy))

    def _draw_note_overlay(self):
        overlay = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))
        
        cx, cy = config.SCREEN_WIDTH // 2, config.SCREEN_HEIGHT // 2
        paper_w, paper_h = 640, 480
        paper_rect = pygame.Rect(cx - paper_w//2, cy - paper_h//2, paper_w, paper_h)
        
        shadow_rect = paper_rect.copy()
        shadow_rect.x += 15
        shadow_rect.y += 15
        pygame.draw.rect(self.screen, (10, 10, 10, 120), shadow_rect, border_radius=8)
        
        note_type = self.reading_note.get("type", "handwritten")
        
        if note_type == "handwritten":
            pygame.draw.rect(self.screen, (245, 240, 230), paper_rect, border_radius=8)
            pygame.draw.rect(self.screen, (200, 190, 170), paper_rect, 2, border_radius=8)
            for y in range(paper_rect.top + 80, paper_rect.bottom - 40, 30):
                pygame.draw.line(self.screen, (220, 230, 240), (paper_rect.left + 20, y), (paper_rect.right - 20, y), 1)
            pygame.draw.line(self.screen, (230, 150, 150), (paper_rect.left + 60, paper_rect.top), (paper_rect.left + 60, paper_rect.bottom), 2)
            
            ink_color = (20, 30, 80)
            title_color = (150, 30, 30)
            text_x_offset = 80
            max_text_w = paper_w - 100
        else:
            pygame.draw.rect(self.screen, (20, 40, 80), paper_rect, border_radius=8)
            pygame.draw.rect(self.screen, (100, 150, 255), paper_rect, 4, border_radius=8)
            for x in range(paper_rect.left, paper_rect.right, 30):
                pygame.draw.line(self.screen, (40, 70, 120), (x, paper_rect.top), (x, paper_rect.bottom), 1)
            for y in range(paper_rect.top, paper_rect.bottom, 30):
                pygame.draw.line(self.screen, (40, 70, 120), (paper_rect.left, y), (paper_rect.right, y), 1)
            
            ink_color = (220, 240, 255)
            title_color = (255, 255, 255)
            text_x_offset = 40
            max_text_w = paper_w - 80
            pygame.draw.line(self.screen, (100, 150, 255), (paper_rect.left + 30, paper_rect.top + 70), (paper_rect.right - 30, paper_rect.top + 70), 2)

        title_surf = self.font_medium.render(self.reading_note["title"], True, title_color)
        self.screen.blit(title_surf, (cx - title_surf.get_width()//2, paper_rect.top + 30))
        
        paragraphs = self.reading_note["body"].split('\n')
        lines = []
        for p in paragraphs:
            if p == "":
                lines.append("")
                continue
            words = p.split(' ')
            current_line = ""
            for word in words:
                test_line = current_line + word + " "
                if self.font_small.size(test_line)[0] < max_text_w:
                    current_line = test_line
                else:
                    lines.append(current_line)
                    current_line = word + " "
            lines.append(current_line)

        y_offset = paper_rect.top + 90
        for line in lines:
            txt_surf = self.font_small.render(line, True, ink_color)
            self.screen.blit(txt_surf, (paper_rect.left + text_x_offset, y_offset))
            y_offset += 28 
            
        footer_color = (150, 150, 150) if note_type == "handwritten" else (120, 150, 200)
        footer_surf = self.font_small.render("[ ESC ] para cerrar", True, footer_color)
        self.screen.blit(footer_surf, (cx - footer_surf.get_width()//2, paper_rect.bottom - 35))

    def _draw_input_interface(self):
        cx, cy = config.SCREEN_WIDTH // 2, config.SCREEN_HEIGHT // 2 - 50
        box_w, box_h = 550, 150
        box_x = cx - box_w // 2
        box_y = cy - box_h // 2
        
        bg_input = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
        bg_input.fill((10, 10, 15, 230))
        self.screen.blit(bg_input, (box_x, box_y))
        pygame.draw.rect(self.screen, config.RED_BLOOD, (box_x, box_y, box_w, box_h), 2, border_radius=5)
        
        inst_surf = self.font_small.render("DELETREA LA SÍLABA MAESTRA:", True, config.RED_BLOOD)
        self.screen.blit(inst_surf, (cx - inst_surf.get_width()//2, box_y + 30))
        
        display_input = " ".join(self.user_input)
        input_shadow = self.font_large.render(display_input + " _", True, (0, 0, 0))
        input_surf = self.font_large.render(display_input + " _", True, config.WHITE)
        self.screen.blit(input_shadow, (cx - input_surf.get_width()//2 + 3, box_y + 80 + 3))
        self.screen.blit(input_surf, (cx - input_surf.get_width()//2, box_y + 80))

    def _draw_ui(self):
        if self.phase == "EXPLORE" and not self.reading_note:
            # UI Objetivo: Ajuste responsivo de ancho y colores oscuros
            obj_w, obj_h = 450, 90 
            obj_x, obj_y = config.SCREEN_WIDTH - obj_w - 30, 30
            
            # Fondo translúcido oscuro
            bg_obj = pygame.Surface((obj_w, obj_h), pygame.SRCALPHA)
            bg_obj.fill((10, 15, 20, 220))
            self.screen.blit(bg_obj, (obj_x, obj_y))
            pygame.draw.rect(self.screen, config.LIGHT_BLUE, (obj_x, obj_y, obj_w, obj_h), 2, border_radius=5)
            
            title = self.font_small.render("OBJETIVO ACTUAL:", True, config.LIGHT_BLUE)
            self.screen.blit(title, (obj_x + 15, obj_y + 15))
            
            tasks = [
                "Escuchar Grabadora (Oficina)",
                "Leer Nota (Oficina)",
                "Leer Planos (Archivos)",
                "Autorizar Terminal (Pasillo)",
                "Hablar con Dra. Elena",
                "Hablar con Asistente",
                f"Reunir Equipo ({self.items_collected}/3)",
                "Ir a la Camilla Central",
                "Completado" 
            ]
            
            current_idx = min(self.story_step, len(tasks) - 1)
            task_text = tasks[current_idx]
            
            surf = self.font_small.render("> " + task_text, True, config.TERMINAL_GREEN)
            self.screen.blit(surf, (obj_x + 20, obj_y + 50))

        if self.current_dialogue:
            # UI Diálogos: Diseño de novela visual responsivo (ancho dinámico) y oscuro
            box_w = int(config.SCREEN_WIDTH * 0.85) 
            box_h = 160
            box_x = (config.SCREEN_WIDTH - box_w) // 2
            box_y = config.SCREEN_HEIGHT - box_h - 40
            
            main_rect = pygame.Rect(box_x, box_y, box_w, box_h)
            
            # Fondo de caja principal
            bg_dial = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            bg_dial.fill((10, 10, 15, 240))
            self.screen.blit(bg_dial, (box_x, box_y))
            pygame.draw.rect(self.screen, (100, 150, 200), main_rect, 2, border_radius=5)
            
            # Caja de Nombre
            name_color = self.current_dialogue["color"]
            name_txt = self.font_medium.render(self.current_dialogue["speaker"], True, name_color)
            name_bg = pygame.Rect(box_x + 20, box_y - 40, name_txt.get_width() + 40, 45)
            
            bg_name = pygame.Surface((name_bg.width, name_bg.height), pygame.SRCALPHA)
            bg_name.fill((10, 10, 15, 255))
            self.screen.blit(bg_name, (name_bg.x, name_bg.y))
            pygame.draw.rect(self.screen, name_color, name_bg, 2, border_radius=5)
            
            self.screen.blit(name_txt, (box_x + 40, box_y - 35))
            
            display_text = self.current_dialogue["text"][:self.dialogue_char_idx]
            words = display_text.split(' ')
            lines, current_line = [], ""
            for word in words:
                test_line = current_line + word + " "
                if self.font_medium.size(test_line)[0] < box_w - 60:
                    current_line = test_line
                else:
                    lines.append(current_line)
                    current_line = word + " "
            lines.append(current_line)

            for idx, line in enumerate(lines):
                # Texto en blanco/gris claro
                txt_surf = self.font_medium.render(line, True, (240, 240, 240)) 
                self.screen.blit(txt_surf, (box_x + 30, box_y + 30 + (idx * 35)))