# Dockerfile para Dokploy
# NOTA: Este proyecto es principalmente una aplicación de escritorio (Pygame).
# Ejecutar una aplicación gráfica en Docker requiere un servidor X virtual.
# Este Dockerfile establece un entorno funcional para Python y Pygame usando Xvfb.

FROM python:3.9-slim

# Evitar prompts interactivos
ENV DEBIAN_FRONTEND=noninteractive

# Instalar dependencias del sistema necesarias para Pygame, PyAudio (Vosk) y X11 virtual
RUN apt-get update && apt-get install -y \
    gcc python3-dev libasound2-dev portaudio19-dev libportaudio2 libportaudiocpp0 libsndfile1 \
    xvfb x11-utils alsa-utils libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copiar el archivo de requerimientos e instalar dependencias de Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el resto del ecosistema del proyecto
COPY . .

# El comando por defecto inicia Xvfb (Virtual Framebuffer) para que Pygame no falle por "no video device"
CMD ["sh", "-c", "Xvfb :99 -screen 0 1920x1080x24 & export DISPLAY=:99 && python main.py"]
