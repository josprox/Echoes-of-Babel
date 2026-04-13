@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo =============================================
echo  Echoes of Babel — preparar deploy en Vercel
echo =============================================
echo.

set "SRC=build\web"
set "DEST=web\public\game"

if not exist "%SRC%\index.html" (
    echo [ERROR] No se encontro el build de pygbag en %SRC%.
    echo         Ejecuta primero build_web.bat para compilar el juego.
    echo.
    pause
    exit /b 1
)

set "CDN_LOCAL=web\public\game\cdn"

echo Copiando build de pygbag a %DEST% ...

if exist "%DEST%\index.html" del "%DEST%\index.html"
if exist "%DEST%\favicon.png" del "%DEST%\favicon.png"
if exist "%DEST%\echoes-of-babel.apk" del "%DEST%\echoes-of-babel.apk"
if exist "%DEST%\echoes-of-babel.tar.gz" del "%DEST%\echoes-of-babel.tar.gz"

xcopy /q /y "%SRC%\echoes-of-babel.apk" "%DEST%\"
xcopy /q /y "%SRC%\echoes-of-babel.tar.gz" "%DEST%\"
xcopy /q /y "%SRC%\favicon.png" "%DEST%\"

echo Aplicando index.html local (sin CDN externo)...
if not exist "%CDN_LOCAL%\pythons.js" (
    echo [AVISO] No se encontraron archivos CDN locales en %CDN_LOCAL%.
    echo         El juego necesita cdn/pythons.js, cdn/cpython312/main.js, etc.
    echo         Estos archivos ya deben estar descargados en el repo.
)

echo.
echo Listo. Estructura para Vercel:
echo   /          = PWA de voz  (web/public/)
echo   /game/     = Juego WASM  (web/public/game/)  [CDN local]
echo   /api/*     = API Node    (web/api/)
echo.
echo Ahora despliega con:
echo   cd web
echo   npx vercel --prod
echo.
pause
