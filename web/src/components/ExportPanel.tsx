// T010 ExportPanel — JSON / Markdown export + copyable summary (§8.1 step 7).
// T011 adds the original-scenario JSON export (/api/export format
// "scenario") and the export-hash verification: the exported analysis
// JSON is re-derived by a fresh /api/analyze of the current document
// and the two run_hash values are compared as strings (the UI never
// recomputes frame math itself).
//
// Export goes through POST /api/export (T009 contract): JSON is the
// canonical analysis result, Markdown is the deterministic report. The
// UI never builds a report from its own state — the summary text below
// is only a copy of API values for pasting elsewhere (see buildSummary).
import { useState } from "react";
import type { AnalysisResult } from "../api/client";
import { ApiError, analyzeEditList, exportJson, exportMarkdown, exportScenario } from "../api/client";
import { buildSummary, exportFilename, parseEditList } from "../api/format";

interface ExportPanelProps {
  analysis: AnalysisResult | null;
  jsonText: string;
}

function download(filename: string, text: string, mime: string): void {
  const blob = new Blob([text], { type: `${mime};charset=utf-8` });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function ExportPanel({ analysis, jsonText }: ExportPanelProps) {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const parsed = parseEditList(jsonText);
  const canExport = parsed.ok && analysis !== null;

  const runExport = async (kind: "json" | "markdown" | "scenario") => {
    if (!parsed.ok) return;
    setBusy(true);
    setMessage("");
    try {
      if (kind === "json") {
        const text = await exportJson(parsed.doc);
        download(
          exportFilename(analysis?.scenario_id, "analysis"),
          text,
          "application/json",
        );
        setMessage("已下载 JSON 分析结果（/api/export，规范化结果）。");
      } else if (kind === "scenario") {
        const text = await exportScenario(parsed.doc);
        download(
          exportFilename(analysis?.scenario_id, "scenario"),
          text,
          "application/json",
        );
        setMessage("已下载原始场景 JSON（/api/export，可重新导入并验证哈希）。");
      } else {
        const text = await exportMarkdown(parsed.doc);
        download(
          exportFilename(analysis?.scenario_id, "report"),
          text,
          "text/markdown",
        );
        setMessage("已下载 Markdown 报告（/api/export，确定性报告）。");
      }
    } catch (cause) {
      setMessage(
        cause instanceof ApiError
          ? `导出失败（${cause.code}）：${cause.message}`
          : `导出失败：${String(cause)}`,
      );
    } finally {
      setBusy(false);
    }
  };

  // T011: re-import + verify the hash in the UI. The exported
  // analysis JSON is fetched again, then the current document is
  // re-analysed; the two run_hash strings must be identical. This
  // is a string comparison of two API values — no frame math is
  // recomputed in the UI.
  const verifyExport = async () => {
    if (!parsed.ok || !analysis) return;
    setBusy(true);
    setMessage("");
    try {
      const exported = await exportJson(parsed.doc);
      const exportedHash = (JSON.parse(exported) as { run_hash?: unknown })
        .run_hash;
      const fresh = await analyzeEditList(parsed.doc);
      if (typeof exportedHash === "string" && exportedHash === fresh.run_hash) {
        setMessage(
          `导出哈希验证通过：重新分析的 run_hash 与导出结果一致（${fresh.run_hash}）。`,
        );
      } else {
        setMessage(
          `导出哈希不一致：导出 ${String(exportedHash)}，重新分析 ${fresh.run_hash}。`,
        );
      }
    } catch (cause) {
      setMessage(
        cause instanceof ApiError
          ? `验证失败（${cause.code}）：${cause.message}`
          : `验证失败：${String(cause)}`,
      );
    } finally {
      setBusy(false);
    }
  };

  const copySummary = async () => {
    if (!analysis) return;
    const text = buildSummary(analysis);
    try {
      await navigator.clipboard.writeText(text);
      setMessage("摘要已复制到剪贴板。");
    } catch {
      setMessage("复制失败：浏览器未授予剪贴板权限，摘要见下方文本框。");
    }
  };

  return (
    <section aria-labelledby="export-heading" className="panel">
      <h2 id="export-heading">6 · 导出</h2>
      {!analysis && (
        <p className="hint">尚未分析：导出需要先有一次分析结果。</p>
      )}
      <div className="button-row">
        <button
          type="button"
          data-testid="export-json-button"
          disabled={!canExport || busy}
          onClick={() => void runExport("json")}
        >
          下载 JSON 结果
        </button>
        <button
          type="button"
          data-testid="export-markdown-button"
          disabled={!canExport || busy}
          onClick={() => void runExport("markdown")}
        >
          下载 Markdown 报告
        </button>
        <button
          type="button"
          data-testid="export-scenario-button"
          disabled={!canExport || busy}
          onClick={() => void runExport("scenario")}
        >
          下载原始场景 JSON
        </button>
        <button
          type="button"
          data-testid="verify-export-button"
          disabled={!canExport || busy}
          onClick={() => void verifyExport()}
        >
          验证导出哈希
        </button>
        <button
          type="button"
          data-testid="copy-summary-button"
          disabled={!analysis}
          onClick={() => void copySummary()}
        >
          复制摘要
        </button>
      </div>
      {message && (
        <p role="status" data-testid="export-message">
          {message}
        </p>
      )}
      {analysis && (
        <>
          <p>
            运行哈希：<code data-testid="run-hash">{analysis.run_hash}</code>
          </p>
          <label htmlFor="summary-text">可复制摘要（API 返回值原文）</label>
          <textarea
            id="summary-text"
            data-testid="summary-text"
            readOnly
            rows={14}
            value={buildSummary(analysis)}
          />
        </>
      )}
    </section>
  );
}
