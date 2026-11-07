// T010 TimelineCompare — the main timeline (§8.1 step 4).
//
// Shows, for the selected hypothesis, every segment's source picture
// frame range, picture frame count, exact duration (fraction string)
// and cumulative target boundary (exact fraction string) — all taken
// verbatim from the API result. OFF_GRID boundaries are flagged in
// words, never rounded.
//
// The segment strip above the table uses equal-width blocks (one per
// segment, flex layout): it marks segment order and the witness segment,
// it is NOT a duration-proportional scale — proportional widths would
// require dividing exact fractions, i.e. re-computing frame math in the
// UI, which §9.4 forbids. The table below it is the authoritative,
// text-equivalent view and is what narrow screens keep (§8.3).
import type { AnalysisResult, RatesResponse } from "../api/client";
import { hypothesisLabel } from "../api/format";

interface TimelineCompareProps {
  analysis: AnalysisResult | null;
  rates: RatesResponse | null;
  selectedId: string | null;
  witnessSegmentId: string | null;
  onWitnessSegmentClick: (segmentId: string) => void;
}

export function TimelineCompare({
  analysis,
  rates,
  selectedId,
  witnessSegmentId,
  onWitnessSegmentClick,
}: TimelineCompareProps) {
  const result = analysis && selectedId ? analysis.results[selectedId] : null;

  return (
    <section aria-labelledby="timeline-heading" className="panel">
      <h2 id="timeline-heading">3 · 时间线对照</h2>
      {!analysis && <p className="hint">尚未分析。</p>}
      {analysis && !result && (
        <p className="hint">所选假设无结果（可能已被剔除）。</p>
      )}
      {analysis && result && selectedId && (
        <>
          <p data-testid="timeline-hypothesis">
            当前假设：<strong>{hypothesisLabel(selectedId, rates)}</strong>
          </p>
          <div
            className="segment-strip"
            role="list"
            aria-label="剪辑段顺序（等宽示意条，不按时长比例绘制）"
          >
            {result.segments.map((seg) => (
              <div
                key={seg.id}
                role="listitem"
                className={
                  seg.id === witnessSegmentId
                    ? "segment-block witness-segment"
                    : "segment-block"
                }
              >
                <span>{seg.id}</span>
                <span>{seg.picture_frames} 帧</span>
                {seg.id === witnessSegmentId && (
                  <span>← 最短见证段</span>
                )}
              </div>
            ))}
          </div>
          <p className="hint">
            上方示意条为等宽分段，不按时长比例绘制；精确数值以文下表为准。
          </p>
          <div className="table-wrap">
            <table data-testid="timeline-table">
              <caption>
                逐剪辑区段（选中假设）。时长与累计边界均为精确分数原文，未四舍五入。
              </caption>
              <thead>
                <tr>
                  <th scope="col">剪辑段</th>
                  <th scope="col">源入点画面帧</th>
                  <th scope="col">源出点画面帧</th>
                  <th scope="col">画面帧数</th>
                  <th scope="col">时长（秒，精确分数）</th>
                  <th scope="col">累计目标边界（目标帧，精确分数）</th>
                  <th scope="col">网格</th>
                </tr>
              </thead>
              <tbody>
                {result.segments.map((seg) => (
                  <tr
                    key={seg.id}
                    className={
                      seg.id === witnessSegmentId ? "witness-row" : ""
                    }
                  >
                    <th scope="row">
                      {seg.id === witnessSegmentId ? (
                        <button
                          type="button"
                          data-testid={`witness-segment-${seg.id}`}
                          onClick={() => onWitnessSegmentClick(seg.id)}
                          title="点击查看此段在两种解释下的精确分数"
                        >
                          {seg.id}（见证段，点击查看对照）
                        </button>
                      ) : (
                        seg.id
                      )}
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
                    <td>
                      {seg.off_grid ? (
                        <span>
                          OFF_GRID：不是整数目标帧，未四舍五入
                        </span>
                      ) : (
                        "在网格上"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">合计</th>
                  <td colSpan={2}>—</td>
                  <td>{result.total_picture_frames}</td>
                  <td>
                    <code>{result.total_duration_seconds}</code>
                  </td>
                  <td>
                    <code>{result.final_target_boundary}</code>
                  </td>
                  <td>—</td>
                </tr>
              </tfoot>
            </table>
          </div>
          <div>
            <h3>各假设的最终目标边界（精确分数）</h3>
            <ul>
              {analysis.valid_hypotheses.map((h) => {
                const r = analysis.results[h.id];
                return r ? (
                  <li key={h.id}>
                    <code>{h.id}</code>：最终目标边界{" "}
                    <code>{r.final_target_boundary}</code>
                    {h.id === selectedId ? "（当前选中）" : ""}
                  </li>
                ) : null;
              })}
            </ul>
          </div>
        </>
      )}
    </section>
  );
}
