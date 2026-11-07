// FrameShift (P017) — T003 independent Reference Oracle (TypeScript / BigInt).
//
// Implemented ONLY from PROJECT_BOOK.md v1.0.0 §4–§7 (the frozen textual
// contract) in a fresh session. It does not import Python code, does not
// reuse the Python engine's intermediate values, and does not call the
// Python engine. The two implementations share only the input fixtures
// and the frozen mathematics.
//
// Conventions (frozen by this module, documented in evidence/s0/oracle-report.md):
// - Rate ids are the exact fraction strings "24000/1001" | "24/1" | "25/1"
//   | "30000/1001" | "60000/1001".
// - Hypothesis id: "<rate>|<mode>|<endpoint>", sorted lexicographically.
// - Exact values serialise as canonical "numerator/denominator" strings
//   (integers included, e.g. "86400/1"); never as JSON numbers, never rounded.
// - Error codes: INVALID_DF_LABEL, INVALID_TIMECODE, INVALID_INTERVAL,
//   DECLARATION_CONFLICT, UNSUPPORTED_59_94_FULL_FRAME_PROFILE,
//   SEGMENT_LIMIT_EXCEEDED, TARGET_RATE_REQUIRED.

import { Rational, canonicalJson } from "./rational.js";

export { canonicalJson };

export type RateId = "24000/1001" | "24/1" | "25/1" | "30000/1001" | "60000/1001";
export type TimecodeMode = "NDF" | "DF" | "UNKNOWN";
export type EndpointConvention = "CLOSED" | "HALF_OPEN" | "UNKNOWN";
export type AnalysisStatus =
  | "AMBIGUOUS"
  | "UNAMBIGUOUS_WITHIN_MODEL"
  | "NO_VALID_HYPOTHESIS"
  | "INVALID_INPUT"
  | "BOUNDED_INCOMPLETE";
export type ContinuityStatus =
  | "CONTIGUOUS"
  | "LABEL_SKIP_ONLY"
  | "ACTUAL_FRAME_GAP"
  | "DUPLICATE_OR_REVERSED"
  | "RESOLUTION_INSUFFICIENT"
  | "NOT_ASSERTED";

export const RATE_IDS: RateId[] = ["24000/1001", "24/1", "25/1", "30000/1001", "60000/1001"];
export const MAX_SEGMENTS = 500;
export const MAX_HYPOTHESES = 14;

export interface RateProfile {
  rateId: RateId;
  pictureRate: Rational; // exact picture rate, e.g. 24000/1001
  nominalLabelRate: number;
  picturesPerLabel: number;
  dropCount: number; // labels skipped per non-ten-minute boundary (DF only)
  allowedModes: ("NDF" | "DF")[];
}

// PROJECT_BOOK §4.1 / §5.1 — the five exact profiles.
export const PROFILES: Record<RateId, RateProfile> = {
  "24000/1001": {
    rateId: "24000/1001",
    pictureRate: new Rational(24000n, 1001n),
    nominalLabelRate: 24,
    picturesPerLabel: 1,
    dropCount: 0,
    allowedModes: ["NDF"],
  },
  "24/1": {
    rateId: "24/1",
    pictureRate: new Rational(24n, 1n),
    nominalLabelRate: 24,
    picturesPerLabel: 1,
    dropCount: 0,
    allowedModes: ["NDF"],
  },
  "25/1": {
    rateId: "25/1",
    pictureRate: new Rational(25n, 1n),
    nominalLabelRate: 25,
    picturesPerLabel: 1,
    dropCount: 0,
    allowedModes: ["NDF"],
  },
  "30000/1001": {
    rateId: "30000/1001",
    pictureRate: new Rational(30000n, 1001n),
    nominalLabelRate: 30,
    picturesPerLabel: 1,
    dropCount: 2,
    allowedModes: ["NDF", "DF"],
  },
  "60000/1001": {
    rateId: "60000/1001",
    pictureRate: new Rational(60000n, 1001n),
    nominalLabelRate: 30, // ST 12-1 frame-pair time address: 30 pair labels/s
    picturesPerLabel: 2,
    dropCount: 2, // pair labels skipped per boundary (= 4 picture frames)
    allowedModes: ["NDF", "DF"],
  },
};

