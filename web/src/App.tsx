// T010 App — FrameShift interactive UI (PROJECT_BOOK §8).
//
// Structure (§8.1): status bar → input/declarations → hypothesis
// matrix → timeline compare → shortest witness → continuity diagnosis
// → export. Every number and fraction on screen comes from the local
// API (/api/health, /api/rates, /api/analyze, /api/export); the UI
// computes no timecode or frame values itself (§9.4).
//
// Keyboard: all controls are native buttons/selects/textareas (Tab to
// move, Enter/Space to activate); Ctrl+Enter in the JSON textarea runs
// the analysis. Status is never colour-only: every state has a text
// label. Narrow screens collapse to a single column and keep the
// timeline table as the text-equivalent view (§8.3).
import { useCallback, useEffect, useState } from "react";
import {
  analyzeEditList,
  ApiError,
  fetchHealth,
  fetchRates,
  validateEditList,
  type AnalysisResult,
  type HealthResponse,
  type RatesResponse,
  type ValidateResult,
} from "./api/client";
import { parseEditList, statusExplanation } from "./api/format";
import { PRESETS } from "./api/presets";
import { InputPanel } from "./components/InputPanel";
import { HypothesisMatrix } from "./components/HypothesisMatrix";
import { TimelineCompare } from "./components/TimelineCompare";
import { WitnessPanel } from "./components/WitnessPanel";
import { ContinuityPanel } from "./components/ContinuityPanel";
import { ExportPanel } from "./components/ExportPanel";

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [rates, setRates] = useState<RatesResponse | null>(null);
  const [bootError, setBootError] = useState("");
  const [jsonText, setJsonText] = useState(PRESETS[0].json);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [validation, setValidation] = useState<ValidateResult | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [witnessDetailSegment, setWitnessDetailSegment] = useState<
    string | null
  >(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [h, r] = await Promise.all([fetchHealth(), fetchRates()]);
        if (!cancelled) {
          setHealth(h);
          setRates(r);
        }
      } catch (cause) {
        if (!cancelled) {
          setBootError(
            cause instanceof ApiError
              ? `本地 API 不可用（${cause.code}）：${cause.message}`
              : `本地 API 不可用：${String(cause)}`,
          );
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const runAnalysis = useCallback(async () => {
    const parsed = parseEditList(jsonText);
    if (!parsed.ok) {
      setError(parsed.error);
      return;
    }
    setBusy(true);
    setError("");
    setValidation(null);
    try {
      const result = await analyzeEditList(parsed.doc);
      setAnalysis(result);
      const witnessA = result.shortest_witness?.hypothesis_a;
      setSelectedId(
        witnessA ?? result.valid_hypotheses[0]?.id ?? null,
      );
      setWitnessDetailSegment(
        result.shortest_witness?.segment_id ?? null,
      );
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? `分析失败（${cause.code}）：${cause.message}`
          : `分析失败：${String(cause)}`,
      );
    } finally {
      setBusy(false);
    }
  }, [jsonText]);

  const runValidation = useCallback(async () => {
    const parsed = parseEditList(jsonText);
    if (!parsed.ok) {
      setError(parsed.error);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await validateEditList(parsed.doc);
      setValidation(result);
      if (!result.valid) {
        setError(
          `校验未通过：状态 ${result.status}，错误码 ${result.error_code ?? "无"}。`,
        );
      }
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? `校验失败（${cause.code}）：${cause.message}`
          : `校验失败：${String(cause)}`,
      );
    } finally {
      setBusy(false);
    }
  }, [jsonText]);

  const assertionCount = (() => {
    const parsed = parseEditList(jsonText);
    if (!parsed.ok) return 0;
    const doc = parsed.doc as Record<string, unknown>;
    return Array.isArray(doc.continuity_assertions)
      ? doc.continuity_assertions.length
      : 0;
  })();

  return (
    <main>
      <header className="status-bar">
        <h1>FrameShift 帧界镜</h1>
        <p className="subtitle">
          AI 剪辑清单的帧级时间语义与漂移取证实验室（P017）
        </p>
        <dl className="status-list" data-testid="status-bar">
          <div>
            <dt>运行状态</dt>
            <dd data-testid="status-offline">
              {health
                ? health.offline
                  ? "离线（本地 loopback API，无外部请求）"
                  : "注意：API 报告非离线"
                : "正在连接本地 API…"}
            </dd>
          </div>
          <div>
            <dt>分析版本</dt>
            <dd>
              {health
                ? `规格 ${health.spec_version} · API ${health.api_version} · 分析 ${health.analysis_schema}`
                : "—"}
            </dd>
          </div>
          <div>
            <dt>当前结果状态</dt>
            <dd data-testid="status-result">
              {analysis ? analysis.status : "尚未分析"}
            </dd>
          </div>
          <div>
            <dt>用户价值状态</dt>
            <dd>USER_VALUE_NOT_MEASURED</dd>
          </div>
        </dl>
        {bootError && (
          <p className="error-text" role="alert" data-testid="boot-error">
            {bootError}
          </p>
        )}
      </header>

      {analysis && (
        <section
          className="status-banner"
          aria-label="分析结果状态"
          data-testid="status-banner"
        >
          <p>
            <strong>{analysis.status}</strong> ——{" "}
            {statusExplanation(analysis.status)}
          </p>
          <p>
            场景 {analysis.scenario_id} · {analysis.segment_count} 个剪辑段
            · 合法假设 {analysis.hypothesis_count} 个 · 运行哈希{" "}
            <code>{analysis.run_hash}</code>
          </p>
          {analysis.error_code && (
            <p>
              错误码 <code>{analysis.error_code}</code>
            </p>
          )}
        </section>
      )}

      {validation && (
        <section aria-label="校验结果" data-testid="validation-result">
          <p>
            校验结果：{validation.valid ? "有效" : "无效"} · 状态{" "}
            {validation.status} · 假设 {validation.hypothesis_count} 个 ·
            剪辑段 {validation.segment_count} 个
            {validation.warnings.length > 0 &&
              ` · 警告：${validation.warnings.join("；")}`}
          </p>
        </section>
      )}

      {error && (
        <p className="error-text" role="alert" data-testid="error-message">
          {error}
        </p>
      )}

      <div className="layout">
        <InputPanel
          jsonText={jsonText}
          onJsonTextChange={(text) => {
            setJsonText(text);
            setError("");
          }}
          rates={rates}
          busy={busy}
          onAnalyze={() => void runAnalysis()}
          onValidate={() => void runValidation()}
        />
        <div className="results">
          <HypothesisMatrix
            analysis={analysis}
            rates={rates}
            selectedId={selectedId}
            onSelect={setSelectedId}
          />
          <TimelineCompare
            analysis={analysis}
            rates={rates}
            selectedId={selectedId}
            witnessSegmentId={analysis?.shortest_witness?.segment_id ?? null}
            onWitnessSegmentClick={(segmentId) => {
              setWitnessDetailSegment(segmentId);
              document
                .getElementById("witness-heading")
                ?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
          />
          <WitnessPanel
            analysis={analysis}
            rates={rates}
            detailSegmentId={witnessDetailSegment}
          />
          <ContinuityPanel
            analysis={analysis}
            assertionCount={assertionCount}
          />
          <ExportPanel analysis={analysis} jsonText={jsonText} />
        </div>
      </div>

      <footer>
        <p>
          本地离线运行：只调用 127.0.0.1 本地 API，不访问网络，不读取视频文件，不调用模型。59.94
          采用 SMPTE ST 12-1 frame-pair 模式（一个标签对应两个画面帧）。
        </p>
      </footer>
    </main>
  );
}
