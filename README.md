# Echoes of Babel: La Sintaxis de Dios

![Echoes of Babel](https://img.shields.io/badge/Status-Development-orange)
![Python](https://img.shields.io/badge/Python-3.9+-blue)
![Pygame](https://img.shields.io/badge/Engine-Pygame-green)
![Vosk](https://img.shields.io/badge/AI-Vosk_Speech_Recognition-red)

**Echoes of Babel** es una experiencia de horror psicológico y supervivencia narrativa que explora los límites del lenguaje, la percepción y la cordura. A través de una atmósfera opresiva y mecánicas innovadoras, el jugador debe navegar por un complejo de investigación donde el sonido es tanto su mayor herramienta como su mayor peligro.

## 👁️ Sinopsis

En las profundidades del Proyecto Babel, el Dr. Aris Thorne ha descubierto una frecuencia lingüística capaz de alterar la realidad. Sin embargo, algo ha despertado en el silencio. Como el "Sujeto Cero", deberás usar tu voz para interactuar con el entorno, resolver acertijos de sintaxis divina y escapar de **La Sombra**, una entidad que se alimenta del ruido y del miedo.

## 🛠️ Tecnologías Utilizadas

- **Núcleo:** Python + Pygame.
- **IA de Voz:** Vosk (Speech-to-Text Offline).
- **Audio:** PyAudio para el procesamiento de ondas en tiempo real.
- **Base de Datos:** SQLite para el sistema de guardado y persistencia de sesiones.
- **Despliegue:** Dockerizado para entornos virtuales con soporte Xvfb.

## 🚀 Instalación y Uso

### Prerrequisitos
- Python 3.9 o superior.
- Micrófono funcional (obligatorio para mecánicas de juego).
- Dependencias de sistema (para PyAudio):
  - **Windows:** Instalación de cabeceras de PortAudio.
  - **Linux:** `sudo apt-get install libasound2-dev portaudio19-dev`.

### Configuración
1. Clona el repositorio.
2. Instala las dependencias de Python:
   ```bash
   pip install -r requirements.txt
   ```
3. Ejecuta el juego:
   ```bash
   python main.py
   ```

### Navegador (mismo juego con pygbag)

El código está adaptado para **WebAssembly** ([pygbag](https://pygame-web.github.io/wiki/pygbag/)): mismo `main.py` y escenas, bucle `asyncio` y detección `platform_compat` (sin Vosk/PyAudio en el navegador; teclado y atajos del menú siguen funcionando).

1. Instala el empaquetador: `pip install -r requirements-web.txt`
2. Desde la raíz del proyecto: ejecuta `build_web.bat` o `python -m pygbag .`
3. Abre la URL que muestre la consola (habitualmente `http://localhost:8000`).

La carpeta `web/` es la **aplicación web** del proyecto (Express + front estático, instalable como PWA): voz en navegador o Google Cloud STT. Es independiente del build pygbag del juego completo en `build/web`.

**HTTPS / GitHub Pages:** el front estático puede publicarse en Pages; el API Node va aparte. Instrucciones en `web/DEPLOY.md` y workflow `.github/workflows/deploy-github-pages.yml`.

**Si pygbag falla con `menu_theme.mp3`:** el empaquetador prefiere **OGG**; añade `menu_theme.ogg` junto al MP3 o usa `build_web.bat` (incluye `--disable-sound-format-error`). El archivo `pygbag.ini` evita copiar la carpeta `web/` (Node) dentro del `.apk` del juego.

**Voz en el navegador:** por defecto Chrome/Edge usan la Web Speech API (`web_speech.py`). Si quieres **Google Cloud Speech-to-Text** (mejor calidad), arranca el servidor Node en `web/` (`npm install`, copia `web/.env.example` a `.env` y pon `GOOGLE_APPLICATION_CREDENTIALS` al JSON de la cuenta de servicio), ejecuta `npm start` (puerto 3000) y en `config.py` define `WEB_SPEECH_TO_TEXT_URL` (o `_WEB_STT_MANUAL`) apuntando a `http://127.0.0.1:3000/api/transcribe`; vuelve a generar el build pygbag. El juego envía trozos de audio al servidor; **las credenciales no van al cliente**.

**Voz (Web Speech):** el navegador **bloquea audio y micrófono** hasta que el jugador **pulsa una tecla o el lienzo**; después puede pedir permiso de micrófono. **Música:** conviene `menu_theme.ogg` (el MP3 a veces falla en WASM).

**Subir a internet:** el build estático en `build/web` puede publicarse (GitHub Pages, itch.io, etc.); hace falta **HTTPS** para el micrófono fuera de `localhost`. Comprueba el juego en build local antes de subir.

## 🎮 Mecánicas Únicas

- **Vox Dei:** Utiliza comandos de voz reales para interactuar con la terminal de "Dios" y alterar el mapa.
- **Gestión del Ruido:** Tu micrófono está siempre activo. Hablar demasiado fuerte o en el momento equivocado atraerá a las entidades.
- **Resolución de Puzzle Dinámica:** La narrativa cambia según cómo logres descifrar los ecos del pasado.

---

## 🏗️ Estructura del Proyecto

- `main.py`: Punto de entrada y gestión del bucle principal.
- `scenes.py`: Lógica de transiciones y estados globales.
- `model/`: Contiene el modelo de lenguaje español ligero para el reconocimiento offline.
- `config.py`: Parámetros globales de resolución, colores y constantes de juego.
- `level_*.py`: Definiciones específicas de niveles y scripts narrativos.

---
© 2026 JOSPROX MX / Echoes of Babel Team.
