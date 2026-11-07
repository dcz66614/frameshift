// T010 UI tests (Vitest, node env — no DOM dependency), extended by T011
// with the JSON file-import check (importEditListText) and export
// filenames (exportFilename).
//
// What is tested here:
//  1. Pure display helpers in src/api/format.ts (status/continuity
//     explanations, witness summary, copyable summary, declaration
//     merge, JSON parse) — they only FORMAT API values, never compute
//     frame math.
//  2. Every built-in preset is byte-identical (as parsed JSON) to the
//     frozen fixture it was copied from, minus the fixture-only
//     "expected"/"notes" fields — so presets exercise the real API
//     contract, not a hand-typed approximation.
//  3. Static guard: no file under web/src/** may use float/rounding
//     APIs (parseFloat, Number(, Math.*, toFixed, parseInt) — the UI
//     must display the API's exact fraction strings verbatim (§9.4).
//  4. T011 import/export helpers: file import accepts only a
//     well-formed frameshift.edit-list/v1 document (size, JSON,
//     schema) and export filenames are deterministic.
import { describe, expect, test } from "vitest";
import {
  applyDeclaration,
  buildSummary,
  continuityExplanation,
  errorCodeExplanation,
  exportFilename,
  fractionLabel,
  hypothesisLabel,
  importEditListText,
  parseEditList,
  readDeclaration,
  statusExplanation,
  witnessSummaryText,
} from "../src/api/format";
import { PRESETS } from "../src/api/presets";
import type { AnalysisResult } from "../src/api/client";

// Frozen fixtures, loaded as raw text (no node:fs dependency).
import fs025Raw from "../../tests/fixtures/FS-025.json?raw";
import fs027Raw from "../../tests/fixtures/FS-027.json?raw";
import fs028Raw from "../../tests/fixtures/FS-028.json?raw";
import fs031Raw from "../../tests/fixtures/FS-031.json?raw";
import fs032Raw from "../../tests/fixtures/FS-032.json?raw";
import fs038Raw from "../../tests/fixtures/FS-038.json?raw";

