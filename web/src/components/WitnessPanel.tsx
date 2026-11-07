// T010 WitnessPanel — the shortest drift witness (§8.1 step 5, §5.6).
//
// Left/right comparison of the two hypotheses, the shortest prefix,
// both exact cumulative boundaries, the exact delta, and the first
// different picture frame — all verbatim API values. Clicking the
// witness segment (in TimelineCompare) scrolls here and shows both
// sides' per-segment exact fractions for that segment.
import type { AnalysisResult, RatesResponse } from "../api/client";
import { hypothesisLabel, witnessSummaryText } from "../api/format";

interface WitnessPanelProps {
  analysis: AnalysisResult | null;
  rates: RatesResponse | null;
  detailSegmentId: string | null;
}

export function WitnessPanel({
  analysis,
  rates,
  detailSegmentId,
}: WitnessPanelProps) {
  const witness = analysis?.shortest_witness ?? null;

  return (
    <section aria-labelledby="witness-heading" className="panel">
      <h2 id="witness-heading">4 · 最短漂移见证</h2>
      {!analysis && <p className="hint">尚未分析。</p>}
      {analysis && !witness && (
        <p data-testid="witness-none">
          无最短漂移见证：全部合法解释在当前模型内结果一致（或只有一个合法假设），没有分叉边界。
          {analysis.status === "UNAMBIGUOUS_WITHIN_MODEL" &&
            "这仅表示模型内一致，不表示素材本身已被验证。"}
        </p>
      )}
      {analysis && witness && (
        <div data-testid="witness-panel">
          <p>{witnessSummaryText(witness)}</p>
          <div className="witness-compare">
            <div className="witness-side">
              <h3>假设 A</h3>
              <p>
                <code>{witness.hypothesis_a}</code>
              </p>
              <p>{hypothesisLabel(witness.hypothesis_a, rates)}</p>
              <p>
                累计目标边界（精确分数）：{" "}
                <code data-testid="witness-boundary-a">
                  {witness.timeline_boundary_a}
                </code>
              </p>
            </div>
            <div className="witness-side">
              <h3>假设 B</h3>
              <p>
                <code>{witness.hypothesis_b}</code>
              </p>
              <p>{hypothesisLabel(witness.hypothesis_b, rates)}</p>
              <p>
                累计目标边界（精确分数）：{" "}
                <code data-testid="witness-boundary-b">
                  {witness.timeline_boundary_b}
                </code>
              </p>
            </div>
          </div>
          <dl>
            <div>
              <dt>最短前缀</dt>
              <dd data-testid="witness-prefix">
                前 {witness.prefix_segment_count} 个剪辑段
              </dd>
            </div>
            <div>
              <dt>首个不同边界的剪辑段</dt>
              <dd data-testid="witness-segment">{witness.segment_id}</dd>
            </div>
            <div>
              <dt>差值（目标帧，精确分数）</dt>
              <dd>
                <code data-testid="witness-delta">
                  {witness.delta_target_frames}
                </code>
              </dd>
            </div>
            <div>
              <dt>首个不同画面帧</dt>
              <dd data-testid="witness-first-frame">
                {witness.subframe_boundary_divergence
                  ? "亚帧边界分歧（SUBFRAME_BOUNDARY_DIVERGENCE）：两侧只在亚帧位置不同，向下取整后落在同一画面帧，未伪造整数帧号。"
                  : witness.first_different_picture_frame !== null
                    ? String(witness.first_different_picture_frame)
                    : "无（未报告整数帧号）"}
              </dd>
            </div>
          </dl>

          {detailSegmentId && (
            <div data-testid="witness-segment-detail">
              <h3>见证段 {detailSegmentId} 的两种解释（精确分数）</h3>
              <table>
                <caption>
                  点击时间线中的见证段后显示：两种假设下该段的源帧与累计目标边界。
                </caption>
                <thead>
                  <tr>
                    <th scope="col">假设</th>
                    <th scope="col">源入点画面帧</th>
                    <th scope="col">源出点画面帧</th>
                    <th scope="col">画面帧数</th>
                    <th scope="col">时长（秒，精确分数）</th>
                    <th scope="col">累计目标边界（精确分数）</th>
                  </tr>
                </thead>
                <tbody>
                  {([witness.hypothesis_a, witness.hypothesis_b] as const).map(
                    (hypId) => {
                      const seg = analysis.results[hypId]?.segments.find(
                        (s) => s.id === detailSegmentId,
                      );
                      if (!seg) {
                        return (
                          <tr key={hypId}>
                            <th scope="row">
                              <code>{hypId}</code>
                            </th>
                            <td colSpan={5}>该假设下无此段结果。</td>
                          </tr>
                        );
                      }
                      return (
                        <tr key={hypId}>
                          <th scope="row">
                            <code>{hypId}</code>
                          </th>
                          <td>{seg.source_in_picture_frame}</td>
                          <td>{seg.source_out_picture_frame}</td>
                          <td>{seg.picture_frames}</td>
                          <td>
                            <code>{seg.duration_seconds}</code>
                          </td>
                          <td>
                            <code>{seg.cumulative_target_boundary}</code>
                          </td>
                        </tr>
                      );
                    },
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
