"""JSON import/export and Markdown witness report (PROJECT_BOOK §6 / §8.1 step 7).

Owner: T011 (requires S0 PASS + T008 frozen analysis interface + T009 API).

This module is the single place that knows how an edit list and an
analysis result move between text and Python values, and how the
deterministic Markdown witness report is rendered:

- import: :func:`load_edit_list` / :func:`load_analysis` parse JSON
  text strictly (UTF-8, no ``NaN`` / ``Infinity``) and check the
  frozen schema — ``frameshift.edit-list/v1`` for a scenario,
  ``frameshift.analysis/v1`` for an analysis result. An import
  accepts any well-formed edit list; whether it *analyses* is the
  job of :func:`frameshift.analyze.analyze` (a well-formed list
  with a bad timecode imports fine and analyses to
  ``INVALID_INPUT`` — the import never silently rewrites it).
- export: :func:`export_scenario_json` is a faithful, deterministic
  copy of the original scenario document; :func:`export_analysis_json`
  is the canonical analysis JSON; :func:`export_analysis_markdown`
  is the deterministic report rendered by :func:`render_markdown_report`.
- verification: :func:`verify_analysis_hash` recomputes ``run_hash``
  from the scenario and the exported analysis alone, and
  :func:`verify_round_trip` is the §8.4 step-9 flow (re-import the
  exported scenario JSON, re-analyse it, and check the hash) in one
  call. Every exported field is recomputable by an independent
  script — see ``evidence/handoffs/P017-T011/recompute-exports.py``.

Design rules (frozen by the spec):

- No I/O, no sockets, no model calls, no wall-clock time, no
  randomness: every function here is pure over its arguments, so
  the same input always produces the same bytes. The Markdown
  report contains no timestamp and no request state.
- No ``float`` carries a truth value. The analysis JSON goes
  through :func:`frameshift.canonical.canonical_json`, so a float
  can never be smuggled into it. The *scenario* export is
  different on purpose: it is a faithful copy of the input
  document, so it serializes whatever JSON values the input had
  (including a float, which the analysis layer then maps to
  ``INVALID_INPUT`` deterministically — see the round-trip test).
  The two exports are never confused: canonical for analysis,
  faithful for the scenario.
- The report template never drops the shortest witness. When
  there is no witness (all surviving hypotheses agree, or the
  analysis did not complete) the section is still rendered with
  an explicit "no witness" line stating why — the failure
  fallback is "Markdown may be simplified, but the shortest
  witness must not be deleted".
- Nothing here reads real video, EDL / OTIO / FCPXML, or any
  media file. Only ``frameshift.edit-list/v1`` JSON is imported.
"""

from __future__ import annotations

import json

from .analyze import analyze, canonical_input
from .canonical import (
    ANALYSIS_SCHEMA,
    CANONICAL_VERSION,
    EDIT_LIST_SCHEMA,
    USER_VALUE_STATUS,
    canonical_json,
    compute_run_hash,
)

__all__ = [
    "IoError",
    "MAX_IMPORT_BYTES",
    "parse_json_text",
    "load_edit_list",
    "load_analysis",
    "export_scenario_json",
    "export_analysis_json",
    "render_markdown_report",
    "export_analysis_markdown",
    "verify_analysis_hash",
    "reanalyze_matches",
    "verify_round_trip",
]

# Largest import text accepted by the UI file import (1 MiB, the
# same bound as frameshift.api.MAX_BODY_BYTES for the HTTP body).
# A 500-segment edit list is orders of magnitude smaller.
MAX_IMPORT_BYTES = 1_000_000


