/**
 * En GitHub Pages el front y el API no comparten origen: define window.ECHOES_API_BASE
 * con la URL HTTPS del backend (p. ej. Railway). Vacío = mismo origen (npm start).
 */
export function apiUrl(path) {
  const p = path.startsWith("/") ? path : `/${path}`;
  const raw =
    typeof window !== "undefined" && window.ECHOES_API_BASE != null
      ? String(window.ECHOES_API_BASE).trim().replace(/\/$/, "")
      : "";
  if (raw) {
    return `${raw}${p}`;
  }
  return p;
}
