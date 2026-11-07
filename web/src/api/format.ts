// T010 pure display helpers (PROJECT_BOOK §8.2 / §8.3), extended by T011
// with the JSON file-import check and export filenames.
//
// These functions only FORMAT values the API already returned. They do
// no timecode parsing, no frame arithmetic and no float conversion:
// exact fractions are carried as opaque strings and rendered verbatim,
// integer frame counts are rendered with String(n). Nothing here may
// round, floor, or reinterpret an API value.

import type {
  AnalysisResult,
  AnalysisStatus,
  RatesResponse,
  ShortestWitness,
} from "./client";

/** Frozen input schema (IMPLEMENTATION_PLAN §7.1). */
export const EDIT_LIST_SCHEMA = "frameshift.edit-list/v1";

/** Frozen output schema (IMPLEMENTATION_PLAN §7.1). */
export const ANALYSIS_SCHEMA = "frameshift.analysis/v1";

/** Largest import text accepted by the file import (1 MiB — the same
 *  bound as frameshift.api.MAX_BODY_BYTES for the HTTP body). */
export const MAX_IMPORT_BYTES = 1_000_000;

/** Render an exact fraction string verbatim — never parse, never round. */
export function fractionLabel(value: string): string {
  return value;
}

/** Display name for a rate id, taken from the /api/rates response. */
export function rateDisplay(
  rateId: string,
  rates?: RatesResponse | null,
): string {
  const profile = rates?.rates.find((r) => r.rate_id === rateId);
  if (profile) return `${profile.display_name}（${profile.picture_rate}）`;
  return rateId;
}

/** One-line label for a hypothesis id, e.g. "23.976（24000/1001）| NDF | 半开". */
export function hypothesisLabel(
  id: string,
  rates?: RatesResponse | null,
): string {
  const [rate, mode, endpoint] = id.split("|");
  const endpointText =
    endpoint === "CLOSED"
      ? "闭区间"
      : endpoint === "HALF_OPEN"
        ? "半开"
        : (endpoint ?? "?");
  return `${rateDisplay(rate ?? id, rates)} | ${mode ?? "?"} | ${endpointText}`;
}

export function statusExplanation(status: AnalysisStatus): string {
  switch (status) {
    case "AMBIGUOUS":
      return "仍有多个合法解释，且它们给出的帧位置或时间线边界不同。FrameShift 不猜测、不推荐“最可能”的一个，也不自动修复输入。";
    case "UNAMBIGUOUS_WITHIN_MODEL":
      return "在当前有限假设模型内全部合法解释的结果相同。仅表示模型内一致，不表示素材本身已被验证。";
    case "NO_VALID_HYPOTHESIS":
      return "声明互相矛盾，没有合法假设。输入未被擅自修正，请检查声明组合。";
    case "INVALID_INPUT":
      return "输入无效（schema、时间码、区间或断言有问题）。请修正输入后重新分析。";
    case "BOUNDED_INCOMPLETE":
      return "输入超出有界范围（例如超过 500 个剪辑段），分析不完整，未假装完整。";
    default:
      return `未知状态：${status}`;
  }
}

export function continuityExplanation(
  classification: string,
  missing?: number | null,
): string {
  switch (classification) {
    case "CONTIGUOUS":
      return "实际画面帧差等于预期步长，且没有 Drop-frame 标签跳跃：连续。";
    case "LABEL_SKIP_ONLY":
      return "只有时间码标签跳过，实际画面帧差等于预期步长：不是真实丢帧。Drop-frame 只跳过标签，不删除画面帧。";
    case "ACTUAL_FRAME_GAP":
      // ADR-T013-R01: §5.7 修订后，实际步长为正且不等于预期步长即判 GAP。
      // missing > 0 为真实帧缺失；missing < 0 为短缺（实际经过的画面帧
      // 比断言少），不是真实帧缺失。missing 未提供时用不分正负的通用表述。
      if (typeof missing === "number" && missing > 0) {
        return "实际画面帧差大于预期步长：真实帧缺失，缺失帧数见 missing_picture_frames。";
      }
      if (typeof missing === "number" && missing < 0) {
        return `实际画面帧差小于预期步长：实际经过的画面帧比断言少 ${-missing} 帧（短缺，missing_picture_frames 为负值），不是真实帧缺失，也不是标签跳过。`;
      }
      return "实际画面帧差为正且不等于预期步长：大于预期步长时为真实帧缺失，小于预期步长时为短缺（实际经过的画面帧比断言少），缺失/短缺帧数见 missing_picture_frames。";
    case "DUPLICATE_OR_REVERSED":
      return "实际画面帧差小于或等于 0：重复或倒退的标签。";
    case "RESOLUTION_INSUFFICIENT":
      return "声明的预期步长无法由 59.94 frame-pair 时间码分辨率表达（一个标签对应两个画面帧）。";
    case "NOT_ASSERTED":
      return "没有提供连续性断言，因此不作真实帧缺失判断。单凭两段剪辑的 in/out 时间码不能推断中间帧是否丢失。";
    default:
      return `未知分类：${classification}`;
  }
}