class IoError(Exception):
    """An import/export failure (code + message).

    This is *not* an analysis failure: a document that analyses
    to ``INVALID_INPUT`` still imports and exports fine. ``IoError``
    is only for text that cannot be imported at all (not UTF-8,
    not JSON, not a document, wrong schema) or an export that
    cannot be produced (unknown format, unserializable value).
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def parse_json_text(text) -> object:
    """Parse JSON text strictly.

    ``text`` is ``str`` or UTF-8 ``bytes``. ``NaN`` / ``Infinity``
    / ``-Infinity`` are rejected (they are not JSON); any other
    JSON value parses normally. Raises :class:`IoError`
    (``NOT_UTF8`` / ``INVALID_JSON``) — never a raw
    ``UnicodeDecodeError`` / ``JSONDecodeError``.
    """
    if isinstance(text, (bytes, bytearray)):
        try:
            text = bytes(text).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise IoError("NOT_UTF8", "imported text is not valid UTF-8") from exc
    if not isinstance(text, str):
        raise IoError(
            "INVALID_JSON",
            f"imported text must be str or UTF-8 bytes, got {type(text).__name__}",
        )

    def _reject_constant(name: str):
        raise ValueError(f"invalid JSON constant {name}")

    try:
        return json.loads(text, parse_constant=_reject_constant)
    except ValueError as exc:
        raise IoError("INVALID_JSON", f"imported text is not valid JSON: {exc}") from exc


def _require_document(value, expected_schema: str, kind: str) -> dict:
    """A parsed JSON value must be a dict with the expected schema."""
    if not isinstance(value, dict):
        raise IoError(
            "NOT_A_DOCUMENT",
            f"imported {kind} must be a JSON object, got {type(value).__name__}",
        )
    schema = value.get("schema")
    if schema != expected_schema:
        raise IoError(
            "WRONG_SCHEMA",
            f"imported {kind} has schema {schema!r}, expected {expected_schema!r}",
        )
    return value


def load_edit_list(text) -> dict:
    """Import one ``frameshift.edit-list/v1`` scenario from JSON text.

    Parses strictly and checks the schema. A well-formed edit list
    is returned as parsed — including one the analysis will later
    reject (bad timecode, conflicting declarations): import never
    rewrites the document, it only refuses text that is not an
    edit list at all.
    """
    return _require_document(parse_json_text(text), EDIT_LIST_SCHEMA, "edit list")


def load_analysis(text) -> dict:
    """Import one ``frameshift.analysis/v1`` result from JSON text.

    Same strictness as :func:`load_edit_list`, for the exported
    analysis JSON. The result is returned as parsed; whether its
    ``run_hash`` is genuine is checked by
    :func:`verify_analysis_hash`, not here.
    """
    return _require_document(parse_json_text(text), ANALYSIS_SCHEMA, "analysis")


def export_scenario_json(doc) -> str:
    """Deterministic JSON text of the original scenario document.

    A faithful copy: sorted keys, no whitespace, UTF-8 text with
    non-ASCII kept literal (``ensure_ascii=False``) — the same
    byte rules as canonical JSON, but applied to the *input*
    document as given, so every JSON value it carried survives
    (including a float, which the analysis maps to
    ``INVALID_INPUT`` deterministically). Re-importing this text
    with :func:`load_edit_list` and re-analysing it yields the
    same ``run_hash`` as analysing the original document.
    """
    try:
        return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise IoError(
            "NOT_SERIALIZABLE", f"scenario document is not JSON-serializable: {exc}"
        ) from exc


def export_analysis_json(doc) -> str:
    """Canonical analysis JSON for one edit list (``frameshift.analysis/v1``).

    Runs the frozen analysis and serializes the result with
    :func:`frameshift.canonical.canonical_json` — sorted keys, no
    whitespace, UTF-8, exact fractions as ``"n/d"`` strings, no
    floats. The bytes are reproducible from the input alone.
    """
    return canonical_json(analyze(doc))


def _escape_md_table_cell(text: str) -> str:
    """Escape a value interpolated into a Markdown table cell.

    FIX-T013 (R-10a): a segment id containing ``|`` would otherwise
    break the table structure. Only the pipe is escaped; nothing
    else about the value is rewritten.
    """
    return text.replace("|", "\\|")


def _report_hypothesis_results(result: dict, lines: list) -> None:
    """Per-hypothesis segment tables (exact fractions, verbatim)."""
    lines.extend(["", "## 各假设结果", ""])
    results = result["results"]
    if not results:
        lines.append("（无假设结果：分析未完成。）")
        return
    for hyp_id in sorted(results):
        hyp_result = results[hyp_id]
        lines.append(f"### `{hyp_id}`")
        lines.append("")
        lines.append(
            "| 剪辑段 | 源入点画面帧 | 源出点画面帧 | 画面帧数 "
            "| 精确时长（秒） | 累计目标边界 | 是否在网格上 |"
        )
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for segment in hyp_result["segments"]:
            off_grid = "OFF_GRID" if segment["off_grid"] else "在网格上"
            lines.append(
                f"| {_escape_md_table_cell(segment['id'])} | {segment['source_in_picture_frame']} "
                f"| {segment['source_out_picture_frame']} "
                f"| {segment['picture_frames']} "
                f"| {segment['duration_seconds']} "
                f"| {segment['cumulative_target_boundary']} | {off_grid} |"
            )
        lines.append("")
        lines.append(f"- 总画面帧数：{hyp_result['total_picture_frames']}")
        lines.append(f"- 总精确时长（秒）：{hyp_result['total_duration_seconds']}")
        lines.append(f"- 最终目标边界：{hyp_result['final_target_boundary']}")
        lines.append("")


def render_markdown_report(result: dict) -> str:
    """Deterministic Markdown witness report for one analysis result.

    Built only from the analysis dict — scenario, status,
    hypothesis list, per-hypothesis segment tables, shortest
    witness (always present as a section, even when there is no
    witness), continuity findings, excluded hypotheses, warnings
    and the recomputable ``run_hash``. No wall-clock time, no
    random id, no request state: the same analysis always renders
    the same text, and every field in it can be recomputed from
    the scenario with :func:`frameshift.analyze.analyze` alone.
    """
    lines = [
        "# FrameShift 分析报告",
        "",
        f"场景：{result['scenario_id'] or '(未命名)'}",
        f"状态：{result['status']}",
        f"用户价值状态：{result['user_value_status']}",
        f"合法假设数：{result['hypothesis_count']}",
        f"剪辑段数：{result['segment_count']}",
        f"运行哈希：{result['run_hash']}",
        "",
        "## 合法假设",
        "",
    ]
    if result["valid_hypotheses"]:
        for hyp in result["valid_hypotheses"]:
            lines.append(
                f"- `{hyp['id']}`（速率 {hyp['rate']}，模式 {hyp['mode']}，"
                f"端点 {hyp['endpoint']}）"
            )
    else:
        lines.append("（无合法假设）")
    _report_hypothesis_results(result, lines)
    if result["excluded_hypotheses"]:
        lines.extend(["", "## 被剔除的假设", ""])
        for item in result["excluded_hypotheses"]:
            lines.append(f"- `{item['hypothesis_id']}`：{item['error_code']}")
    lines.extend(["", "## 最短漂移见证", ""])
    witness = result["shortest_witness"]
    if witness is None:
        lines.append("（无漂移见证：各合法假设在整条时间线上一致，或分析未完成。）")
    else:
        lines.append(f"- 最短前缀剪辑数：{witness['prefix_segment_count']}")
        lines.append(f"- 剪辑段：{witness['segment_id']}")
        lines.append(f"- 假设 A：`{witness['hypothesis_a']}`")
        lines.append(f"- 假设 B：`{witness['hypothesis_b']}`")
        lines.append(f"- 目标边界 A：{witness['timeline_boundary_a']}")
        lines.append(f"- 目标边界 B：{witness['timeline_boundary_b']}")
        lines.append(f"- 差值：{witness['delta_target_frames']}")
        if witness.get("first_different_picture_frame") is not None:
            lines.append(
                f"- 最早不同画面帧：{witness['first_different_picture_frame']}"
            )
        else:
            lines.append("- 最早不同画面帧：（亚帧分歧，无整数帧号）")
        if witness.get("subframe_boundary_divergence"):
            lines.append(
                "- 亚帧边界分歧：两侧只在亚帧位置不同，向下取整后落在同一画面帧，"
                "未伪造整数帧号。"
            )
    lines.extend(["", "## 连续性诊断", ""])
    if result["continuity_findings"]:
        for finding in result["continuity_findings"]:
            lines.append(
                f"- `{finding['id']}` / `{finding['hypothesis_id']}`："
                f"{finding['classification']}（实际步长 "
                f"{finding['actual_picture_frame_step']}，预期步长 "
                f"{finding['expected_picture_frame_step']}，缺失 "
                f"{finding['missing_picture_frames']} 帧，标签跳过 "
                f"{finding['label_skip_labels']} 个）"
            )
    else:
        lines.append("（无连续性断言。）")
    if result["warnings"]:
        lines.extend(["", "## 警告", ""])
        for warning in result["warnings"]:
            lines.append(f"- {warning}")
    if result["error_code"] is not None:
        lines.extend(["", f"错误码：{result['error_code']}", ""])
    lines.extend(
        [
            "",
            "## 如何独立复算",
            "",
            f"- 运行哈希：SHA-256（规范化 JSON：{{\"algorithm_version\": "
            f"\"{CANONICAL_VERSION}\", \"input\": <规范化输入>, "
            f"\"result\": <去掉 run_hash 的分析结果>}}），规范化规则见 "
            f"`frameshift.canonical`，输入规范化见 "
            f"`frameshift.analyze.canonical_input`。",
            "- 本报告的全部数值均来自同一份 `frameshift.analysis/v1` "
            "分析结果；精确分数为 \"分子/分母\" 字符串原文，未经四舍五入；"
            "画面帧数与帧索引为整数。",
            f"- 用户价值状态：{USER_VALUE_STATUS}（未实测用户价值）。",
            "",
        ]
    )
    return "\n".join(lines)


def export_analysis_markdown(doc) -> str:
    """Deterministic Markdown witness report for one edit list."""
    return render_markdown_report(analyze(doc))


def verify_analysis_hash(analysis, scenario_doc) -> bool:
    """True iff ``analysis["run_hash"]`` recomputes from ``scenario_doc``.

    Rebuilds the hash document — ``{"algorithm_version":
    CANONICAL_VERSION, "input": canonical_input(scenario_doc),
    "result": <analysis without run_hash>}`` — with
    :func:`frameshift.canonical.compute_run_hash` and compares it
    with the claimed hash. Any tampering with a result field, a
    mismatched scenario, a missing / non-string hash, or a value
    with no canonical form (e.g. a float smuggled into the
    analysis) returns False, never raises.
    """
    if not isinstance(analysis, dict):
        return False
    claimed = analysis.get("run_hash")
    if not isinstance(claimed, str):
        return False
    result = {key: value for key, value in analysis.items() if key != "run_hash"}
    try:
        return compute_run_hash(canonical_input(scenario_doc), result) == claimed
    except Exception:
        return False


def reanalyze_matches(analysis, scenario_doc) -> bool:
    """True iff a fresh :func:`analyze` of ``scenario_doc`` yields the same hash.

    The second, independent leg of the round-trip check: the
    exported analysis is re-derived from the re-imported scenario
    and the two ``run_hash`` values are compared. Returns False
    for a non-dict analysis, a missing / non-string hash, or any
    mismatch.
    """
    if not isinstance(analysis, dict):
        return False
    claimed = analysis.get("run_hash")
    if not isinstance(claimed, str):
        return False
    try:
        return analyze(scenario_doc)["run_hash"] == claimed
    except Exception:
        return False


def verify_round_trip(scenario_text, analysis_text) -> dict:
    """§8.4 step 9 in one call: re-import + verify the hash.

    Loads the exported scenario JSON and the exported analysis
    JSON (both raise :class:`IoError` when unparsable or of the
    wrong schema), then checks the analysis hash two independent
    ways: recomputation from the re-imported scenario
    (:func:`verify_analysis_hash`) and fresh re-analysis
    (:func:`reanalyze_matches`). Returns the detail dict; the
    round trip verifies only when both legs agree.
    """
    scenario = load_edit_list(scenario_text)
    analysis = load_analysis(analysis_text)
    recomputed = verify_analysis_hash(analysis, scenario)
    reanalyzed = reanalyze_matches(analysis, scenario)
    scenario_id = scenario.get("id")
    return {
        "scenario_id": scenario_id if isinstance(scenario_id, str) else "",
        "analysis_run_hash": (
            analysis.get("run_hash")
            if isinstance(analysis.get("run_hash"), str)
            else None
        ),
        "hash_recomputed": recomputed,
        "hash_reanalyzed": reanalyzed,
        "verified": recomputed and reanalyzed,
    }
