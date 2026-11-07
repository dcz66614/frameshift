// T011 export E2E (IMPLEMENTATION_PLAN §8.4 steps 8–9).
//
// Drives the real built UI (served by the Python loopback server on
// 127.0.0.1:8765) in the cached Chromium via Playwright:
//   1. load the FS-025 preset and analyse -> AMBIGUOUS;
//   2. export JSON / Markdown / scenario through the UI buttons and
//      read the downloaded files;
//   3. re-import the exported scenario JSON through the UI file input
//      and re-analyse -> the same run_hash (§8.4 step 9);
//   4. verify the exported analysis hash through the UI button;
//   5. check the Markdown report content (witness fractions, hash,
//      per-hypothesis rows) and that every request stayed loopback.
//
// Run after `npm run build` (the server serves web/dist).
// Run: cd web && npm run test:e2e -- --grep export
import { test, expect, type Download, type Page } from "@playwright/test";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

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

test.describe("export", () => {
  test("export JSON/Markdown/scenario, re-import and verify the hash", async ({
    page,
    request,
  }) => {
    const urls: string[] = [];
    page.on("request", (req) => urls.push(req.url()));

    await page.goto("/");
    await expect(page.getByTestId("status-bar")).toBeVisible();

    // 1. FS-025 preset + analyse -> AMBIGUOUS.
    await page.getByTestId("preset-FS-025").click();
    await page.getByTestId("analyze-button").click();
    await expect(page.getByTestId("status-banner")).toContainText("AMBIGUOUS");
    const runHash = (await page.getByTestId("run-hash").textContent()) ?? "";
    expect(runHash).toMatch(/^sha256:[0-9a-f]{64}$/);

    // 2a. UI export: JSON analysis result.
    const jsonExport = await downloadText(page, "export-json-button");
    expect(jsonExport.name).toBe("FS-025.analysis.json");
    await expect(page.getByTestId("export-message")).toContainText(
      "已下载 JSON 分析结果",
    );
    const exportedAnalysis = JSON.parse(jsonExport.text) as Record<
      string,
      unknown
    >;
    expect(exportedAnalysis.run_hash).toBe(runHash);
    expect(exportedAnalysis.scenario_id).toBe("FS-025");
    expect(exportedAnalysis.status).toBe("AMBIGUOUS");

    // 2b. UI export: Markdown witness report.
    const mdExport = await downloadText(page, "export-markdown-button");
    expect(mdExport.name).toBe("FS-025.report.md");
    await expect(page.getByTestId("export-message")).toContainText(
      "已下载 Markdown 报告",
    );
    for (const needle of [
      "86400000/1001",
      "86400/1",
      "86400/1001",
      "86313",
      runHash,
      "USER_VALUE_NOT_MEASURED",
      "## 最短漂移见证",
      "## 各假设结果",
      "## 如何独立复算",
    ]) {
      expect(mdExport.text).toContain(needle);
    }

    // 2c. UI export: original scenario JSON.
    const scenarioExport = await downloadText(page, "export-scenario-button");
    expect(scenarioExport.name).toBe("FS-025.scenario.json");
    await expect(page.getByTestId("export-message")).toContainText(
      "已下载原始场景 JSON",
    );
    const scenarioDoc = JSON.parse(scenarioExport.text) as Record<
      string,
      unknown
    >;
    expect(scenarioDoc.id).toBe("FS-025");
    expect(scenarioDoc.schema).toBe("frameshift.edit-list/v1");

    // 3. §8.4 step 9: re-import the exported scenario through the UI
    // file input and re-analyse — the run_hash must be unchanged.
    const dir = mkdtempSync(join(tmpdir(), "frameshift-e2e-"));
    const filePath = join(dir, "FS-025.scenario.json");
    writeFileSync(filePath, scenarioExport.text, "utf-8");
    await page.setInputFiles(
      '[data-testid="import-file-input"]',
      filePath,
    );
    await expect(page.getByTestId("import-message")).toContainText("已导入");
    await expect(page.getByTestId("import-message")).toContainText("FS-025");
    // The UI download pretty-prints the scenario JSON (2-space indent),
    // so the textarea holds `"id": "FS-025"` with a space.
    await expect(page.getByTestId("edit-list-json")).toHaveValue(
      /"id": "FS-025"/,
    );
    await page.getByTestId("analyze-button").click();
    await expect(page.getByTestId("status-banner")).toContainText("AMBIGUOUS");
    await expect(page.getByTestId("run-hash")).toHaveText(runHash);

    // 4. UI hash verification button (re-export + fresh re-analysis).
    await page.getByTestId("verify-export-button").click();
    await expect(page.getByTestId("export-message")).toContainText(
      "导出哈希验证通过",
    );

    // 5. API-level round trip: the exported scenario re-analysed over
    // HTTP yields the same run_hash.
    const reanalysis = await request.post("/api/analyze", {
      data: scenarioDoc,
    });
    expect(reanalysis.ok()).toBe(true);
    const reanalysisBody = (await reanalysis.json()) as Record<
      string,
      unknown
    >;
    expect(reanalysisBody.run_hash).toBe(runHash);

    // 6. Zero external network requests during the whole flow.
    const external = urls.filter(
      (u) => !u.startsWith("http://127.0.0.1:8765"),
    );
    expect(external).toEqual([]);
  });

  test("export invalid file import is rejected with a message", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page.getByTestId("status-bar")).toBeVisible();

    const dir = mkdtempSync(join(tmpdir(), "frameshift-e2e-"));
    const wrongSchema = join(dir, "wrong.json");
    writeFileSync(
      wrongSchema,
      JSON.stringify({ schema: "frameshift.analysis/v1" }),
      "utf-8",
    );
    await page.setInputFiles(
      '[data-testid="import-file-input"]',
      wrongSchema,
    );
    await expect(page.getByTestId("import-message")).toContainText(
      "不是 frameshift.edit-list/v1",
    );

    const badJson = join(dir, "bad.json");
    writeFileSync(badJson, "{not json", "utf-8");
    await page.setInputFiles('[data-testid="import-file-input"]', badJson);
    await expect(page.getByTestId("import-message")).toContainText("导入失败");
  });
});