/** The seven legal rate/mode combinations (§4.3). */
export function legalCombinations(): Array<{ rate: RateId; mode: "NDF" | "DF" }> {
  const out: Array<{ rate: RateId; mode: "NDF" | "DF" }> = [];
  for (const rate of RATE_IDS) {
    for (const mode of PROFILES[rate].allowedModes) out.push({ rate, mode });
  }
  return out;
}

export function isLegalCombination(rate: RateId, mode: string): boolean {
  return PROFILES[rate]?.allowedModes.includes(mode as "NDF" | "DF") ?? false;
}

export class OracleError extends Error {
  readonly code: string;
  constructor(code: string, message: string) {
    super(message);
    this.name = "OracleError";
    this.code = code;
  }
}

export interface ParsedTimecode {
  hours: number;
  minutes: number;
  seconds: number;
  frames: number;
  separator: string; // ":" or ";"
  rateId: RateId;
  mode: "NDF" | "DF";
  nominalLabelOrdinal: number;
  labelIndex: number;
  pictureFrameIndex: number;
}

function parseFields(text: string): { hh: number; mm: number; ss: number; ff: number; sep: string } {
  const m = /^(\d{2}):(\d{2}):(\d{2})([:;])(\d{2})$/.exec(text);
  if (!m) throw new OracleError("INVALID_TIMECODE", `timecode label '${text}' is not HH:MM:SS(:|;)FF`);
  return { hh: Number(m[1]), mm: Number(m[2]), ss: Number(m[3]), ff: Number(m[5]), sep: m[4] };
}

/** §5.3: in DF, at a non-ten-minute boundary with SS=00 the first drop_count labels do not exist. */
export function isSkippedDfLabel(minutes: number, seconds: number, frames: number, dropCount: number): boolean {
  return minutes % 10 !== 0 && seconds === 0 && frames < dropCount;
}

/** §5.2 DF skipped-label count. */
function dfSkippedLabels(totalMinutes: number, dropCount: number): number {
  return dropCount * (totalMinutes - Math.floor(totalMinutes / 10));
}

/**
 * §5.2: label text -> integer picture frame index, using integers only.
 * 59.94 full-frame vendor labels (FF 30–59) are rejected with
 * UNSUPPORTED_59_94_FULL_FRAME_PROFILE (§4.2); they are never silently
 * reinterpreted as frame-pair labels.
 */
export function parseTimecode(text: string, rateId: RateId, mode: "NDF" | "DF"): ParsedTimecode {
  const profile = PROFILES[rateId];
  if (!profile) throw new OracleError("INVALID_TIMECODE", `unknown rate '${rateId}'`);
  if (!profile.allowedModes.includes(mode)) {
    throw new OracleError(
      "DECLARATION_CONFLICT",
      `illegal combination: rate ${rateId} with mode ${mode}; allowed modes are ${profile.allowedModes.join(", ")}`,
    );
  }
  const { hh, mm, ss, ff, sep } = parseFields(text);
  if (mm > 59 || ss > 59) throw new OracleError("INVALID_TIMECODE", `timecode label '${text}' has out-of-range minutes/seconds`);
  if (ff >= profile.nominalLabelRate) {
    if (rateId === "60000/1001") {
      throw new OracleError(
        "UNSUPPORTED_59_94_FULL_FRAME_PROFILE",
        `timecode label '${text}' uses FF=${String(ff).padStart(2, "0")} (00-59) for 59.94, the unsupported full-frame vendor profile; only the ST 12-1 frame-pair profile (FF 00-29, one label = 2 picture frames) is supported`,
      );
    }
    throw new OracleError("INVALID_TIMECODE", `timecode label '${text}' has FF=${ff} >= nominal label rate ${profile.nominalLabelRate}`);
  }
  if (mode === "DF" && isSkippedDfLabel(mm, ss, ff, profile.dropCount)) {
    throw new OracleError(
      "INVALID_DF_LABEL",
      `timecode label '${text}' is a skipped drop-frame label: minute ${String(mm).padStart(2, "0")} is not a multiple of 10 and SS=00, so the first ${profile.dropCount} labels (FF 00-01) do not exist`,
    );
  }
  const nominalLabelOrdinal = (hh * 3600 + mm * 60 + ss) * profile.nominalLabelRate + ff;
  const totalMinutes = hh * 60 + mm;
  const labelIndex =
    mode === "DF" ? nominalLabelOrdinal - dfSkippedLabels(totalMinutes, profile.dropCount) : nominalLabelOrdinal;
  return {
    hours: hh,
    minutes: mm,
    seconds: ss,
    frames: ff,
    separator: sep,
    rateId,
    mode,
    nominalLabelOrdinal,
    labelIndex,
    pictureFrameIndex: labelIndex * profile.picturesPerLabel,
  };
}

