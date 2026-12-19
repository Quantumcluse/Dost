import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// npm run dev: the page comes from Vite, everything else from the running Dost program
const api = process.env.DOST_API ?? "http://127.0.0.1:8000";
const routes = ["state", "events", "infer", "interactions", "readings", "analytics", "journal", "export",
  "device", "timer", "settings", "voice", "weather", "spotify", "logs", "listen", "health", "memory", "focus", "game",
  "saathi", "mode"];

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173, strictPort: true,
    proxy: Object.fromEntries(routes.map((r) => [`/${r}`, { target: api, changeOrigin: true }])),
  },
  build: { target: "es2022", assetsInlineLimit: 0 },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
