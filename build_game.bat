@echo off
setlocal
echo ============================================================
echo      CONSTRUCTOR DE BINARIOS: Echoes of Babel v1.1
echo      MODO: Python Sistema 3.12
echo ============================================================

:: 1. Verificar Python 3.12
echo [INFO] Verificando instalacion de Python 3.12 en el sistema...
py -3.12 --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [!] ERROR: No se encontro Python 3.12 en tu sistema.
    echo Asegurate de tenerlo instalado y que el comando "py" funcione.
    pause
    exit /b
)

:: 2. Asegurar dependencias en el sistema (necesario para compilar)
echo [INFO] Asegurando que las librerias esten instaladas en el sistema...
py -3.12 -m pip install pygame-ce pyaudio vosk pyinstaller --quiet

:: 3. Obtener ruta de las DLLs de Vosk
echo [INFO] Localizando DLLs de Vosk...
for /f "delims=" %%i in ('py -3.12 -c "import vosk, os; print(os.path.dirname(vosk.__file__))"') do set VOSK_DIR=%%i
echo [INFO] Vosk encontrado en: %VOSK_DIR%

:: 4. Ejecutar Compilacion
echo [INFO] Iniciando PyInstaller desde Python 3.12...
echo [INFO] Esto puede tomar de 2 a 5 minutos...

py -3.12 -m PyInstaller --noconsole --onedir ^
    --name "EchoesOfBabel" ^
    --icon "img/echoes-of-babel.ico" ^
    --add-data "img;img" ^
    --add-data "model;model" ^
    --add-data "menu_theme.mp3;." ^
    --add-data "echoes_save.db;." ^
    --add-binary "%VOSK_DIR%\libvosk.dll;vosk" ^
    --add-binary "%VOSK_DIR%\libgcc_s_seh-1.dll;vosk" ^
    --add-binary "%VOSK_DIR%\libstdc++-6.dll;vosk" ^
    --add-binary "%VOSK_DIR%\libwinpthread-1.dll;vosk" ^
    --hidden-import "vosk" ^
    --hidden-import "vosk.vosk_cffi" ^
    --clean -y ^
    main.py

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ============================================================
    echo   COMPILACION EXITOSA - Python Sistema 3.12
    echo ============================================================
    echo   Ubicacion: dist\EchoesOfBabel\
    echo   Archivo: dist\EchoesOfBabel\EchoesOfBabel.exe
    echo   Asegurate de incluir toda la carpeta si vas a compartirla.
    echo ============================================================
) else (
    echo.
    echo [!] ERROR: La compilacion ha fallado. Revisa los mensajes de arriba.
    echo.
)

pause
