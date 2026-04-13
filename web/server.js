/**
 * Sirve la app estática y expone POST /api/transcribe (Google Cloud Speech-to-Text).
 * Credenciales: GOOGLE_APPLICATION_CREDENTIALS (ruta al JSON) o GOOGLE_APPLICATION_CREDENTIALS_JSON (JSON en una línea, p. ej. Vercel).
 */
require("dotenv").config({ path: require("path").join(__dirname, ".env") });

const path = require("path");
const express = require("express");
const cors = require("cors");

const app = express();
const PORT = process.env.PORT || 3000;
const publicDir = path.join(__dirname, "public");

app.use(cors());
app.use(express.json({ limit: "12mb" }));
app.use(
  express.static(publicDir, {
    setHeaders(res, filePath) {
      if (filePath.endsWith(".webmanifest")) {
        res.setHeader("Content-Type", "application/manifest+json; charset=utf-8");
      }
    },
  })
);

let speechClient = null;

function hasGoogleCredentials() {
  const json = process.env.GOOGLE_APPLICATION_CREDENTIALS_JSON;
  if (json && String(json).trim()) return true;
  return Boolean(process.env.GOOGLE_APPLICATION_CREDENTIALS);
}

function getSpeechClient() {
  if (speechClient) return speechClient;
  try {
    // eslint-disable-next-line global-require
    const speech = require("@google-cloud/speech");
    const rawJson = process.env.GOOGLE_APPLICATION_CREDENTIALS_JSON;
    if (rawJson && String(rawJson).trim()) {
      speechClient = new speech.SpeechClient({
        credentials: JSON.parse(String(rawJson)),
      });
    } else {
      speechClient = new speech.SpeechClient();
    }
    return speechClient;
  } catch (e) {
    return null;
  }
}

app.get("/api/health", (req, res) => {
  const hasCreds = hasGoogleCredentials();
  const client = getSpeechClient();
  res.json({
    ok: true,
    googleSpeechReady: Boolean(client && hasCreds),
    googleCredentialsPathSet: Boolean(process.env.GOOGLE_APPLICATION_CREDENTIALS),
    googleCredentialsJsonEnvSet: Boolean(
      process.env.GOOGLE_APPLICATION_CREDENTIALS_JSON &&
        String(process.env.GOOGLE_APPLICATION_CREDENTIALS_JSON).trim()
    ),
  });
});

/**
 * Body: { audioBase64: string, mimeType?: string, encodingHint?: string }
 * Devuelve { transcript, raw } o error.
 */
app.post("/api/transcribe", async (req, res) => {
  const hasCreds = hasGoogleCredentials();
  const client = getSpeechClient();
  if (!client || !hasCreds) {
    return res.status(503).json({
      error:
        "Google Speech no está configurado. Define GOOGLE_APPLICATION_CREDENTIALS o GOOGLE_APPLICATION_CREDENTIALS_JSON (web/.env) o usa el modo navegador.",
    });
  }

  const { audioBase64, mimeType = "audio/webm", encodingHint } = req.body || {};
  if (!audioBase64 || typeof audioBase64 !== "string") {
    return res.status(400).json({ error: "Falta audioBase64" });
  }

  let audioBytes;
  try {
    audioBytes = Buffer.from(audioBase64, "base64");
  } catch {
    return res.status(400).json({ error: "audioBase64 inválido" });
  }

  const mime = String(mimeType).toLowerCase();
  let config = {
    languageCode: "es-ES",
    enableAutomaticPunctuation: false,
    model: "default",
  };

  if (encodingHint === "LINEAR16" || mime.includes("wav")) {
    config = {
      ...config,
      encoding: "LINEAR16",
      sampleRateHertz: 16000,
    };
  } else if (mime.includes("webm") || mime.includes("opus")) {
    config = {
      ...config,
      encoding: "WEBM_OPUS",
      sampleRateHertz: 48000,
    };
  } else {
    config = {
      ...config,
      encoding: "ENCODING_UNSPECIFIED",
    };
  }

  const extractTranscript = (response) =>
    (response.results || [])
      .map((r) => (r.alternatives && r.alternatives[0] ? r.alternatives[0].transcript : ""))
      .filter(Boolean)
      .join(" ")
      .trim();

  const attempts = [
    config,
    {
      languageCode: "es-ES",
      enableAutomaticPunctuation: false,
      encoding: "ENCODING_UNSPECIFIED",
    },
  ];

  let lastResponse = null;
  let transcript = "";
  let lastErr = null;

  for (const cfg of attempts) {
    try {
      const [response] = await client.recognize({
        config: cfg,
        audio: { content: audioBytes },
      });
      lastResponse = response;
      transcript = extractTranscript(response);
      if (transcript) break;
    } catch (err) {
      lastErr = err;
    }
  }

  if (!transcript && lastErr) {
    console.error("[transcribe]", lastErr.message);
    return res.status(500).json({
      error: lastErr.message || "Error en reconocimiento",
    });
  }

  return res.json({ transcript, raw: lastResponse });
});

module.exports = app;

if (require.main === module) {
  app.listen(PORT, () => {
    console.log(`Echoes web: http://localhost:${PORT}`);
    if (!hasGoogleCredentials()) {
      console.log(
        "[INFO] Sin credenciales de Google Cloud: el modo Google Cloud STT estará desactivado; usa el modo navegador."
      );
    }
  });
}