export function labelToPictureFrameIndex(text: string, rateId: RateId, mode: "NDF" | "DF"): number {
  return parseTimecode(text, rateId, mode).pictureFrameIndex;
}

/** Inverse of §5.2 (label index -> label text). DF inversion iterates to a fixed point. */
export function pictureFrameIndexToLabel(index: number, rateId: RateId, mode: "NDF" | "DF"): string {
  const profile = PROFILES[rateId];
  if (!Number.isInteger(index) || index < 0) throw new OracleError("INVALID_TIMECODE", `picture frame index ${index} is not a non-negative integer`);
  if (index % profile.picturesPerLabel !== 0) {
    throw new OracleError(
      "PAIR_RESOLUTION_LIMIT",
      `picture frame index ${index} cannot be expressed as a 59.94 frame-pair label (odd picture frame)`,
    );
  }
  const labelIndex = index / profile.picturesPerLabel;
  let nominal = labelIndex;
  if (mode === "DF") {
    for (let i = 0; i < 10000; i++) {
      const totalMinutes = Math.floor(nominal / (profile.nominalLabelRate * 60));
      const next = labelIndex + dfSkippedLabels(totalMinutes, profile.dropCount);
      if (next === nominal) break;
      nominal = next;
    }
  }
  const ff = nominal % profile.nominalLabelRate;
  const totalSeconds = Math.floor(nominal / profile.nominalLabelRate);
  const ss = totalSeconds % 60;
  const totalMinutes = Math.floor(totalSeconds / 60);
  const mm = totalMinutes % 60;
  const hh = Math.floor(totalMinutes / 60);
  const sep = mode === "DF" ? ";" : ":";
  const p2 = (v: number) => String(v).padStart(2, "0");
  const label = `${p2(hh)}:${p2(mm)}:${p2(ss)}${sep}${p2(ff)}`;
  // Round-trip check (FIX-T013, R-08b — mirrors Python
  // picture_frame_index_to_timecode): the decoded label must map
  // back to exactly this picture frame index. A DF fixed point
  // that failed to converge must throw INVALID_TIMECODE, never
  // silently return a wrong label.
  const back = parseTimecode(label, rateId, mode);
  if (back.pictureFrameIndex !== index) {
    throw new OracleError(
      "INVALID_TIMECODE",
      `picture frame index ${index} does not round-trip through label ${label}`,
    );
  }
  return label;
}

/** §5.4: duration in exact seconds for P integer picture frames. */
export function durationSeconds(pictureFrames: number, rateId: RateId): Rational {
  const r = PROFILES[rateId].pictureRate;
  return Rational.fromInt(pictureFrames).mul(new Rational(r.d, r.n));
}