// All web/src sources as raw text, for the §9.4 static guard.
const srcModules = import.meta.glob("../src/**/*.{ts,tsx}", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

const FIXTURE_RAW: Record<string, string> = {
  "FS-025": fs025Raw,
  "FS-027": fs027Raw,
  "FS-028": fs028Raw,
  "FS-031": fs031Raw,
  "FS-032": fs032Raw,
  "FS-038": fs038Raw,
};

function fixtureDoc(fixtureId: string): Record<string, unknown> {
  const raw = JSON.parse(FIXTURE_RAW[fixtureId]) as Record<string, unknown>;
  delete raw.expected;
  delete raw.notes;
  return raw;
}

describe("format helpers only display API values", () => {
  test("fractionLabel returns the exact string verbatim", () => {
    expect(fractionLabel("86400000/1001")).toBe("86400000/1001");
    expect(fractionLabel("86400/1")).toBe("86400/1");
  });

  test("status explanations cover every status and never say safe/correct", () => {
    for (const status of [
      "AMBIGUOUS",
      "UNAMBIGUOUS_WITHIN_MODEL",
      "NO_VALID_HYPOTHESIS",
      "INVALID_INPUT",
      "BOUNDED_INCOMPLETE",
    ] as const) {
      const text = statusExplanation(status);
      expect(text.length).toBeGreaterThan(10);
      // §8.2: AMBIGUOUS must not use "safe / correct" wording, and the UI
      // must never present a "most likely" answer as fact. The AMBIGUOUS
      // text mentions 最可能 only inside an explicit negation ("不推荐").
      expect(text).not.toMatch(/安全|正确/);
    }
    expect(statusExplanation("AMBIGUOUS")).toMatch(/不猜测/);
    expect(statusExplanation("AMBIGUOUS")).toMatch(/不推荐/);
    expect(statusExplanation("UNAMBIGUOUS_WITHIN_MODEL")).toMatch(
      /仅表示模型内一致/,
    );
  });

  test("continuity explanations distinguish label skip from real gap", () => {
    expect(continuityExplanation("LABEL_SKIP_ONLY")).toMatch(/不是真实丢帧/);
    expect(continuityExplanation("ACTUAL_FRAME_GAP")).toMatch(/真实帧缺失/);
    expect(continuityExplanation("NOT_ASSERTED")).toMatch(/不作真实帧缺失判断/);
    expect(continuityExplanation("RESOLUTION_INSUFFICIENT")).toMatch(
      /frame-pair/,
    );
  });

  test("continuity explanation for ACTUAL_FRAME_GAP distinguishes loss from shortfall (ADR-T013-R01)", () => {
    expect(continuityExplanation("ACTUAL_FRAME_GAP", 1)).toMatch(/真实帧缺失/);
    expect(continuityExplanation("ACTUAL_FRAME_GAP", 1)).toMatch(
      /大于预期步长/,
    );
    expect(continuityExplanation("ACTUAL_FRAME_GAP", -3)).toMatch(/短缺/);
    expect(continuityExplanation("ACTUAL_FRAME_GAP", -3)).toMatch(
      /比断言少 3 帧/,
    );
    expect(continuityExplanation("ACTUAL_FRAME_GAP", -3)).not.toMatch(
      /大于预期步长/,
    );
    // No missing value: the generic wording must name both branches.
    expect(continuityExplanation("ACTUAL_FRAME_GAP")).toMatch(/短缺/);
  });

  test("error code explanations name the 59.94 pair rule", () => {
    expect(
      errorCodeExplanation("UNSUPPORTED_59_94_FULL_FRAME_PROFILE"),
    ).toMatch(/frame-pair/);
    expect(errorCodeExplanation("DECLARATION_CONFLICT")).toMatch(/互相矛盾/);
    expect(errorCodeExplanation(null)).toBe("");
  });

  test("hypothesisLabel renders rate/mode/endpoint in words", () => {
    expect(hypothesisLabel("24000/1001|NDF|HALF_OPEN")).toMatch(/半开/);
    expect(hypothesisLabel("30000/1001|DF|CLOSED")).toMatch(/闭区间/);
  });

  test("witness summary keeps exact fractions and the first frame", () => {
    const text = witnessSummaryText({
      prefix_segment_count: 1,
      segment_id: "C001",
      hypothesis_a: "24/1|NDF|HALF_OPEN",
      hypothesis_b: "24000/1001|NDF|HALF_OPEN",
      timeline_boundary_a: "86400000/1001",
      timeline_boundary_b: "86400/1",
      delta_target_frames: "86400/1001",
      first_different_picture_frame: 86313,
      subframe_boundary_divergence: false,
    });
    expect(text).toContain("86400000/1001");
    expect(text).toContain("86400/1");
    expect(text).toContain("86400/1001");
    expect(text).toContain("86313");
  });

  test("witness summary reports subframe divergence without inventing a frame", () => {
    const text = witnessSummaryText({
      prefix_segment_count: 1,
      segment_id: "C001",
      hypothesis_a: "A",
      hypothesis_b: "B",
      timeline_boundary_a: "1000/1001",
      timeline_boundary_b: "1/1",
      delta_target_frames: "1/1001",
      first_different_picture_frame: null,
      subframe_boundary_divergence: true,
    });
    expect(text).toMatch(/SUBFRAME_BOUNDARY_DIVERGENCE/);
    expect(text).toMatch(/未伪造整数帧号/);
  });

  test("buildSummary contains status, hypotheses, witness, hash", () => {
    const analysis = {
      schema: "frameshift.analysis/v1",
      scenario_id: "FS-025",
      status: "AMBIGUOUS",
      user_value_status: "USER_VALUE_NOT_MEASURED",
      hypothesis_count: 2,
      valid_hypotheses: [
        { id: "24/1|NDF|HALF_OPEN", rate: "24/1", mode: "NDF", endpoint: "HALF_OPEN" },
        { id: "24000/1001|NDF|HALF_OPEN", rate: "24000/1001", mode: "NDF", endpoint: "HALF_OPEN" },
      ],
      excluded_hypotheses: [],
      results: {},
      shortest_witness: {
        prefix_segment_count: 1,
        segment_id: "C001",
        hypothesis_a: "24/1|NDF|HALF_OPEN",
        hypothesis_b: "24000/1001|NDF|HALF_OPEN",
        timeline_boundary_a: "86400000/1001",
        timeline_boundary_b: "86400/1",
        delta_target_frames: "86400/1001",
        first_different_picture_frame: 86313,
        subframe_boundary_divergence: false,
      },
      continuity_findings: [],
      warnings: [],
      error_code: null,
      segment_count: 1,
      run_hash: "sha256:deadbeef",
    } as unknown as AnalysisResult;
    const text = buildSummary(analysis);
    expect(text).toContain("AMBIGUOUS");
    expect(text).toContain("24/1|NDF|HALF_OPEN");
    expect(text).toContain("86400000/1001");
    expect(text).toContain("sha256:deadbeef");
    expect(text).toContain("USER_VALUE_NOT_MEASURED");
    expect(text).toContain("NOT_ASSERTED");
  });

  test("parseEditList accepts valid JSON and reports invalid JSON", () => {
    expect(parseEditList('{"a":1}')).toEqual({ ok: true, doc: { a: 1 } });
    const bad = parseEditList("{not json");
    expect(bad.ok).toBe(false);
    if (!bad.ok) expect(bad.error).toMatch(/JSON 解析失败/);
  });

  test("applyDeclaration changes one declaration and nothing else", () => {
    const doc = {
      schema: "frameshift.edit-list/v1",
      id: "X",
      declarations: {
        source_rate_hint: "UNKNOWN",
        timecode_mode_hint: "UNKNOWN",
        interval_convention_hint: "HALF_OPEN",
        target_timeline_rate: "24000/1001",
      },
      segments: [],
    };
    const next = applyDeclaration(doc, "source_rate_hint", "24/1");
    expect(readDeclaration(next, "source_rate_hint")).toBe("24/1");
    expect(readDeclaration(next, "timecode_mode_hint")).toBe("UNKNOWN");
    expect(readDeclaration(doc, "source_rate_hint")).toBe("UNKNOWN");
    expect(next.segments).toEqual([]);
  });
});

describe("presets match the frozen fixtures", () => {
  test("every preset id is unique and parses as an edit list", () => {
    const ids = PRESETS.map((p) => p.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const preset of PRESETS) {
      const parsed = parseEditList(preset.json);
      expect(parsed.ok).toBe(true);
      if (parsed.ok) {
        const doc = parsed.doc as Record<string, unknown>;
        expect(doc.schema).toBe("frameshift.edit-list/v1");
        const declarations = doc.declarations as Record<string, unknown>;
        expect(typeof declarations.target_timeline_rate).toBe("string");
        expect(Array.isArray(doc.segments)).toBe(true);
        expect(
          (doc.segments as unknown[]).length,
        ).toBeLessThanOrEqual(500);
      }
    }
  });

  test("fixture presets are identical to the frozen fixture input", () => {
    for (const fixtureId of ["FS-025", "FS-027", "FS-028", "FS-031", "FS-032", "FS-038"]) {
      const preset = PRESETS.find((p) => p.id === fixtureId);
      expect(preset).toBeDefined();
      expect(JSON.parse(preset!.json)).toEqual(fixtureDoc(fixtureId));
    }
  });

  test("FS-025 preset keeps all declarations UNKNOWN except endpoint/target", () => {
    const preset = PRESETS.find((p) => p.id === "FS-025")!;
    const doc = JSON.parse(preset.json) as Record<string, unknown>;
    const declarations = doc.declarations as Record<string, string>;
    expect(declarations.source_rate_hint).toBe("UNKNOWN");
    expect(declarations.timecode_mode_hint).toBe("UNKNOWN");
    expect(declarations.interval_convention_hint).toBe("HALF_OPEN");
    expect(declarations.target_timeline_rate).toBe("24000/1001");
  });
});

describe("T011 file import accepts only a well-formed edit list", () => {
  test("FS-025 fixture text imports with scenario id and segment count", () => {
    const result = importEditListText(fs025Raw, "FS-025.json");
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.message).toContain("FS-025.json");
      expect(result.message).toContain("FS-025");
      expect(result.message).toContain("1 个剪辑段");
      expect((result.doc as Record<string, unknown>).schema).toBe(
        "frameshift.edit-list/v1",
      );
    }
  });

  test("invalid JSON is rejected without touching the textarea content", () => {
    const result = importEditListText("{not json", "bad.json");
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toMatch(/导入失败/);
  });

  test("a JSON array is rejected (not a document)", () => {
    const result = importEditListText("[1, 2, 3]", "array.json");
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toMatch(/不是一个 JSON 对象/);
  });

  test("an analysis JSON is rejected (wrong schema)", () => {
    const result = importEditListText(
      JSON.stringify({ schema: "frameshift.analysis/v1", run_hash: "sha256:x" }),
      "analysis.json",
    );
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error).toMatch(/不是 frameshift\.edit-list\/v1/);
      expect(result.error).toContain("frameshift.analysis/v1");
    }
  });

  test("a missing schema is rejected", () => {
    const result = importEditListText(JSON.stringify({ id: "X" }), "no-schema.json");
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toMatch(/缺失/);
  });

  test("an oversized file is rejected before parsing", () => {
    const result = importEditListText("x".repeat(1_000_001), "huge.json");
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toMatch(/超过 1 MiB/);
  });
});

