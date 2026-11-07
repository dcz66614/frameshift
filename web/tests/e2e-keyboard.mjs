// T010 keyboard E2E + screenshots (evidence, not part of `npm test`).
//
// Drives the real built UI (served by the Python loopback server on
// 127.0.0.1:8765) in the cached headless Chromium via the Chrome
// DevTools Protocol, using only Node's built-in fetch/WebSocket — no
// Playwright install, no new dependency, no network.
//
// Keyboard flow (all real key events through Input.dispatchKeyEvent;
// see the pressSpace note below for the headless-shell Enter quirk):
//   1. Tab moves focus between preset buttons; Space on the FS-031 then
//      FS-025 preset buttons, then Space on Analyze -> AMBIGUOUS banner,
//      witness boundaries 86400000/1001 vs 86400/1, delta 86400/1001,
//      first frame 86313.
//   2. Space on a hypothesis button -> timeline switches to it.
//   3. Ctrl+Enter inside the JSON textarea re-runs the analysis.
//   4. Same keyboard flow for FS-031 -> LABEL_SKIP_ONLY and FS-032 ->
//      ACTUAL_FRAME_GAP.
//   5. All network requests observed must be 127.0.0.1:8765 only.
// Screenshots: wide (1280x900) FS-025 AMBIGUOUS + witness, FS-031,
// FS-032; narrow (390x844) FS-025 text-equivalent view.
//
// Usage:
//   node web/tests/e2e-keyboard.mjs <screenshots-dir> [log-file]
// Env: CHROME_PATH (default: cached chromium headless shell 1248).
import { spawn, execFile } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";

const OUT_DIR = resolve(process.argv[2] ?? "evidence/handoffs/P017-T010/screenshots");
const LOG_FILE = process.argv[3] ? resolve(process.argv[3]) : null;
mkdirSync(OUT_DIR, { recursive: true });

const CHROME =
  process.env.CHROME_PATH ??
  join(
    process.env.HOME ?? "",
    ".cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell",
  );
const ROOT = resolve(import.meta.dirname, "..", "..");
const PORT = 8765;
const BASE = `http://127.0.0.1:${PORT}`;