/** §5.4: exact target-timeline frame coordinate for P source picture frames. */
export function targetFrameCoordinate(pictureFrames: number, sourceRateId: RateId, targetRateId: RateId): Rational {
  const s = PROFILES[sourceRateId].pictureRate;
  const t = PROFILES[targetRateId].pictureRate;
  return Rational.fromInt(pictureFrames)
    .mul(new Rational(s.d, s.n))
    .mul(t);
}

/** §4.5: address units -> picture frames for one interval. */
export function intervalPictureFrames(
  inPictureFrame: number,
  outPictureFrame: number,
  endpoint: "CLOSED" | "HALF_OPEN",
  picturesPerLabel: number,
): number {
  const inLabel = inPictureFrame / picturesPerLabel;
  const outLabel = outPictureFrame / picturesPerLabel;
  if (endpoint === "HALF_OPEN") {
    if (outLabel <= inLabel) throw new OracleError("INVALID_INTERVAL", `HALF_OPEN interval requires out_index > in_index, got in=${inLabel} out=${outLabel}`);
    return (outLabel - inLabel) * picturesPerLabel;
  }
  if (outLabel < inLabel) throw new OracleError("INVALID_INTERVAL", `CLOSED interval requires out_index >= in_index, got in=${inLabel} out=${outLabel}`);
  return (outLabel - inLabel + 1) * picturesPerLabel;
}

// ---------------------------------------------------------------------------
// §6.1 input / §6.3 output
// ---------------------------------------------------------------------------

export interface EditListInput {
  schema: string;
  id: string;
  source_kind?: string;
  declarations: {
    source_rate_hint: string;
    timecode_mode_hint: string;
    interval_convention_hint: string;
    target_timeline_rate: string;
  };
  segments: Array<{ id: string; label?: string; source_in: string; source_out: string }>;
  continuity_assertions?: Array<{
    id: string;
    from_timecode: string;
    to_timecode: string;
    expected_picture_frame_step: number;
  }>;
}

export interface Hypothesis {
  id: string;
  rate: RateId;
  mode: "NDF" | "DF";
  endpoint: "CLOSED" | "HALF_OPEN";
}

export interface SegmentResult {
  id: string;
  source_in_picture_frame: number;
  source_out_picture_frame: number;
  picture_frames: number;
  duration_seconds: string;
  cumulative_target_boundary: string;
  off_grid: boolean;
}

export interface HypothesisResult {
  segments: SegmentResult[];
  total_picture_frames: number;
  total_duration_seconds: string;
  final_target_boundary: string;
}

export interface ShortestWitness {
  prefix_segment_count: number;
  segment_id: string;
  hypothesis_a: string;
  hypothesis_b: string;
  timeline_boundary_a: string;
  timeline_boundary_b: string;
  delta_target_frames: string;
  first_different_picture_frame: number | null;
  subframe_boundary_divergence: boolean;
}

export interface ContinuityFinding {
  id: string;
  hypothesis_id: string;
  classification: ContinuityStatus;
  actual_picture_frame_step: number;
  expected_picture_frame_step: number;
  /** actual - expected; null when the classification makes it inapplicable. */
  missing_picture_frames: number | null;
  label_skip_labels: number;
}

export interface Analysis {
  schema: "frameshift.analysis/v1";
  scenario_id: string;
  status: AnalysisStatus;
  user_value_status: "USER_VALUE_NOT_MEASURED";
  hypothesis_count: number;
  valid_hypotheses: Hypothesis[];
  error_code: string | null;
  results: Record<string, HypothesisResult>;
  shortest_witness: ShortestWitness | null;
  continuity_findings: ContinuityFinding[];
  warnings: string[];
  segment_count: number;
}

function hypothesisId(rate: RateId, mode: "NDF" | "DF", endpoint: "CLOSED" | "HALF_OPEN"): string {
  return `${rate}|${mode}|${endpoint}`;
}

