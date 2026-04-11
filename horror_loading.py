# horror_loading.py
# Secuencia de carga perturbadora (Analog Horror) con Jumpscare.
# Sustituye a las barras de carga anteriores.

import pygame
import random
import math
import array
import config
from scenes import Scene

class HorrorLoadingScene(Scene):
    def __init__(self, screen, target_state, show_jumpscare=True):
        super().__init__(screen)
        self.target_state = target_state
        self.show_jumpscare = show_jumpscare
        
        # Fases: BOOT -> LOADING -> BLACKOUT -> JUMPSCARE -> DONE
        self.phase = "BOOT"
        self.timer = 0
        
        # Variables de BOOT
        self.boot_step = 0
        self.boot_text = ""
        self.boot_color = config.LIGHT_BLUE
        self.boot_glitch = False

        # Variables de LOADING
        self.progress = 0.0
        self.fail_point = random.randint(85, 95)
        self.logs = []
        self.log_pool = [
            "Bypass security protocol: OK", "Mounting neural paths...", "Decrypting cortex data...", 
            "WARNING: Vox Dei high resonance.", "Accessing visual nodes: DENIED", 
            "Rerouting audio feedback...", "Entity 'Sombra' isolated.", "Compiling vocabulary...",
            "Overriding pre-frontal cortex...", "Translating primordial frequency..."
        ]
        
        # Efectos visuales persistentes
        self.scanlines = self._generate_scanlines()
        
        # Pre-generar audios sintetizados
        self.snd_click = self._gen_click()
        self.snd_error = self._gen_horror_error()
        self.snd_powerdown = self._gen_powerdown()
        self.snd_scream = self._gen_nightmare_scream()

    # --- SINTETIZADORES DE AUDIO (Traducción de Web Audio API a Pygame) ---
    def _gen_click(self):
        sr = 44100; duration = 0.05; n_samples = int(sr * duration)
        buf = array.array('h', [0] * n_samples)
        for i in range(n_samples):
            # Ruido filtrado con decaimiento rápido
            env = math.exp(-i / (sr * 0.01))
            buf[i] = int(random.uniform(-1, 1) * 32767 * 0.3 * env)
        return pygame.mixer.Sound(buffer=buf)

    def _gen_horror_error(self):
        sr = 44100; duration = 2.0; n_samples = int(sr * duration)
        buf = array.array('h', [0] * n_samples)
        freqs = [55, 58, 164.81, 233.08] # Acorde disonante
        for i in range(n_samples):
            t = i / sr
            env = math.exp(-t * 2) # Decaimiento exponencial
            val = 0
            for f in freqs:
                val += ((i % int(sr/f)) / (sr/f) * 2 - 1) # Ondas sierra
            buf[i] = max(-32767, min(32767, int((val / len(freqs)) * 32767 * 0.8 * env)))
        return pygame.mixer.Sound(buffer=buf)

    def _gen_powerdown(self):
        sr = 44100; duration = 1.2; n_samples = int(sr * duration)
        buf = array.array('h', [0] * n_samples)
        for i in range(n_samples):
            t = i / sr
            # Frecuencia descendente
            freq = 100 * math.exp(-t * 2.3)
            if freq > 0:
                val = ((i % int(sr/freq)) / (sr/freq) * 2 - 1)
            else:
                val = 0
            env = math.exp(-t * 5)
            buf[i] = max(-32767, min(32767, int(val * 32767 * env)))
        return pygame.mixer.Sound(buffer=buf)

    def _gen_nightmare_scream(self):
        sr = 44100; duration = 1.8; n_samples = int(sr * duration)
        buf = array.array('h', [0] * n_samples)
        for i in range(n_samples):
            t = i / sr
            env = math.exp(-t * 2.5)
            
            # Bajo retumbante descendente
            sub_freq = 150 * math.exp(-t * 2)
            sub = ((i % int(sr/sub_freq)) / (sr/sub_freq) * 2 - 1) if sub_freq > 0 else 0
            
            # Gritos agudos chillones
            high_freq1 = 2500 * math.exp(-t * 2.6)
            high1 = 1 if (i % int(sr/max(1, high_freq1))) > (sr/max(1, high_freq1))/2 else -1
            
            # Ruido blanco modulado (Tremolo)
            tremolo = (math.sin(2 * math.pi * 30 * t) + 1) * 0.5
            noise = random.uniform(-1, 1) * tremolo
            
            mixed = (sub * 0.4) + (high1 * 0.3) + (noise * 0.3)
            buf[i] = max(-32767, min(32767, int(mixed * 32767 * 1.5 * env)))
        return pygame.mixer.Sound(buffer=buf)

    def _generate_scanlines(self):
        surf = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
        for y in range(0, config.SCREEN_HEIGHT, 4):
            pygame.draw.line(surf, (0, 0, 0, 80), (0, y), (config.SCREEN_WIDTH, y), 2)
        return surf

    # --- LÓGICA DE ACTUALIZACIÓN ---
    def update(self):
        self.update_fade()
        self.timer += 1
        
        if self.phase == "BOOT":
            # Secuencia temporizada de la BIOS
            if self.timer == 30:
                self.boot_text = "[ ACTIVANDO ENLACE DE VOZ... ]"
                self.snd_click.play()
            elif self.timer == 120:
                self.boot_text = "[ ANALIZANDO PATRÓN VOCAL... ]"
                self.snd_click.play()
            elif self.timer == 210:
                self.boot_text = "[ ERROR: SINTAXIS ROTA ]"
                self.boot_color = config.RED_BLOOD
                self.boot_glitch = True
                self.snd_error.play()
            elif self.timer == 300:
                self.boot_text = "[ REINICIANDO SISTEMA NEURAL... ]"
                self.boot_color = config.TERMINAL_AMBER
                self.boot_glitch = False
                self.snd_click.play()
            elif self.timer == 400:
                self.phase = "LOADING"
                self.timer = 0
                
        elif self.phase == "LOADING":
            # Avance errático de la barra de carga
            if random.random() < 0.20:
                pass # Congelado
            elif random.random() > 0.95:
                self.progress += random.uniform(2, 5)
                self.snd_click.play()
            else:
                self.progress += random.uniform(0.1, 1.5)
                
            # Añadir logs aleatorios
            if random.random() < 0.15 and self.timer % 5 == 0:
                self.logs.append("> " + random.choice(self.log_pool))
                if len(self.logs) > 6:
                    self.logs.pop(0)
                self.snd_click.play()
                
            # Verificación de fallo
            if self.progress >= self.fail_point:
                self.progress = self.fail_point
                self.phase = "BLACKOUT"
                self.timer = 0
                self.logs.append("> ERROR: LA ENTIDAD HA ESCAPADO.")
                self.snd_powerdown.play()
                
        elif self.phase == "BLACKOUT":
            # Oscuridad total para crear tensión
            if self.timer > 150: # ~2.5 segundos de tensión
                if self.show_jumpscare:
                    self.phase = "JUMPSCARE"
                    self.timer = 0
                    self.snd_scream.play()
                else:
                    self.change_scene(self.target_state)
                    
        elif self.phase == "JUMPSCARE":
            if self.timer > 60: # 1 segundo de jumpscare a 60fps
                self.change_scene(self.target_state)

    # --- DIBUJADO DE ESCENAS ---
    def _draw_jumpscare(self):
        cx = config.SCREEN_WIDTH // 2
        cy = config.SCREEN_HEIGHT // 2
        t = pygame.time.get_ticks()

        # Fondo Estroboscópico (Strobe)
        frame_mod = self.timer % 4
        if frame_mod == 0: self.screen.fill(config.BLACK)
        elif frame_mod == 1: self.screen.fill((26, 0, 0))
        elif frame_mod == 2: self.screen.fill(config.WHITE) # Invertido rápido
        else: self.screen.fill((51, 0, 0))
        
        twitch = random.randint(-20, 20)
        
        # --- Entidad La Sombra (Organic Writhe) ---
        s = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
        
        # Cuerpo deforme
        pygame.draw.ellipse(s, (0, 0, 0), (cx - 400 + twitch, cy - 500 + twitch, 800, 1000))
        pygame.draw.ellipse(s, (0, 0, 0), (cx - 500 - twitch, cy - 300, 1000, 800))
        
        # Ojo Izquierdo (Gigante y dilatado)
        eye1_x = cx - 150 + twitch
        eye1_y = cy - 150 + twitch
        pygame.draw.circle(s, (255, 255, 255), (eye1_x, eye1_y), 80)
        pygame.draw.circle(s, (200, 0, 0, 100), (eye1_x, eye1_y), 120, 20) # Glow rojo
        pygame.draw.circle(s, (0, 0, 0), (eye1_x + random.randint(-5,5), eye1_y), 20) # Pupila
        
        # Lágrima negra izquierda
        pygame.draw.ellipse(s, (0, 0, 0), (eye1_x - 20, eye1_y + 40, 40, 300))

        # Ojo Derecho (Pequeño y nervioso)
        eye2_x = cx + 180 - twitch
        eye2_y = cy - 50 - twitch
        pygame.draw.ellipse(s, (255, 255, 255), (eye2_x - 30, eye2_y - 20, 60, 40))
        pygame.draw.circle(s, (255, 0, 0), (eye2_x, eye2_y), 10)
        
        # Fauces rasgadas
        jaw_h = 150 if self.timer % 2 == 0 else 250
        pygame.draw.arc(s, (255, 255, 255), (cx - 300, cy + 50, 600, jaw_h), math.pi, 0, 30)
        
        # Dientes espeluznantes
        for dx in range(cx - 250, cx + 250, 40):
            pygame.draw.polygon(s, (0, 0, 0), [(dx, cy + 50 + jaw_h//2), (dx+10, cy + 20 + jaw_h//2), (dx+20, cy + 50 + jaw_h//2)])

        if frame_mod == 2: # Invertir colores en el frame blanco
            s.fill((255, 255, 255, 255), special_flags=pygame.BLEND_RGBA_SUB)

        self.screen.blit(s, (0, 0))

        # Textos Subliminales
        self.draw_centered_text(self.font_large, "C U L P A", (255, 0, 0), cx + twitch, cy - 300, glitch=True)
        txt_te_veo = self.font_large.render("T E  V E O", True, config.WHITE)
        txt_te_veo = pygame.transform.flip(txt_te_veo, False, True) # Volteado al revés
        self.screen.blit(txt_te_veo, (cx - txt_te_veo.get_width()//2 - twitch, cy + 300))

    def draw(self):
        self.screen.fill(config.BLACK)
        cx = config.SCREEN_WIDTH // 2
        cy = config.SCREEN_HEIGHT // 2

        if self.phase == "BOOT":
            if self.boot_text:
                self.draw_centered_text(self.font_medium, self.boot_text, self.boot_color, cx, cy, glitch=self.boot_glitch)
                
        elif self.phase == "LOADING":
            # Título
            dots = "." * ((self.timer // 15) % 4)
            self.draw_centered_text(self.font_medium, f"INICIANDO ENLACE NEURAL{dots}", config.TERMINAL_GREEN, cx, cy - 80)
            
            # Contenedor de la barra
            bar_w = 600
            bar_h = 30
            bar_x = cx - bar_w // 2
            bar_y = cy - 15
            pygame.draw.rect(self.screen, (20, 50, 20), (bar_x, bar_y, bar_w, bar_h))
            
            # Relleno de la barra (con rayas diagonales animadas)
            fill_w = int(bar_w * (self.progress / 100.0))
            fill_rect = pygame.Rect(bar_x, bar_y, fill_w, bar_h)
            pygame.draw.rect(self.screen, config.TERMINAL_GREEN, fill_rect)
            
            # Animación de franjas
            offset = (pygame.time.get_ticks() // 20) % 20
            for x in range(bar_x - 20, bar_x + fill_w, 20):
                pygame.draw.line(self.screen, (0, 150, 50), (x + offset, bar_y + bar_h), (x + 20 + offset, bar_y), 5)
                
            pygame.draw.rect(self.screen, config.TERMINAL_GREEN, (bar_x, bar_y, bar_w, bar_h), 2)
            
            # Porcentaje
            self.draw_centered_text(self.font_medium, f"{int(self.progress)}%", config.WHITE, cx, cy + 40)
            
            # Logs de consola
            for i, log in enumerate(self.logs):
                col = config.RED_BLOOD if "ERROR" in log else config.TERMINAL_GREEN
                log_txt = self.font_small.render(log, True, col)
                self.screen.blit(log_txt, (bar_x, cy + 80 + i * 20))
                
        elif self.phase == "BLACKOUT":
            self.screen.fill(config.BLACK) # Oscuridad absoluta
            
        elif self.phase == "JUMPSCARE":
            self._draw_jumpscare()

        # Aplicar Scanlines CRT globales
        if self.phase != "BLACKOUT" and self.phase != "JUMPSCARE":
            self.screen.blit(self.scanlines, (0, 0))

        self.draw_fade()