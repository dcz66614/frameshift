// T010 ContinuityPanel — continuity diagnosis (§8.1 step 6, §5.7).
//
// Classification only ever comes from an explicit continuity_assertion
// in the input: the API returns one finding per (assertion, hypothesis).
// With no assertion the panel says NOT_ASSERTED in words and makes no
// claim about missing frames. PAIR_RESOLUTION_LIMIT / OFF_GRID /
// NOT_ASSERTED are all explained in text, never colour alone.
import type { AnalysisResult } from "../api/client";
import { continuityExplanation } from "../api/format";

interface ContinuityPanelProps {
  analysis: AnalysisResult | null;
  assertionCount: number;
}

export function ContinuityPanel({
  analysis,
  assertionCount,
}: ContinuityPanelProps) {
  return (
    <section aria-labelledby="continuity-heading" className="panel">
      <h2 id="continuity-heading">5 · 连续性诊断</h2>
      {!analysis && <p className="hint">尚未分析。</p>}
      {analysis && analysis.continuity_findings.length === 0 && (
        <p data-testid="continuity-none">
          {assertionCount === 0
            ? "NOT_ASSERTED：没有提供连续性断言，因此不作真实帧缺失判断。单凭两段剪辑的 in/out 时间码不能推断中间帧是否丢失。"
            : "本次输入提供了连续性断言，但 API 未返回任何分类结果（例如输入无效或假设被全部剔除）。"}
        </p>
      )}
      {analysis && analysis.continuity_findings.length > 0 && (
        <div className="table-wrap">
          <table data-testid="continuity-table" className="continuity-table">
            <caption>
              每条连续性断言在每个合法假设下的分类。Drop-frame
              标签跳跃不是真实丢帧。
            </caption>
            <thead>
              <tr>
                <th scope="col">断言</th>
                <th scope="col">假设</th>
                <th scope="col">分类</th>
                <th scope="col">实际步长（画面帧）</th>
                <th scope="col">预期步长（画面帧）</th>
                <th scope="col">缺失画面帧</th>
                <th scope="col">跳过的标签数</th>
                <th scope="col">含义</th>
              </tr>
            </thead>
            <tbody>
              {analysis.continuity_findings.map((f) => (
                <tr key={`${f.id}|${f.hypothesis_id}`}>
                  <th scope="row">{f.id}</th>
                  <td>
                    <code>{f.hypothesis_id}</code>
                  </td>
                  <td>
                    <strong data-testid={`continuity-${f.id}`}>
                      {f.classification}
                    </strong>
                  </td>
                  <td>{f.actual_picture_frame_step}</td>
                  <td>{f.expected_picture_frame_step}</td>
                  <td>{f.missing_picture_frames}</td>
                  <td>{f.label_skip_labels}</td>
                  <td>
                    {continuityExplanation(
                      f.classification,
                      f.missing_picture_frames,
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {analysis && (
        <p className="hint">
          分类规则（项目书 §5.7，经 ADR-T013-R01 修订）：CONTIGUOUS 为连续；LABEL_SKIP_ONLY
          为仅标签跳跃；ACTUAL_FRAME_GAP 为实际步长为正且不等于预期步长（大于时为真实帧缺失，小于时为短缺）；DUPLICATE_OR_REVERSED
          为重复或倒退；RESOLUTION_INSUFFICIENT 表示 59.94 frame-pair
          分辨率不足以表达该步长。
        </p>
      )}
    </section>
  );
}