/**
 * §5.5: enumerate the legal hypotheses for the declarations.
 * Unknown fields enumerate; illegal rate/mode combinations are excluded
 * (never silently rewritten). A fully explicit but illegal declaration
 * yields zero hypotheses and the caller reports DECLARATION_CONFLICT.
 * The separator ';' / ':' is only a syntax hint, never absolute truth.
 */
export function enumerateHypotheses(declarations: EditListInput["declarations"]): {
  hypotheses: Hypothesis[];
  warnings: string[];
} {
  const warnings: string[] = [];
  const rates =
    declarations.source_rate_hint === "UNKNOWN"
      ? [...RATE_IDS]
      : RATE_IDS.includes(declarations.source_rate_hint as RateId)
        ? [declarations.source_rate_hint as RateId]
        : [];
  const modes: ("NDF" | "DF")[] =
    declarations.timecode_mode_hint === "UNKNOWN"
      ? ["NDF", "DF"]
      : declarations.timecode_mode_hint === "NDF" || declarations.timecode_mode_hint === "DF"
        ? [declarations.timecode_mode_hint]
        : [];
  const endpoints: ("CLOSED" | "HALF_OPEN")[] =
    declarations.interval_convention_hint === "UNKNOWN"
      ? ["CLOSED", "HALF_OPEN"]
      : declarations.interval_convention_hint === "CLOSED" || declarations.interval_convention_hint === "HALF_OPEN"
        ? [declarations.interval_convention_hint]
        : [];
  const hypotheses: Hypothesis[] = [];
  for (const rate of rates) {
    for (const mode of modes) {
      if (!isLegalCombination(rate, mode)) continue;
      for (const endpoint of endpoints) {
        hypotheses.push({ id: hypothesisId(rate, mode, endpoint), rate, mode, endpoint });
      }
    }
  }
  hypotheses.sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  return { hypotheses, warnings };
}

function separatorHint(text: string): "DF" | "NDF" | null {
  const m = /([:;])\d{2}$/.exec(text);
  if (!m) return null;
  return m[1] === ";" ? "DF" : "NDF";
}

/** §5.7 continuity classification — only from an explicit assertion, never inferred. */
export function classifyContinuity(
  assertionId: string,
  hypothesis: Hypothesis,
  fromText: string,
  toText: string,
  expectedStep: number,
): ContinuityFinding {
  const from = parseTimecode(fromText, hypothesis.rate, hypothesis.mode);
  const to = parseTimecode(toText, hypothesis.rate, hypothesis.mode);
  const actual = to.pictureFrameIndex - from.pictureFrameIndex;
  // Labels skipped between the two observations (DF label jump, in labels).
  const labelSkip = to.nominalLabelOrdinal - from.nominalLabelOrdinal - (to.labelIndex - from.labelIndex);
  const base = {
    id: assertionId,
    hypothesis_id: hypothesis.id,
    actual_picture_frame_step: actual,
    expected_picture_frame_step: expectedStep,
    label_skip_labels: labelSkip,
  };
  // 59.94 pair resolution is 2 picture frames: an odd expected step cannot
  // be expressed by a frame-pair timecode at all.
  if (hypothesis.rate === "60000/1001" && expectedStep % 2 !== 0) {
    return { ...base, classification: "RESOLUTION_INSUFFICIENT", missing_picture_frames: null };
  }
  if (actual <= 0) {
    return { ...base, classification: "DUPLICATE_OR_REVERSED", missing_picture_frames: actual - expectedStep };
  }
  if (actual === expectedStep) {
    return {
      ...base,
      classification: labelSkip > 0 ? "LABEL_SKIP_ONLY" : "CONTIGUOUS",
      missing_picture_frames: 0,
    };
  }
  return { ...base, classification: "ACTUAL_FRAME_GAP", missing_picture_frames: actual - expectedStep };
}

/**
 * Full §6.3 analysis. Pure and deterministic: no wall-clock time, no
 * randomness, no I/O, no network, no media access.
 */
