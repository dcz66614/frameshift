// T012 full-flow E2E (IMPLEMENTATION_PLAN §8.4, all 10 steps in one run).
//
// Drives the real built UI (served by the Python loopback server on
// 127.0.0.1:8765) in the cached Chromium via Playwright:
//   1. open the home page;
//   2. load FS-025;
//   3. confirm AMBIGUOUS and the candidate count (7);
//   4. select two hypotheses (timeline follows each selection);
//   5. view the shortest drift witness (prefix 1, both exact
//      boundaries, delta, first different frame);
//   6. open FS-031, see LABEL_SKIP_ONLY;
//   7. open FS-032, see ACTUAL_FRAME_GAP;
//   8. export JSON / Markdown;
//   9. re-import the exported scenario JSON and verify the hash;
//  10. intercept every request and assert the external count is 0.
// The intercepted request list is also written to
// evidence/offline/e2e-network-requests.json as offline evidence.
//
// Run after `npm run build` (the server serves web/dist).
// Run: cd web && npm run test:e2e -- --grep full-flow
import { test, expect, type Download, type Page } from "@playwright/test";
import {
  mkdirSync,
  mkdtempSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const EVIDENCE_PATH = join(
  dirname(fileURLToPath(import.meta.url)),
  "..",
  "..",
  "..",
  "evidence",
  "offline",
  "e2e-network-requests.json",
);

async function downloadText(page: Page, testId: string) {
  const downloadPromise = page.waitForEvent("download");
  await page.getByTestId(testId).click();
  const download: Download = await downloadPromise;
  const path = await download.path();
  expect(path).not.toBeNull();
  return {
    name: download.suggestedFilename(),
    text: readFileSync(path as string, "utf-8"),
  };
}

test.describe("full-flow", () => {
  test("§8.4 ten steps: FS-025 AMBIGUOUS, witness, FS-031/032 continuity, export, re-import, zero external requests", async ({
    page,
    request,
  }) => {
    const urls: string[] = [];
    page.on("request", (req) => urls.push(req.url()));

    // 1. Open the home page.
    await page.goto("/");
    await expect(page.getByTestId("status-bar")).toBeVisible();
    await expect(page.getByTestId("status-offline")).toContainText("离线");

    // 2. Load FS-025 and analyse.
    await page.getByTestId("preset-FS-025").click();
    await page.getByTestId("analyze-button").click();
    await expect(page.getByTestId("status-banner")).toContainText("AMBIGUOUS");

    // 3. Confirm AMBIGUOUS and the candidate count (7 hypotheses:
    // 7 legal rate/mode combinations x HALF_OPEN, endpoint fixed).
    await expect(page.getByTestId("hypothesis-count")).toContainText("7 个");
    const runHash025 = (await page.getByTestId("run-hash").textContent()) ?? "";
    expect(runHash025).toMatch(/^sha256:[0-9a-f]{64}$/);

    // 4. Select two hypotheses, one after the other; the timeline
    // follows each selection (single-select UI: the witness panel
    // always shows both sides of the shortest-witness pair).
    const hypA = page.locator('[data-testid="hypothesis-24/1|NDF|HALF_OPEN"]');
    const hypB = page.locator(
      '[data-testid="hypothesis-24000/1001|NDF|HALF_OPEN"]',
    );
    await hypA.click();
    await expect(page.getByTestId("timeline-hypothesis")).toContainText(
      "24（24/1） | NDF | 半开",
    );
    await expect(hypA).toHaveAttribute("aria-pressed", "true");
    await hypB.click();
    await expect(page.getByTestId("timeline-hypothesis")).toContainText(
      "23.976（24000/1001） | NDF | 半开",
    );
    await expect(hypB).toHaveAttribute("aria-pressed", "true");

    // 5. View the shortest drift witness.
    await expect(page.getByTestId("witness-panel")).toBeVisible();
    await expect(page.getByTestId("witness-prefix")).toContainText(
      "前 1 个剪辑段",
    );
    await expect(page.getByTestId("witness-segment")).toHaveText("C001");
    await expect(page.getByTestId("witness-boundary-a")).toHaveText(
      "86400000/1001",
    );
    await expect(page.getByTestId("witness-boundary-b")).toHaveText("86400/1");
    await expect(page.getByTestId("witness-delta")).toHaveText("86400/1001");
    await expect(page.getByTestId("witness-first-frame")).toContainText(
      "86313",
    );

    // 6. Open FS-031: LABEL_SKIP_ONLY.
    await page.getByTestId("preset-FS-031").click();
    await page.getByTestId("analyze-button").click();
    await expect(page.getByTestId("status-banner")).toContainText(
      "UNAMBIGUOUS_WITHIN_MODEL",
    );
    await expect(page.getByTestId("continuity-A001")).toHaveText(
      "LABEL_SKIP_ONLY",
    );

    // 7. Open FS-032: ACTUAL_FRAME_GAP.
    await page.getByTestId("preset-FS-032").click();
    await page.getByTestId("analyze-button").click();
    await expect(page.getByTestId("status-banner")).toContainText(
      "UNAMBIGUOUS_WITHIN_MODEL",
    );
    await expect(page.getByTestId("continuity-A001")).toHaveText(
      "ACTUAL_FRAME_GAP",
    );
    const runHash032 = (await page.getByTestId("run-hash").textContent()) ?? "";
    expect(runHash032).toMatch(/^sha256:[0-9a-f]{64}$/);
    expect(runHash032).not.toBe(runHash025);

    // 8. Export JSON and Markdown.
    const jsonExport = await downloadText(page, "export-json-button");
    expect(jsonExport.name).toBe("FS-032.analysis.json");
    const exportedAnalysis = JSON.parse(jsonExport.text) as Record<
      string,
      unknown
    >;
    expect(exportedAnalysis.run_hash).toBe(runHash032);
    expect(exportedAnalysis.scenario_id).toBe("FS-032");
    const mdExport = await downloadText(page, "export-markdown-button");
    expect(mdExport.name).toBe("FS-032.report.md");
    for (const needle of [
      "ACTUAL_FRAME_GAP",
      runHash032,
      "USER_VALUE_NOT_MEASURED",
      "## 最短漂移见证",
      "## 各假设结果",
    ]) {
      expect(mdExport.text).toContain(needle);
    }

    // 9. Re-import the exported scenario JSON and verify the hash.
    const scenarioExport = await downloadText(page, "export-scenario-button");
    expect(scenarioExport.name).toBe("FS-032.scenario.json");
    const scenarioDoc = JSON.parse(scenarioExport.text) as Record<
      string,
      unknown
    >;
    expect(scenarioDoc.id).toBe("FS-032");
    const dir = mkdtempSync(join(tmpdir(), "frameshift-e2e-"));
    const filePath = join(dir, "FS-032.scenario.json");
    writeFileSync(filePath, scenarioExport.text, "utf-8");
    await page.setInputFiles('[data-testid="import-file-input"]', filePath);
    await expect(page.getByTestId("import-message")).toContainText("已导入");
    await page.getByTestId("analyze-button").click();
    await expect(page.getByTestId("status-banner")).toContainText(
      "UNAMBIGUOUS_WITHIN_MODEL",
    );
    await expect(page.getByTestId("run-hash")).toHaveText(runHash032);
    // API-level round trip as a second leg.
    const reanalysis = await request.post("/api/analyze", {
      data: scenarioDoc,
    });
    expect(reanalysis.ok()).toBe(true);
    const reanalysisBody = (await reanalysis.json()) as Record<
      string,
      unknown
    >;
    expect(reanalysisBody.run_hash).toBe(runHash032);

    // 10. Intercept every request: external count must be 0.
    const external = urls.filter((u) => !u.startsWith("http://127.0.0.1:8765"));
    expect(urls.length).toBeGreaterThan(0);
    expect(external).toEqual([]);
    mkdirSync(dirname(EVIDENCE_PATH), { recursive: true });
    writeFileSync(
      EVIDENCE_PATH,
      JSON.stringify(
        {
          spec: "web/tests/e2e/full-flow.e2e.ts",
          plan_step: 10,
          base_url: "http://127.0.0.1:8765",
          total_requests: urls.length,
          external_requests: external,
          external_request_count: external.length,
          requests: urls,
        },
        null,
        2,
      ) + "\n",
      "utf-8",
    );
  });
});
