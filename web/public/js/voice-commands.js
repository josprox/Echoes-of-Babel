/**
 * Misma lógica que level_base.py: _GRAMMAR_TOKENS, _VOICE_NORM, _match_voice_command
 * Con mejoras: normalización de texto, alias fonéticos y word-boundary matching.
 */
const GRAMMAR_TOKENS = [
  "cambiar a sombra",
  "cambiar a cero",
  "gira izquierda",
  "gira derecha",
  "media vuelta",
  "detenerse",
  "levantarse",
  "agacharse",
  "adelante",
  "retroceder",
  "continuar",
  "seguir",
  "avanzar",
  "escuchar",
  "silencio",
  "izquierda",
  "derecha",
  "arriba",
  "abajo",
  "caminar",
  "correr",
  "corre",
  "parar",
  "lento",
  "quieto",
  "espera",
  "alto",
  "atras",
  "despacio",
  "rapido",
  "norte",
  "sur",
  "este",
  "oeste",
  "pie",
  "eco",
  "gritar",
  "grito",
  "pulso",
  "fuego",
  "luz",
  "menu",
  "salir",
  "guardar",
  "siguiente",
  "sombra",
  "cero",
];

const VOICE_NORM = {
  atras: "atrás",
  rapido: "correr",
  corre: "correr",
  despacio: "lento",
  norte: "arriba",
  sur: "abajo",
  este: "derecha",
  oeste: "izquierda",
};

const PHONETIC_ALIASES = {
  sombria: "sombra", sombrias: "sombra", sombras: "sombra",
  hecho: "eco", equo: "eco", ecos: "eco",
  luces: "luz", luce: "luz",
  izquierdo: "izquierda", derecho: "derecha",
  detente: "detenerse",
  ceros: "cero",
  grifo: "grito", grite: "grito",
  fuegos: "fuego", fuerte: "fuego",
  para: "parar", parece: "parar",
  quiero: "quieto",
  esperar: "espera",
  camina: "caminar", corriendo: "correr",
  agachar: "agacharse", levantar: "levantarse",
  salte: "salir", sal: "salir",
};

const CMD_LIST = [...new Set(GRAMMAR_TOKENS)].sort((a, b) => b.length - a.length);

function normalizeText(text) {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[.,;:!?¿¡"'·]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function applyAliases(text) {
  return text.split(" ").map((w) => PHONETIC_ALIASES[w] || w).join(" ");
}

function isWordInText(word, text) {
  if (word.includes(" ")) return text.includes(word);
  return text.split(" ").includes(word);
}

export function matchVoiceCommand(text) {
  if (!text) return null;
  const t = applyAliases(normalizeText(text));
  for (const cmd of CMD_LIST) {
    const nc = normalizeText(cmd);
    if (isWordInText(nc, t)) return VOICE_NORM[cmd] || cmd;
  }
  return null;
}

export { GRAMMAR_TOKENS, CMD_LIST, normalizeText, applyAliases };