export function analyzeEditList(input: EditListInput): Analysis {
  const scenarioId = input.id ?? "";
  const segmentCount = input.segments?.length ?? 0;
  const fail = (
    status: AnalysisStatus,
    errorCode: string | null,
    extra: Partial<Analysis> = {},
  ): Analysis => ({
    schema: "frameshift.analysis/v1",
    scenario_id: scenarioId,
    status,
    user_value_status: "USER_VALUE_NOT_MEASURED",
    hypothesis_count: 0,
    valid_hypotheses: [],
    error_code: errorCode,
    results: {},
    shortest_witness: null,
    continuity_findings: [],
    warnings: [],
    segment_count: segmentCount,
    ...extra,
  });

  if (input.schema !== "frameshift.edit-list/v1") {
    return fail("INVALID_INPUT", "INVALID_TIMECODE");
  }
  if (segmentCount > MAX_SEGMENTS) {
    return fail("BOUNDED_INCOMPLETE", "SEGMENT_LIMIT_EXCEEDED");
  }
  const decl = input.declarations;
  if (!decl || !RATE_IDS.includes(decl.target_timeline_rate as RateId)) {
    return fail("INVALID_INPUT", "TARGET_RATE_REQUIRED");
  }
  const targetRate = decl.target_timeline_rate as RateId;

  // Separator syntax hints (§5.5): ';' is the drop-frame mark, so a ';'
  // label under an explicit NDF declaration is a style mismatch warning;
  // ':' is neutral (used for both DF and NDF labels) and never warns.
  // The declaration always wins over the separator hint.
  const warnings: string[] = [];
  if (decl.timecode_mode_hint === "NDF") {
    const mismatched = (input.segments ?? []).some((s) => {
      const a = separatorHint(s.source_in);
      const b = separatorHint(s.source_out);
      return a === "DF" || b === "DF";
    });
    if (mismatched) warnings.push("SEPARATOR_STYLE_MISMATCH");
  }

  const { hypotheses } = enumerateHypotheses(decl);
  if (hypotheses.length === 0) {
    return fail("NO_VALID_HYPOTHESIS", "DECLARATION_CONFLICT", { warnings });
  }

  // Evaluate every hypothesis; a hypothesis under which any segment fails
  // to parse is excluded (its parse failure is not a whole-input failure
  // when other hypotheses remain — e.g. a DF-skipped label is legal NDF).
  const results: Record<string, HypothesisResult> = {};
  const valid: Hypothesis[] = [];
  let firstParseError: OracleError | null = null;
  for (const h of hypotheses) {
    try {
      const profile = PROFILES[h.rate];
      const segResults: SegmentResult[] = [];
      let cumulative = new Rational(0n, 1n);
      let totalFrames = 0;
      let totalDuration = new Rational(0n, 1n);
      for (const seg of input.segments) {
        const inP = parseTimecode(seg.source_in, h.rate, h.mode);
        const outP = parseTimecode(seg.source_out, h.rate, h.mode);
        const frames = intervalPictureFrames(
          inP.pictureFrameIndex,
          outP.pictureFrameIndex,
          h.endpoint,
          profile.picturesPerLabel,
        );
        const dur = durationSeconds(frames, h.rate);
        const coord = targetFrameCoordinate(frames, h.rate, targetRate);
        cumulative = cumulative.add(coord);
        totalFrames += frames;
        totalDuration = totalDuration.add(dur);
        segResults.push({
          id: seg.id,
          source_in_picture_frame: inP.pictureFrameIndex,
          source_out_picture_frame: outP.pictureFrameIndex,
          picture_frames: frames,
          duration_seconds: dur.toString(),
          cumulative_target_boundary: cumulative.toString(),
          off_grid: !cumulative.isInteger(),
        });
      }
      results[h.id] = {
        segments: segResults,
        total_picture_frames: totalFrames,
        total_duration_seconds: totalDuration.toString(),
        final_target_boundary: cumulative.toString(),
      };
      valid.push(h);
    } catch (e) {
      if (e instanceof OracleError && firstParseError === null) firstParseError = e;
    }
  }

  if (valid.length === 0) {
    // Every hypothesis failed on the same input: the input itself is bad.
    const code = firstParseError?.code ?? "INVALID_TIMECODE";
    return fail("INVALID_INPUT", code, { warnings });
  }

  // §5.7 continuity — only from explicit assertions.
  const continuityFindings: ContinuityFinding[] = [];
  for (const a of input.continuity_assertions ?? []) {
    for (const h of valid) {
      try {
        continuityFindings.push(classifyContinuity(a.id, h, a.from_timecode, a.to_timecode, a.expected_picture_frame_step));
      } catch (e) {
        if (e instanceof OracleError) {
          continuityFindings.push({
            id: a.id,
            hypothesis_id: h.id,
            classification: "NOT_ASSERTED",
            actual_picture_frame_step: 0,
            expected_picture_frame_step: a.expected_picture_frame_step,
            missing_picture_frames: null,
            label_skip_labels: 0,
          });
        } else throw e;
      }
    }
  }

  // Status: AMBIGUOUS iff the surviving hypotheses do not all agree.
  const canonicalResults = valid.map((h) => canonicalJson(results[h.id]));
  const allAgree = canonicalResults.every((c) => c === canonicalResults[0]);
  const status: AnalysisStatus = allAgree ? "UNAMBIGUOUS_WITHIN_MODEL" : "AMBIGUOUS";

  // §5.6 shortest drift witness: shortest prefix first, then hypothesis_id
  // lexicographic order, then the earliest differing boundary.
  let shortestWitness: ShortestWitness | null = null;
  if (status === "AMBIGUOUS" && segmentCount > 0) {
    outer: for (let k = 1; k <= segmentCount; k++) {
      for (let i = 0; i < valid.length; i++) {
        for (let j = i + 1; j < valid.length; j++) {
          const a = valid[i];
          const b = valid[j];
          const ra = results[a.id].segments[k - 1];
          const rb = results[b.id].segments[k - 1];
          const sameFrames =
            ra.picture_frames === rb.picture_frames &&
            ra.source_in_picture_frame === rb.source_in_picture_frame &&
            ra.source_out_picture_frame === rb.source_out_picture_frame;
          const ba = Rational.parse(ra.cumulative_target_boundary);
          const bb = Rational.parse(rb.cumulative_target_boundary);
          if (sameFrames && ba.equals(bb)) continue;
          const delta = ba.sub(bb).abs();
          const floorA = ba.floor();
          const floorB = bb.floor();
          const subframe = floorA === floorB && !ba.equals(bb);
          let firstDifferent: number | null = null;
          if (floorA !== floorB) {
            firstDifferent = Number(floorA < floorB ? floorA : floorB);
          } else if (ba.equals(bb)) {
            // Boundaries agree but source frames differ: earliest differing
            // source picture frame.
            firstDifferent = Math.min(ra.source_in_picture_frame, rb.source_in_picture_frame);
          }
          shortestWitness = {
            prefix_segment_count: k,
            segment_id: ra.id,
            hypothesis_a: a.id,
            hypothesis_b: b.id,
            timeline_boundary_a: ba.toString(),
            timeline_boundary_b: bb.toString(),
            delta_target_frames: delta.toString(),
            first_different_picture_frame: subframe ? null : firstDifferent,
            subframe_boundary_divergence: subframe,
          };
          break outer;
        }
      }
    }
  }

  return {
    schema: "frameshift.analysis/v1",
    scenario_id: scenarioId,
    status,
    user_value_status: "USER_VALUE_NOT_MEASURED",
    hypothesis_count: valid.length,
    valid_hypotheses: valid,
    error_code: null,
    results,
    shortest_witness: shortestWitness,
    continuity_findings: continuityFindings,
    warnings,
    segment_count: segmentCount,
  };
}