describe("T011 export filenames are deterministic", () => {
  test("analysis / report / scenario names for FS-025", () => {
    expect(exportFilename("FS-025", "analysis")).toBe("FS-025.analysis.json");
    expect(exportFilename("FS-025", "report")).toBe("FS-025.report.md");
    expect(exportFilename("FS-025", "scenario")).toBe("FS-025.scenario.json");
  });

  test("missing scenario id falls back to frameshift", () => {
    expect(exportFilename(undefined, "analysis")).toBe("frameshift.analysis.json");
    expect(exportFilename("", "report")).toBe("frameshift.report.md");
  });

  test("path separators in an id are sanitized, Chinese ids kept", () => {
    expect(exportFilename("a/b\\c", "analysis")).toBe("a-b-c.analysis.json");
    expect(exportFilename("开场", "report")).toBe("开场.report.md");
  });
});

describe("UI never computes frames (static guard, §9.4)", () => {
  test("no float/rounding APIs in web/src", () => {
    const banned = [
      "parseFloat",
      "parseInt",
      "Number(",
      "Math.",
      ".toFixed(",
      "toPrecision(",
    ];
    const offenders: string[] = [];
    for (const [path, text] of Object.entries(srcModules)) {
      for (const token of banned) {
        if (text.includes(token)) offenders.push(`${path}: ${token}`);
      }
    }
    expect(offenders).toEqual([]);
  });
});