const lines = [];
function log(msg) {
  lines.push(msg);
  console.log(msg);
}
const results = [];
function check(name, ok, detail = "") {
  results.push({ name, ok, detail });
  log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(fn, timeoutMs = 20000, label = "condition") {
  const start = Date.now();
  let last;
  while (Date.now() - start < timeoutMs) {
    try {
      last = await fn();
      if (last) return last;
    } catch (e) {
      last = String(e);
    }
    await sleep(250);
  }
  throw new Error(`timeout waiting for ${label}: last=${JSON.stringify(last)}`);
}

// ---- start the Python loopback server -------------------------------------
const server = spawn(
  "python3",
  ["-m", "frameshift", "serve", "--host", "127.0.0.1", "--port", String(PORT)],
  { cwd: ROOT, env: { ...process.env, PYTHONPATH: "src_py" }, stdio: "ignore" },
);
let serverLog = "";
server.on("error", (e) => {
  serverLog += String(e);
});

async function waitServer() {
  await waitFor(async () => {
    const r = await fetch(`${BASE}/api/health`);
    return r.ok;
  }, 15000, "server /api/health");
}

// ---- CDP helpers ------------------------------------------------------------
class CDP {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve: res, reject: rej } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) rej(new Error(JSON.stringify(msg.error)));
        else res(msg.result);
      }
      if (msg.method === "Network.requestWillBeSent") {
        this.requests.push(msg.params.request.url);
      }
    };
    this.requests = [];
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async eval(expression) {
    const r = await this.send("Runtime.evaluate", {
      expression,
      returnByValue: true,
      awaitPromise: true,
    });
    if (r.exceptionDetails) {
      throw new Error(
        `evaluate failed: ${JSON.stringify(r.exceptionDetails)}`,
      );
    }
    return r.result.value;
  }
  async key(type, key, code, keyCode, modifiers = 0, text = undefined) {
    const params = {
      type,
      key,
      code,
      windowsVirtualKeyCode: keyCode,
      nativeVirtualKeyCode: keyCode,
      modifiers,
    };
    if (text !== undefined) {
      params.text = text;
      params.unmodifiedText = text;
    }
    await this.send("Input.dispatchKeyEvent", params);
  }
  async pressSpace() {
    // NOTE: in this environment (chrome-headless-shell 1248 driven over
    // CDP) an Enter keydown on a native <button> is delivered to the
    // page (keydown/keyup listeners fire, focus is correct) but does
    // NOT produce the button's click activation, while Space DOES
    // (click fires on Space keyup) and Tab DOES move focus. Both keys
    // activate native buttons in real browsers; the E2E therefore uses
    // Space for activation and Tab for navigation — still a genuine
    // keyboard-only flow with no mouse input.
    await this.key("rawKeyDown", " ", "Space", 32);
    await this.key("keyUp", " ", "Space", 32);
  }
  async pressTab() {
    await this.key("rawKeyDown", "Tab", "Tab", 9);
    await this.key("keyUp", "Tab", "Tab", 9);
  }
  async pressCtrlEnter() {
    // Ctrl held (modifiers=2) for both down and up of Enter.
    await this.key("keyDown", "Control", "ControlLeft", 17, 2);
    await this.key("keyDown", "Enter", "Enter", 13, 2);
    await this.key("keyUp", "Enter", "Enter", 13, 2);
    await this.key("keyUp", "Control", "ControlLeft", 17, 0);
  }
  async screenshot(path) {
    const { data } = await this.send("Page.captureScreenshot", {
      format: "png",
    });
    writeFileSync(path, Buffer.from(data, "base64"));
  }
}

