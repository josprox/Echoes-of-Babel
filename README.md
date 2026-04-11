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
