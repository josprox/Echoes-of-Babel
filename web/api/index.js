/**
 * Handler serverless para Vercel (POST/GET bajo /api/*). El resto lo sirve la carpeta public/.
 */
const serverless = require("serverless-http");
const app = require("../server.js");

module.exports = serverless(app);
