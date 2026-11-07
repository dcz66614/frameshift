// T010 built-in preset scenarios.
//
// Each preset is a frozen synthetic edit list copied from the T003
// fixtures (tests/fixtures/FS-*.json) with the "expected" and "notes"
// fields removed — the UI sends exactly this JSON to /api/analyze and
// only displays what the API returns. No preset contains real media,
// real user data, or a "most likely" answer: every UNKNOWN stays UNKNOWN.

export interface Preset {
  id: string;
  label: string;
  description: string;
  json: string;
}

function preset(
  id: string,
  label: string,
  description: string,
  doc: Record<string, unknown>,
): Preset {
  return { id, label, description, json: JSON.stringify(doc, null, 2) };
}

export const PRESETS: Preset[] = [
  preset(
    "FS-025",
    "FS-025 · 23.976 与 24 的一小时分歧",
    "帧率未知、端点半开、目标 23.976：一小时剪辑，7 个合法假设，结果不同，应为 AMBIGUOUS。",
    {
      schema: "frameshift.edit-list/v1",
      id: "FS-025",
      source_kind: "AI_GENERATED",
      title: "source rate UNKNOWN, 1h, target 23.976",
      declarations: {
        source_rate_hint: "UNKNOWN",
        timecode_mode_hint: "UNKNOWN",
        interval_convention_hint: "HALF_OPEN",
        target_timeline_rate: "24000/1001",
      },
      segments: [
        { id: "C001", source_in: "00:00:00:00", source_out: "01:00:00:00" },
      ],
      continuity_assertions: [],
    },
  ),
  preset(
    "FS-027",
    "FS-027 · 端点差异（闭区间 vs 半开）",
    "端点约定未知：同一地址区间，CLOSED 比 HALF_OPEN 多一个画面帧，应为 AMBIGUOUS。",
    {
      schema: "frameshift.edit-list/v1",
      id: "FS-027",
      source_kind: "AI_GENERATED",
      title: "endpoint UNKNOWN, in=100 out=150",
      declarations: {
        source_rate_hint: "30000/1001",
        timecode_mode_hint: "NDF",
        interval_convention_hint: "UNKNOWN",
        target_timeline_rate: "30000/1001",
      },
      segments: [
        { id: "C001", source_in: "00:00:03:10", source_out: "00:00:05:00" },
      ],
      continuity_assertions: [],
    },
  ),
  preset(
    "FS-028",
    "FS-028 · 两段累计漂移",
    "两段剪辑：第一段边界一致，第二段才分叉——最短见证的前缀应为 2 段。",
    {
      schema: "frameshift.edit-list/v1",
      id: "FS-028",
      source_kind: "AI_GENERATED",
      title: "two segments, cumulative drift, first difference at segment 2",
      declarations: {
        source_rate_hint: "30000/1001",
        timecode_mode_hint: "UNKNOWN",
        interval_convention_hint: "HALF_OPEN",
        target_timeline_rate: "30000/1001",
      },
      segments: [
        { id: "C001", source_in: "00:00:00:00", source_out: "00:00:30:00" },
        { id: "C002", source_in: "00:00:30:00", source_out: "00:01:30:00" },
      ],
      continuity_assertions: [],
    },
  ),
  preset(
    "FS-031",
    "FS-031 · 29.97 DF 仅标签跳跃",
    "00:00:59;29 → 00:01:00;02，预期 1 帧：应为 LABEL_SKIP_ONLY，不是丢帧。",
    {
      schema: "frameshift.edit-list/v1",
      id: "FS-031",
      source_kind: "AI_GENERATED",
      title: "29.97 DF label skip only",
      declarations: {
        source_rate_hint: "30000/1001",
        timecode_mode_hint: "DF",
        interval_convention_hint: "HALF_OPEN",
        target_timeline_rate: "30000/1001",
      },
      segments: [
        { id: "C001", source_in: "00:00:59;29", source_out: "00:01:00;02" },
      ],
      continuity_assertions: [
        {
          id: "A001",
          from_timecode: "00:00:59;29",
          to_timecode: "00:01:00;02",
          expected_picture_frame_step: 1,
        },
      ],
    },
  ),
  preset(
    "FS-032",
    "FS-032 · 29.97 DF 真实帧缺失",
    "00:00:59;29 → 00:01:00;03，预期 1 帧、实际 2 帧：应为 ACTUAL_FRAME_GAP，缺 1 帧。",
    {
      schema: "frameshift.edit-list/v1",
      id: "FS-032",
      source_kind: "AI_GENERATED",
      title: "29.97 DF actual gap",
      declarations: {
        source_rate_hint: "30000/1001",
        timecode_mode_hint: "DF",
        interval_convention_hint: "HALF_OPEN",
        target_timeline_rate: "30000/1001",
      },
      segments: [
        { id: "C001", source_in: "00:00:59;29", source_out: "00:01:00;03" },
      ],
      continuity_assertions: [
        {
          id: "A001",
          from_timecode: "00:00:59;29",
          to_timecode: "00:01:00;03",
          expected_picture_frame_step: 1,
        },
      ],
    },
  ),
  preset(
    "FS-038",
    "FS-038 · 分隔符与声明冲突",
    "声明 NDF 但标签用 ; 分隔符：应给出 SEPARATOR_STYLE_MISMATCH 警告。",
    {
      schema: "frameshift.edit-list/v1",
      id: "FS-038",
      source_kind: "AI_GENERATED",
      title: "separator/mode hint conflict",
      declarations: {
        source_rate_hint: "30000/1001",
        timecode_mode_hint: "NDF",
        interval_convention_hint: "HALF_OPEN",
        target_timeline_rate: "30000/1001",
      },
      segments: [
        { id: "C001", source_in: "00:00:00;00", source_out: "00:00:01;00" },
      ],
      continuity_assertions: [],
    },
  ),
  preset(
    "BLANK",
    "空白模板 · 全部 UNKNOWN",
    "从一份什么都没声明的清单开始：帧率、制式、端点均为 UNKNOWN，目标时间线帧率需显式指定。",
    {
      schema: "frameshift.edit-list/v1",
      id: "FS-USER-001",
      source_kind: "AI_GENERATED",
      declarations: {
        source_rate_hint: "UNKNOWN",
        timecode_mode_hint: "UNKNOWN",
        interval_convention_hint: "UNKNOWN",
        target_timeline_rate: "24000/1001",
      },
      segments: [
        { id: "C001", source_in: "00:00:00:00", source_out: "00:00:10:00" },
      ],
      continuity_assertions: [],
    },
  ),
];
