// T010 HypothesisMatrix — the enumerated legal hypotheses (§8.1 step 3).
//
// All rows come from the API: valid_hypotheses (surviving candidates),
// excluded_hypotheses (candidates dropped with an error code), and the
// 7 legal rate/mode combinations from /api/rates. Illegal combinations
// are never silently rewritten to NDF — they are shown with their reason.
// Clicking a hypothesis highlights its timeline boundaries (§8.2).
import type { AnalysisResult, RatesResponse } from "../api/client";
import { errorCodeExplanation, hypothesisLabel } from "../api/format";

interface HypothesisMatrixProps {
  analysis: AnalysisResult | null;
  rates: RatesResponse | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function HypothesisMatrix({
  analysis,
  rates,
  selectedId,
  onSelect,
}: HypothesisMatrixProps) {
  return (
    <section aria-labelledby="matrix-heading" className="panel">
      <h2 id="matrix-heading">2 · 假设矩阵</h2>
      {!analysis && (
        <p className="hint">
          尚未分析。载入预设场景并按「分析」，此处列出全部合法解释。
        </p>
      )}
      {analysis && (
        <>
          <p data-testid="hypothesis-count">
            合法假设：<strong>{analysis.hypothesis_count} 个</strong>
            {analysis.hypothesis_count > 1 &&
              " —— 数量多不代表“最可能”的那个是对的。"}
          </p>
          <ul className="hypothesis-list">
            {analysis.valid_hypotheses.map((h) => {
              const result = analysis.results[h.id];
              const isSelected = h.id === selectedId;
              return (
                <li key={h.id}>
                  <button
                    type="button"
                    data-testid={`hypothesis-${h.id}`}
                    className={isSelected ? "selected" : ""}
                    aria-pressed={isSelected}
                    onClick={() => onSelect(h.id)}
                  >
                    <span className="hypothesis-id">
                      {hypothesisLabel(h.id, rates)}
                    </span>
                    <span className="hypothesis-meta">
                      帧率 {h.rate} · 制式 {h.mode} · 端点 {h.endpoint}
                    </span>
                    {result && (
                      <span className="hypothesis-meta">
                        总画面帧 {result.total_picture_frames} · 总时长{" "}
                        {result.total_duration_seconds} 秒 · 最终目标边界{" "}
                        {result.final_target_boundary}
                      </span>
                    )}
                    <span className="hypothesis-meta">
                      {isSelected ? "已选中：下方时间线高亮此假设" : "点击查看此假设的时间线"}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>

          {analysis.excluded_hypotheses.length > 0 && (
            <div>
              <h3>被剔除的假设（未被静默改写）</h3>
              <ul>
                {analysis.excluded_hypotheses.map((item) => (
                  <li key={item.hypothesis_id}>
                    <code>{item.hypothesis_id}</code> ——{" "}
                    {item.error_code}：
                    {errorCodeExplanation(item.error_code)}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div>
            <h3>合法的速率 / 制式组合（/api/rates）</h3>
            <p className="hint">
              23.976、24、25 没有 Drop-frame 计数模式（SMPTE ST 12-1
              §7.2 / §6.2）；29.97 与 59.94 各有 DF / NDF。非法组合不会被改写为
              NDF。
            </p>
            <ul className="legal-list">
              {(rates?.legal_combinations ?? []).map((c) => (
                <li key={`${c.rate}|${c.mode}`}>
                  <code>
                    {c.rate} | {c.mode}
                  </code>
                </li>
              ))}
            </ul>
          </div>

          {analysis.warnings.length > 0 && (
            <div role="note">
              <h3>警告</h3>
              <ul>
                {analysis.warnings.map((w) => (
                  <li key={w}>
                    <code>{w}</code>
                    {w === "SEPARATOR_STYLE_MISMATCH"
                      ? "：分隔符（; / :）与声明的 DF/NDF 模式不一致，仅为语法提示。"
                      : ""}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </section>
  );
}