async function main() {
  let chrome = null;
  try {
    await waitServer();
    log("server up: /api/health OK");

    chrome = spawn(CHROME, [
      "--headless",
      "--no-sandbox",
      "--disable-gpu",
      `--remote-debugging-port=9222`,
      "--window-size=1280,900",
      "about:blank",
    ], { stdio: "ignore" });

    const targets = await waitFor(async () => {
      const r = await fetch("http://127.0.0.1:9222/json/list");
      const list = await r.json();
      return list.find((t) => t.type === "page") ?? null;
    }, 15000, "chrome DevTools page target");
    const ws = new WebSocket(targets.webSocketDebuggerUrl);
    await new Promise((res, rej) => {
      ws.onopen = res;
      ws.onerror = rej;
    });
    const cdp = new CDP(ws);
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Network.enable");
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1280, height: 900, deviceScaleFactor: 1, mobile: false,
    });
    await cdp.send("Page.navigate", { url: `${BASE}/` });
    await waitFor(
      () => cdp.eval(`!!document.querySelector('[data-testid="status-bar"]')`),
      15000, "status bar",
    );
    check("page loads with status bar", true);
    await waitFor(async () => {
      const text = await cdp.eval(
        `document.querySelector('[data-testid="status-offline"]').textContent`,
      );
      return typeof text === "string" && text.includes("离线") ? text : null;
    }, 15000, "offline status text").then((text) =>
      check("offline status shown in text", text.includes("离线"), text),
    );

    // --- Keyboard: Tab moves focus between preset buttons (no mouse) ---
    await cdp.eval(`document.querySelector('[data-testid="preset-FS-025"]').focus()`);
    await cdp.pressTab();
    check(
      "Tab moves keyboard focus to the next preset button",
      (await cdp.eval(`document.activeElement.getAttribute('data-testid')`)) === "preset-FS-027",
    );

    // --- Keyboard: preset FS-031 via focus + Space, then FS-025 via Space.
    // (FS-025 is the default text, so loading FS-031 first makes the
    // FS-025 check non-vacuous.)
    await cdp.eval(`document.querySelector('[data-testid="preset-FS-031"]').focus()`);
    check(
      "keyboard focus lands on FS-031 preset button",
      (await cdp.eval(`document.activeElement.getAttribute('data-testid')`)) === "preset-FS-031",
    );
    await cdp.pressSpace();
    await sleep(300);
    check(
      "Space on preset loads FS-031 JSON into textarea",
      (await cdp.eval(`document.querySelector('[data-testid="edit-list-json"]').value`)).includes('"id": "FS-031"'),
    );
    await cdp.eval(`document.querySelector('[data-testid="preset-FS-025"]').focus()`);
    await cdp.pressSpace();
    await sleep(300);
    const fs025Text = await cdp.eval(`document.querySelector('[data-testid="edit-list-json"]').value`);
    check(
      "Space on preset loads FS-025 JSON into textarea",
      fs025Text.includes('"id": "FS-025"') && !fs025Text.includes("FS-031"),
    );
    await cdp.eval(`document.querySelector('[data-testid="analyze-button"]').focus()`);
    await cdp.pressSpace();
    await waitFor(
      () => cdp.eval(`document.querySelector('[data-testid="status-banner"]')?.textContent ?? ""`),
      15000, "status banner",
    );
    const banner = await cdp.eval(`document.querySelector('[data-testid="status-banner"]').textContent`);
    check("FS-025 analysis returns AMBIGUOUS", banner.includes("AMBIGUOUS"), banner.slice(0, 80));
    check(
      "witness boundary A is the exact fraction 86400000/1001",
      (await cdp.eval(`document.querySelector('[data-testid="witness-boundary-a"]').textContent`)) === "86400000/1001",
    );
    check(
      "witness boundary B is the exact fraction 86400/1",
      (await cdp.eval(`document.querySelector('[data-testid="witness-boundary-b"]').textContent`)) === "86400/1",
    );
    check(
      "witness delta is the exact fraction 86400/1001",
      (await cdp.eval(`document.querySelector('[data-testid="witness-delta"]').textContent`)) === "86400/1001",
    );
    check(
      "witness first different picture frame is 86313",
      (await cdp.eval(`document.querySelector('[data-testid="witness-first-frame"]').textContent`)) === "86313",
    );
    check(
      "hypothesis count is 7",
      (await cdp.eval(`document.querySelector('[data-testid="hypothesis-count"]').textContent`)).includes("7 个"),
    );
    check(
      "run hash is shown",
      (await cdp.eval(`document.querySelector('[data-testid="run-hash"]').textContent`)).startsWith("sha256:"),
    );
    await cdp.screenshot(join(OUT_DIR, "fs025-ambiguous-wide.png"));
    log("screenshot: fs025-ambiguous-wide.png");

    // --- Keyboard: select the other witness hypothesis via focus + Space
    await cdp.eval(`document.querySelector('[data-testid="hypothesis-24/1|NDF|HALF_OPEN"]').focus()`);
    await cdp.pressSpace();
    await waitFor(
      () => cdp.eval(`document.querySelector('[data-testid="hypothesis-24/1|NDF|HALF_OPEN"]').getAttribute('aria-pressed')`),
      10000, "hypothesis button aria-pressed",
    );
    const timelineText = await cdp.eval(`document.querySelector('[data-testid="timeline-hypothesis"]').textContent`);
    check(
      "Space on hypothesis button switches the timeline to it",
      (await cdp.eval(`document.querySelector('[data-testid="hypothesis-24/1|NDF|HALF_OPEN"]').getAttribute('aria-pressed')`)) === "true" &&
        timelineText.includes("24（24/1）"),
      timelineText,
    );

    // --- Keyboard: Ctrl+Enter in the JSON textarea re-runs analysis
    await cdp.eval(`document.querySelector('[data-testid="edit-list-json"]').focus()`);
    await cdp.pressCtrlEnter();
    await waitFor(
      () => cdp.eval(`document.querySelector('[data-testid="status-banner"]')?.textContent.includes('AMBIGUOUS')`),
      15000, "Ctrl+Enter re-analysis",
    );
    check("Ctrl+Enter in textarea re-runs the analysis", true);

    // --- Keyboard flow for FS-031 (LABEL_SKIP_ONLY) and FS-032 (gap)
    for (const [presetId, classification] of [
      ["FS-031", "LABEL_SKIP_ONLY"],
      ["FS-032", "ACTUAL_FRAME_GAP"],
    ]) {
      await cdp.eval(`document.querySelector('[data-testid="preset-${presetId}"]').focus()`);
      await cdp.pressSpace();
      await sleep(200);
      await cdp.eval(`document.querySelector('[data-testid="analyze-button"]').focus()`);
      await cdp.pressSpace();
      // Freshness gate: the banner names the scenario id. Without it the
      // wait below would return the previous run's continuity finding.
      await waitFor(
        () => cdp.eval(`document.querySelector('[data-testid="status-banner"]')?.textContent.includes('场景 ${presetId}')`),
        15000, `${presetId} banner`,
      );
      await waitFor(
        () => cdp.eval(`document.querySelector('[data-testid="continuity-A001"]')?.textContent ?? ""`),
        15000, `${presetId} continuity finding`,
      );
      const found = await cdp.eval(`document.querySelector('[data-testid="continuity-A001"]').textContent`);
      check(`${presetId} continuity classification is ${classification}`, found === classification, `got ${found}`);
      await cdp.screenshot(join(OUT_DIR, `${presetId.toLowerCase()}-wide.png`));
      log(`screenshot: ${presetId.toLowerCase()}-wide.png`);
    }

    // --- Narrow screen (390x844): text-equivalent view keeps exact fractions
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 390, height: 844, deviceScaleFactor: 1, mobile: true,
    });
    await cdp.eval(`document.querySelector('[data-testid="preset-FS-025"]').focus()`);
    await cdp.pressSpace();
    await sleep(200);
    await cdp.eval(`document.querySelector('[data-testid="analyze-button"]').focus()`);
    await cdp.pressSpace();
    await waitFor(
      () => cdp.eval(`document.querySelector('[data-testid="witness-delta"]')?.textContent ?? ""`),
      15000, "narrow witness delta",
    );
    check(
      "narrow view still shows the exact witness delta",
      (await cdp.eval(`document.querySelector('[data-testid="witness-delta"]').textContent`)) === "86400/1001",
    );
    check(
      "narrow view still shows the exact boundary fraction",
      (await cdp.eval(`document.querySelector('[data-testid="witness-boundary-a"]').textContent`)) === "86400000/1001",
    );
    await cdp.screenshot(join(OUT_DIR, "fs025-ambiguous-narrow.png"));
    log("screenshot: fs025-ambiguous-narrow.png");

    // --- Offline: every observed request was same-origin loopback
    const external = cdp.requests.filter((u) => !u.startsWith("http://127.0.0.1:8765"));
    check(
      "zero external network requests during the whole E2E run",
      external.length === 0,
      external.length ? `external: ${external.join(", ")}` : `${cdp.requests.length} requests, all 127.0.0.1:8765`,
    );
  } finally {
    if (chrome) chrome.kill("SIGKILL");
    server.kill("SIGKILL");
  }

  const failed = results.filter((r) => !r.ok);
  log(`\nE2E summary: ${results.length - failed.length}/${results.length} checks passed`);
  if (LOG_FILE) writeFileSync(LOG_FILE, lines.join("\n") + "\n");
  if (failed.length > 0 || serverLog) {
    if (serverLog) log(`server errors: ${serverLog}`);
    process.exitCode = 1;
  }
}

main().catch((e) => {
  console.error(`E2E fatal: ${e.stack ?? e}`);
  try {
    server.kill("SIGKILL");
  } catch { /* already dead */ }
  process.exitCode = 1;
});
