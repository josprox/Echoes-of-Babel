# Desplegar la aplicación web en HTTPS (GitHub Pages u otro hosting estático)

GitHub Pages **solo sirve archivos estáticos** (HTML/CSS/JS). El servidor Node (`server.js`) con `/api/transcribe` **no puede ejecutarse en Pages**; debe vivir en otro sitio con HTTPS.

## Opción A — GitHub Actions (esta repo)

1. En el repositorio: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. Haz push a la rama configurada en `.github/workflows/deploy-github-pages.yml` (por defecto `main`). El workflow sube la carpeta `web/public`.
3. La URL será del tipo `https://<usuario>.github.io/<repositorio>/` (o dominio custom si lo configuras).

## Modo navegador (sin backend)

En Pages funciona el **modo navegador** (Web Speech API): micrófono y HTTPS los cumple GitHub.

## Modo Google Cloud (API en otro servidor)

1. Despliega **solo** `web/` en Railway, Render, Fly.io, Google Cloud Run, etc. (`npm start`, variable `PORT`, `GOOGLE_APPLICATION_CREDENTIALS` en el panel).
2. Anota la URL HTTPS del API, por ejemplo `https://echoes-api-xxxx.up.railway.app`.
3. En producción, el front debe llamar a ese origen:
   - Abre la app con query:  
     `https://tu-usuario.github.io/tu-repo/?api=https%3A%2F%2Fechoes-api-xxxx.up.railway.app`  
   - O edita `web/public/index.html` y, dentro del primer `<script>`, asigna  
     `window.ECHOES_API_BASE = "https://echoes-api-xxxx.up.railway.app";`  
     antes del cierre del `if (typeof window.ECHOES_API_BASE === "undefined")`.

El servidor ya usa `cors()` abierto; si restringes CORS, permite el origen de tu Pages (`https://tu-usuario.github.io`).

## Archivos importantes

- `web/public/.nojekyll` — evita que Jekyll procese el sitio en Pages.
- Rutas relativas (`./css/...`, `./js/...`) — correctas en subcarpetas de `github.io`.

## Prueba local como en producción

Sirve solo estáticos (por ejemplo `npx serve web/public`) y en el navegador usa `?api=http://localhost:3000` si el API corre en el puerto 3000 (en local HTTP suele bastar; en la vida real el API debe ser HTTPS).
