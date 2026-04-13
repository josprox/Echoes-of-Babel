@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  Echoes of Babel — compilación web (pygbag)
echo ============================================
echo.
echo Requisitos: Python 3.10+ con pip. La primera ejecución descarga el runtime WASM (varios minutos).
echo.
echo Instalando pygbag si hace falta...
python -m pip install --upgrade "pygbag>=0.9"

echo.
echo Compilando desde esta carpeta (debe existir main.py aquí)...
echo Opciones: ignora web/ vía pygbag.ini ^| MP3 sin pareja OGG usa --disable-sound-format-error
python -m pygbag --disable-sound-format-error .

echo.
echo Cuando termine, abre en el navegador la URL que indique pygbag (suele ser http://localhost:8000).
echo Carpeta de salida típica: build\web-* 
echo.
pause