export function errorCodeExplanation(code: string | null): string {
  if (!code) return "";
  const known: Record<string, string> = {
    DECLARATION_CONFLICT:
      "声明互相矛盾（例如 23.976 配 DF，或 25 配 DF），没有合法假设。",
    UNSUPPORTED_59_94_FULL_FRAME_PROFILE:
      "输入试图用 00–59 的逐画面帧标签表示 59.94，MVP 只支持 SMPTE ST 12-1 frame-pair 模式（一个标签对应两个画面帧），不猜测其 vendor 语义。",
    PAIR_RESOLUTION_LIMIT:
      "奇数画面帧边界不能由 frame-pair 时间码地址表达。",
    OFF_GRID:
      "累计边界不是整数目标帧，精确分数已原样输出，未四舍五入。",
    SEPARATOR_STYLE_MISMATCH:
      "分隔符（; / :）与声明的 DF/NDF 模式不一致，仅为语法提示警告。",
    SEGMENT_LIMIT_EXCEEDED: "剪辑段超过 500 上限。",
    INVALID_DF_LABEL: "Drop-frame 模式下该标签被跳过，是非法标签。",
    INVALID_TIMECODE: "时间码无效。",
    TARGET_RATE_REQUIRED: "目标时间线帧率必须由用户显式指定，不得猜测。",
  };
  return known[code] ?? `错误码：${code}`;
}

/** Parse pasted JSON without touching its semantics. */
export function parseEditList(
  text: string,
): { ok: true; doc: unknown } | { ok: false; error: string } {
  try {
    return { ok: true, doc: JSON.parse(text) as unknown };
  } catch (cause) {
    return {
      ok: false,
      error: `JSON 解析失败：${cause instanceof Error ? cause.message : String(cause)}`,
    };
  }
}

/**
 * Validate the text of a user-chosen JSON file for import (T011).
 *
 * Pure structural check only: size bound, JSON parse, JSON object,
 * and the frozen `frameshift.edit-list/v1` schema. A well-formed
 * edit list is accepted even if the analysis will later reject it
 * (bad timecode, conflicting declarations) — import never rewrites
 * the document; validity is the job of /api/validate and
 * /api/analyze. The caller loads the returned `doc` into the
 * textarea on success and shows `message` / `error` either way.
 */
export function importEditListText(
  text: string,
  fileName: string,
): { ok: true; doc: unknown; message: string } | { ok: false; error: string } {
  if (new TextEncoder().encode(text).length > MAX_IMPORT_BYTES) {
    return {
      ok: false,
      error: `导入失败：文件过大（超过 1 MiB），请拆分后再导入。`,
    };
  }
  const parsed = parseEditList(text);
  if (!parsed.ok) {
    return { ok: false, error: `导入失败：${parsed.error}` };
  }
  const doc = parsed.doc;
  if (doc === null || typeof doc !== "object" || Array.isArray(doc)) {
    return { ok: false, error: "导入失败：文件内容不是一个 JSON 对象。" };
  }
  const record = doc as Record<string, unknown>;
  if (record.schema !== EDIT_LIST_SCHEMA) {
    return {
      ok: false,
      error:
        `导入失败：不是 ${EDIT_LIST_SCHEMA} 剪辑清单` +
        `（schema：${typeof record.schema === "string" ? record.schema : "(缺失)"}）。`,
    };
  }
  const id = typeof record.id === "string" ? record.id : "(未命名)";
  const segments = Array.isArray(record.segments) ? record.segments.length : 0;
  return {
    ok: true,
    doc,
    message: `已导入 ${fileName}（场景 ${id}，${segments} 个剪辑段）。`,
  };
}

export type ExportKind = "analysis" | "report" | "scenario";

