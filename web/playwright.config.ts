// T011 Playwright E2E (IMPLEMENTATION_PLAN §8.4 steps 8–9: export JSON /
// Markdown, re-import JSON, verify the hash).
//
// No Playwright browser download is involved: the tests launch the
// Chromium already cached on this VM (~/.cache/ms-playwright) via
// executablePath (CHROME_PATH overrides; otherwise the cached
// chromium-1254 full build, then chromium-1248). The Python loopback
// server is started by webServer on 127.0.0.1:8765 (reuseExistingServer
// lets a manually started server stand in). Run `npm run build` first:
// the server serves the built web/dist, not the Vite dev server.
//
// Specs are named *.e2e.ts (testMatch below) so that `npm run test`
// (Vitest, default include *.test.* / *.spec.*) never picks them up.
import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

function cachedChromium(): string | undefined {
  const candidates = [
    process.env.CHROME_PATH,
    join(
      homedir(),
      ".cache/ms-playwright/chromium-1254/chrome-linux64/chrome",
    ),
    join(
      homedir(),
      ".cache/ms-playwright/chromium-1248/chrome-linux/chrome",
    ),
  ];
  return candidates.find((p) => p !== undefined && existsSync(p));
}

const executablePath = cachedChromium();
if (!executablePath) {
  throw new Error(
    "No cached Chromium found for the E2E run: set CHROME_PATH or install " +
      "a Playwright browser into ~/.cache/ms-playwright.",
  );
}

export default defineConfig({
  testDir: "./tests/e2e",
  testMatch: "**/*.e2e.ts",
  timeout: 60_000,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:8765",
    launchOptions: {
      executablePath,
      args: ["--no-sandbox"],
    },
  },
  webServer: {
    command:
      "PYTHONPATH=src_py python3 -m frameshift serve --host 127.0.0.1 --port 8765",
    url: "http://127.0.0.1:8765/api/health",
    cwd: "..",
    reuseExistingServer: true,
    timeout: 30_000,
  },
});
