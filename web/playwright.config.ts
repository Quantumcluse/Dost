import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

// The real program with the simulated Dost: no sound, no microphone, its own port and database.
const db = join(tmpdir(), `dost-e2e-${process.pid}`, "dost.db");
const python = process.platform === "win32" ? "..\\.venv\\Scripts\\python.exe" : "../.venv/bin/python";

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 30_000,
  use: { baseURL: "http://127.0.0.1:8011", channel: "msedge", viewport: { width: 1280, height: 800 }, screenshot: "only-on-failure" },
  webServer: {
    command: `${python} ../app/main.py --sim --mute --no-prompt --api-port 8011 --db "${process.env.DOST_E2E_DB ??= db}"`,
    url: "http://127.0.0.1:8011/state", timeout: 120_000, reuseExistingServer: false,
  },
});