/** Deterministic download filename for an export (T011). */
export function exportFilename(
  scenarioId: string | undefined,
  kind: ExportKind,
): string {
  const raw = scenarioId && scenarioId.length > 0 ? scenarioId : "frameshift";
  // Only path separators and characters illegal in filenames are
  // replaced; Chinese scenario ids are kept as-is.
  const base = raw.replace(/[/\\?%*:|"<>]/g, "-");
  if (kind === "analysis") return `${base}.analysis.json`;
  if (kind === "report") return `${base}.report.md`;
  return `${base}.scenario.json`;
}

export type DeclarationKey =
  | "source_rate_hint"
  | "timecode_mode_hint"
  | "interval_convention_hint"
  | "target_timeline_rate";

/**
 * Return a copy of an edit-list document with one declaration changed.
 * Pure structural edit of the JSON the user supplied; no frame math.
 */
export function applyDeclaration(
  doc: unknown,
  key: DeclarationKey,
  value: string,
): Record<string, unknown> {
  const base =
    doc !== null && typeof doc === "object" && !Array.isArray(doc)
      ? (doc as Record<string, unknown>)
      : {};
  const declarations =
    base.declarations !== null &&
    typeof base.declarations === "object" &&
    !Array.isArray(base.declarations)
      ? { ...(base.declarations as Record<string, unknown>) }
      : {};
  declarations[key] = value;
  return { ...base, declarations };
}

export function readDeclaration(
  doc: unknown,
  key: DeclarationKey,
): string | undefined {
  if (doc === null || typeof doc !== "object" || Array.isArray(doc)) {
    return undefined;
  }
  const declarations = (doc as Record<string, unknown>).declarations;
  if (
    declarations === null ||
    typeof declarations !== "object" ||
    Array.isArray(declarations)
  ) {
    return undefined;
  }
  const value = (declarations as Record<string, unknown>)[key];
  return typeof value === "string" ? value : undefined;
}

/** Plain-text summary of the shortest witness (API values, verbatim). */
export function witnessSummaryText(w: ShortestWitness): string {
  const lines = [
    `最短漂移见证：前 ${w.prefix_segment_count} 个剪辑段，首个不同边界在剪辑 ${w.segment_id}。`,
    `假设 A：${w.hypothesis_a}，累计目标帧 ${w.timeline_boundary_a}`,
    `假设 B：${w.hypothesis_b}，累计目标帧 ${w.timeline_boundary_b}`,
    `差值（目标帧，精确分数）：${w.delta_target_frames}`,
  ];
  if (w.subframe_boundary_divergence) {
    lines.push(
      "亚帧边界分歧（SUBFRAME_BOUNDARY_DIVERGENCE）：两侧只在亚帧位置不同，向下取整后落在同一画面帧，未伪造整数帧号。",
    );
  } else if (w.first_different_picture_frame !== null) {
    lines.push(`首个不同画面帧：${w.first_different_picture_frame}`);
  }
  return lines.join("\n");
}

/** Copyable plain-text summary of a whole analysis (API values only). */
export function buildSummary(analysis: AnalysisResult): string {
  const lines = [
    `FrameShift 分析摘要（${analysis.scenario_id}）`,
    `状态：${analysis.status} —— ${statusExplanation(analysis.status)}`,
    `合法假设：${analysis.hypothesis_count} 个`,
    ...analysis.valid_hypotheses.map((h) => `  - ${h.id}`),
  ];
  if (analysis.excluded_hypotheses.length > 0) {
    lines.push("被剔除的假设：");
    for (const item of analysis.excluded_hypotheses) {
      lines.push(`  - ${item.hypothesis_id}（${item.error_code}）`);
    }
  }
  if (analysis.shortest_witness) {
    lines.push(witnessSummaryText(analysis.shortest_witness));
  } else {
    lines.push("最短漂移见证：无（全部合法解释在当前模型内结果一致）。");
  }
  if (analysis.continuity_findings.length > 0) {
    lines.push("连续性诊断：");
    for (const f of analysis.continuity_findings) {
      lines.push(
        `  - ${f.id}（${f.hypothesis_id}）：${f.classification}，实际步长 ${f.actual_picture_frame_step}，预期步长 ${f.expected_picture_frame_step}，缺失 ${f.missing_picture_frames} 帧`,
      );
    }
  } else {
    lines.push("连续性诊断：无断言（NOT_ASSERTED），不作真实帧缺失判断。");
  }
  if (analysis.warnings.length > 0) {
    lines.push(`警告：${analysis.warnings.join("；")}`);
  }
  lines.push(`运行哈希：${analysis.run_hash}`);
  lines.push(`用户价值状态：${analysis.user_value_status}`);
  return lines.join("\n");
}
