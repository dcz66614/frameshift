"""T011: JSON import/export and Markdown witness report.

Covers frameshift.io (strict JSON import, scenario / analysis /
Markdown export, hash verification and the §8.4 step-9 round
trip) and the /api/export "scenario" format added in api.py.

Every exported field is checked against an independent
recomputation: the hash is rebuilt by hand with hashlib (not via
compute_run_hash), the Markdown is checked field by field against
a fresh analyze(), and the scenario round trip re-analyses the
re-imported text and compares run_hash values.
"""

import copy
import hashlib
import json
import unittest
from pathlib import Path

from frameshift.analyze import analyze, canonical_input
from frameshift.api import export_report, handle_request
from frameshift.canonical import CANONICAL_VERSION, canonical_json
from frameshift.io import (
    IoError,
    export_analysis_json,
    export_analysis_markdown,
    export_scenario_json,
    load_analysis,
    load_edit_list,
    parse_json_text,
    reanalyze_matches,
    render_markdown_report,
    verify_analysis_hash,
    verify_round_trip,
)

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"

# T008 frozen run hash for FS-025 (see evidence/handoffs/P017-T008).
FS025_RUN_HASH = (
    "sha256:bd341e0b956b2faf672220410251cef3caed299c9c91b63d8f7ca26352470d8c"
)


def load_fixture(fixture_id: str) -> dict:
    return json.loads((FIXTURES_DIR / f"{fixture_id}.json").read_text(encoding="utf-8"))


def fixture_text(fixture_id: str) -> str:
    return (FIXTURES_DIR / f"{fixture_id}.json").read_text(encoding="utf-8")


def post(path, doc, headers=None):
    body = doc if isinstance(doc, (bytes, str)) else json.dumps(doc).encode("utf-8")
    if isinstance(body, str):
        body = body.encode("utf-8")
    return handle_request("POST", path, body, headers or {"Host": "127.0.0.1:8765"})


def _hand_recomputed_hash(scenario_doc, analysis):
    """Rebuild run_hash with raw hashlib + plain json.dumps only.

    Deliberately does NOT call compute_run_hash / canonical_json,
    so the check is independent of the code under test: the hash
    document is {"algorithm_version": ..., "input": ...,
    "result": ...} serialized with sorted keys, no whitespace,
    UTF-8, then SHA-256.
    """
    result = {k: v for k, v in analysis.items() if k != "run_hash"}
    document = {
        "algorithm_version": CANONICAL_VERSION,
        "input": canonical_input(scenario_doc),
        "result": result,
    }
    text = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


class ParseJsonTextTests(unittest.TestCase):
    def test_valid_object_and_array(self):
        self.assertEqual(parse_json_text('{"a": 1}'), {"a": 1})
        self.assertEqual(parse_json_text("[1, 2]"), [1, 2])
        self.assertEqual(parse_json_text(b'{"a": 1}'), {"a": 1})

    def test_nan_and_infinity_rejected(self):
        for bad in ("NaN", "Infinity", "-Infinity", '{"a": NaN}', "[Infinity]"):
            with self.subTest(text=bad):
                with self.assertRaises(IoError) as ctx:
                    parse_json_text(bad)
                self.assertEqual(ctx.exception.code, "INVALID_JSON")

    def test_invalid_json_rejected(self):
        for bad in ("", "{", '{"a": }', "not json"):
            with self.subTest(text=bad):
                with self.assertRaises(IoError) as ctx:
                    parse_json_text(bad)
                self.assertEqual(ctx.exception.code, "INVALID_JSON")

    def test_non_utf8_bytes_rejected(self):
        with self.assertRaises(IoError) as ctx:
            parse_json_text(b"\xff\xfe{}")
        self.assertEqual(ctx.exception.code, "NOT_UTF8")

    def test_non_text_input_rejected(self):
        with self.assertRaises(IoError) as ctx:
            parse_json_text(42)
        self.assertEqual(ctx.exception.code, "INVALID_JSON")


class LoadEditListTests(unittest.TestCase):
    def test_fixture_loads(self):
        doc = load_edit_list(fixture_text("FS-025"))
        self.assertEqual(doc["id"], "FS-025")
        self.assertEqual(doc["schema"], "frameshift.edit-list/v1")

    def test_bytes_input_loads(self):
        doc = load_edit_list(fixture_text("FS-031").encode("utf-8"))
        self.assertEqual(doc["id"], "FS-031")

    def test_wrong_schema_rejected(self):
        doc = load_fixture("FS-025")
        doc["schema"] = "frameshift.analysis/v1"
        with self.assertRaises(IoError) as ctx:
            load_edit_list(json.dumps(doc))
        self.assertEqual(ctx.exception.code, "WRONG_SCHEMA")

    def test_missing_schema_rejected(self):
        doc = load_fixture("FS-025")
        del doc["schema"]
        with self.assertRaises(IoError) as ctx:
            load_edit_list(json.dumps(doc))
        self.assertEqual(ctx.exception.code, "WRONG_SCHEMA")

    def test_non_object_rejected(self):
        with self.assertRaises(IoError) as ctx:
            load_edit_list("[1, 2, 3]")
        self.assertEqual(ctx.exception.code, "NOT_A_DOCUMENT")

    def test_invalid_json_rejected(self):
        with self.assertRaises(IoError) as ctx:
            load_edit_list("{not json")
        self.assertEqual(ctx.exception.code, "INVALID_JSON")

    def test_analysis_json_is_not_an_edit_list(self):
        analysis_text = export_analysis_json(load_fixture("FS-025"))
        with self.assertRaises(IoError) as ctx:
            load_edit_list(analysis_text)
        self.assertEqual(ctx.exception.code, "WRONG_SCHEMA")


class LoadAnalysisTests(unittest.TestCase):
    def test_exported_analysis_loads(self):
        text = export_analysis_json(load_fixture("FS-025"))
        analysis = load_analysis(text)
        self.assertEqual(analysis["schema"], "frameshift.analysis/v1")
        self.assertEqual(analysis["run_hash"], FS025_RUN_HASH)

    def test_edit_list_is_not_an_analysis(self):
        with self.assertRaises(IoError) as ctx:
            load_analysis(fixture_text("FS-025"))
        self.assertEqual(ctx.exception.code, "WRONG_SCHEMA")


class ExportScenarioTests(unittest.TestCase):
    def setUp(self):
        self.fs025 = load_fixture("FS-025")

    def test_round_trip_reimports_to_same_document(self):
        exported = export_scenario_json(self.fs025)
        reimported = load_edit_list(exported)
        self.assertEqual(canonical_input(reimported), canonical_input(self.fs025))

    def test_round_trip_preserves_run_hash(self):
        exported = export_scenario_json(self.fs025)
        reimported = load_edit_list(exported)
        self.assertEqual(analyze(reimported)["run_hash"], FS025_RUN_HASH)

    def test_export_is_deterministic(self):
        self.assertEqual(export_scenario_json(self.fs025), export_scenario_json(self.fs025))

    def test_export_keeps_chinese_labels_literal(self):
        doc = copy.deepcopy(self.fs025)
        doc["segments"][0]["label"] = "开场"
        exported = export_scenario_json(doc)
        self.assertIn("开场", exported)
        self.assertNotIn("\\u5f00", exported)
        self.assertEqual(load_edit_list(exported)["segments"][0]["label"], "开场")

    def test_export_preserves_unconsumed_metadata(self):
        exported = export_scenario_json(self.fs025)
        reimported = load_edit_list(exported)
        self.assertEqual(reimported["source_kind"], "AI_GENERATED")
        self.assertEqual(reimported["title"], "source rate UNKNOWN, 1h, target 23.976")
        self.assertIn("expected", reimported)

    def test_float_document_round_trips_and_hashes_the_same(self):
        # A float cannot enter the canonical analysis, but the
        # scenario export is a faithful copy: it must still export,
        # re-import, and analyse to exactly the hash of analysing
        # the original document directly.
        doc = copy.deepcopy(self.fs025)
        doc["continuity_assertions"] = [
            {
                "id": "A001",
                "from_timecode": "00:00:00:00",
                "to_timecode": "00:00:00:01",
                "expected_picture_frame_step": 1.5,
            }
        ]
        exported = export_scenario_json(doc)
        reimported = load_edit_list(exported)
        self.assertEqual(
            analyze(reimported)["run_hash"], analyze(doc)["run_hash"]
        )
        self.assertEqual(analyze(doc)["status"], "INVALID_INPUT")

    def test_all_fixtures_round_trip_with_same_hash(self):
        for fixture_file in sorted(FIXTURES_DIR.glob("FS-*.json")):
            with self.subTest(fixture=fixture_file.name):
                doc = json.loads(fixture_file.read_text(encoding="utf-8"))
                exported = export_scenario_json(doc)
                reimported = load_edit_list(exported)
                self.assertEqual(
                    analyze(reimported)["run_hash"], analyze(doc)["run_hash"]
                )


class ExportAnalysisJsonTests(unittest.TestCase):
    def setUp(self):
        self.fs025 = load_fixture("FS-025")

    def test_export_parses_back_to_analyze_result(self):
        text = export_analysis_json(self.fs025)
        self.assertEqual(json.loads(text), analyze(self.fs025))

    def test_export_is_canonical_bytes(self):
        text = export_analysis_json(self.fs025)
        self.assertEqual(text, canonical_json(analyze(self.fs025)))

    def test_export_is_deterministic(self):
        self.assertEqual(
            export_analysis_json(self.fs025), export_analysis_json(self.fs025)
        )

    def test_hash_recomputable_by_hand_with_hashlib(self):
        text = export_analysis_json(self.fs025)
        analysis = json.loads(text)
        self.assertEqual(analysis["run_hash"], FS025_RUN_HASH)
        self.assertEqual(_hand_recomputed_hash(self.fs025, analysis), FS025_RUN_HASH)

    def test_hand_recomputation_for_all_fixtures(self):
        for fixture_file in sorted(FIXTURES_DIR.glob("FS-*.json")):
            with self.subTest(fixture=fixture_file.name):
                doc = json.loads(fixture_file.read_text(encoding="utf-8"))
                analysis = json.loads(export_analysis_json(doc))
                self.assertEqual(_hand_recomputed_hash(doc, analysis), analysis["run_hash"])


class RenderMarkdownTests(unittest.TestCase):
    def setUp(self):
        self.fs025 = load_fixture("FS-025")

    def test_fs025_report_contains_witness_hash_and_status(self):
        text = export_analysis_markdown(self.fs025)
        for expected in (
            "FS-025",
            "AMBIGUOUS",
            "86400000/1001",
            "86400/1",
            "86400/1001",
            "86313",
            FS025_RUN_HASH,
            "USER_VALUE_NOT_MEASURED",
        ):
            self.assertIn(expected, text)

    def test_fs025_report_contains_every_hypothesis_result_row(self):
        text = export_analysis_markdown(self.fs025)
        analysis = analyze(self.fs025)
        for hyp_id, hyp_result in analysis["results"].items():
            self.assertIn(f"`{hyp_id}`", text)
            self.assertIn(hyp_result["final_target_boundary"], text)
            for segment in hyp_result["segments"]:
                self.assertIn(segment["duration_seconds"], text)
                self.assertIn(segment["cumulative_target_boundary"], text)
                self.assertIn(str(segment["picture_frames"]), text)

    def test_fs025_report_marks_off_grid_rows(self):
        text = export_analysis_markdown(self.fs025)
        self.assertIn("OFF_GRID", text)
        self.assertIn("在网格上", text)

    def test_fs031_report_contains_continuity_steps(self):
        text = export_analysis_markdown(load_fixture("FS-031"))
        self.assertIn("LABEL_SKIP_ONLY", text)
        self.assertIn("A001", text)
        self.assertIn("实际步长 1", text)
        self.assertIn("预期步长 1", text)

    def test_report_is_deterministic(self):
        self.assertEqual(
            export_analysis_markdown(self.fs025),
            export_analysis_markdown(self.fs025),
        )

    def test_unambiguous_report_keeps_witness_section(self):
        # One fully-declared hypothesis: no witness exists, but the
        # section must still be rendered (never silently deleted).
        doc = {
            "schema": "frameshift.edit-list/v1",
            "id": "FS-UNAMBIG",
            "declarations": {
                "source_rate_hint": "24/1",
                "timecode_mode_hint": "NDF",
                "interval_convention_hint": "HALF_OPEN",
                "target_timeline_rate": "24/1",
            },
            "segments": [
                {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:01:00"}
            ],
            "continuity_assertions": [],
        }
        self.assertEqual(analyze(doc)["status"], "UNAMBIGUOUS_WITHIN_MODEL")
        text = export_analysis_markdown(doc)
        self.assertIn("## 最短漂移见证", text)
        self.assertIn("无漂移见证", text)
        self.assertNotIn("假设 A：", text)

    def test_invalid_input_report_keeps_witness_section_and_error(self):
        doc = copy.deepcopy(self.fs025)
        doc["segments"][0]["source_out"] = "99:99:99:99"
        text = export_analysis_markdown(doc)
        self.assertIn("INVALID_INPUT", text)
        self.assertIn("## 最短漂移见证", text)
        self.assertIn("无漂移见证", text)
        self.assertIn("错误码：", text)

    def test_report_matches_fresh_analysis_field_by_field(self):
        # Independent recomputation: every value the report shows
        # must equal a fresh analyze() of the same scenario.
        analysis = analyze(self.fs025)
        text = export_analysis_markdown(self.fs025)
        self.assertIn(f"合法假设数：{analysis['hypothesis_count']}", text)
        self.assertIn(f"剪辑段数：{analysis['segment_count']}", text)
        witness = analysis["shortest_witness"]
        self.assertIn(f"最短前缀剪辑数：{witness['prefix_segment_count']}", text)
        self.assertIn(f"剪辑段：{witness['segment_id']}", text)
        self.assertIn(f"假设 A：`{witness['hypothesis_a']}`", text)
        self.assertIn(f"假设 B：`{witness['hypothesis_b']}`", text)
        self.assertIn(f"目标边界 A：{witness['timeline_boundary_a']}", text)
        self.assertIn(f"目标边界 B：{witness['timeline_boundary_b']}", text)
        self.assertIn(f"差值：{witness['delta_target_frames']}", text)
        self.assertIn(
            f"最早不同画面帧：{witness['first_different_picture_frame']}", text
        )

    def test_report_carries_recomputation_note(self):
        text = export_analysis_markdown(self.fs025)
        self.assertIn("## 如何独立复算", text)
        self.assertIn(CANONICAL_VERSION, text)
        self.assertIn("frameshift.analyze.canonical_input", text)

    def test_render_uses_analysis_dict_only(self):
        # render_markdown_report takes an already-computed result;
        # it must not depend on the scenario document.
        text = render_markdown_report(analyze(self.fs025))
        self.assertIn(FS025_RUN_HASH, text)
        self.assertIn("86400000/1001", text)

    def test_pipe_in_segment_id_is_escaped_in_table(self):
        # FIX-T013 (R-10a): a segment id containing "|" must not break
        # the Markdown table structure — it is escaped to "\|".
        doc = copy.deepcopy(self.fs025)
        doc["segments"][0]["id"] = "C|001"
        text = export_analysis_markdown(doc)
        self.assertIn("C\\|001", text)
        self.assertNotIn("| C|001 |", text)


class VerifyHashTests(unittest.TestCase):
    def setUp(self):
        self.fs025 = load_fixture("FS-025")
        self.analysis = analyze(self.fs025)

    def test_genuine_analysis_verifies(self):
        self.assertTrue(verify_analysis_hash(self.analysis, self.fs025))
        self.assertTrue(reanalyze_matches(self.analysis, self.fs025))

    def test_tampered_fraction_fails(self):
        tampered = copy.deepcopy(self.analysis)
        tampered["results"]["24/1|NDF|HALF_OPEN"]["segments"][0][
            "cumulative_target_boundary"
        ] = "86400/1"
        # The recomputation leg catches a tampered result field (the
        # stored hash no longer covers the tampered result). The
        # re-analysis leg still passes here — the stored hash itself
        # is genuine, so a fresh analysis yields the same hash. The
        # two legs are complementary by design: recomputation binds
        # the hash to the exported fields, re-analysis binds it to
        # the scenario.
        self.assertFalse(verify_analysis_hash(tampered, self.fs025))
        self.assertTrue(reanalyze_matches(tampered, self.fs025))

    def test_tampered_witness_fails(self):
        tampered = copy.deepcopy(self.analysis)
        tampered["shortest_witness"]["first_different_picture_frame"] = 1
        self.assertFalse(verify_analysis_hash(tampered, self.fs025))

    def test_tampered_run_hash_fails(self):
        tampered = copy.deepcopy(self.analysis)
        tampered["run_hash"] = "sha256:" + "0" * 64
        self.assertFalse(verify_analysis_hash(tampered, self.fs025))
        self.assertFalse(reanalyze_matches(tampered, self.fs025))

    def test_missing_run_hash_fails(self):
        tampered = copy.deepcopy(self.analysis)
        del tampered["run_hash"]
        self.assertFalse(verify_analysis_hash(tampered, self.fs025))
        self.assertFalse(reanalyze_matches(tampered, self.fs025))

    def test_wrong_scenario_fails(self):
        self.assertFalse(verify_analysis_hash(self.analysis, load_fixture("FS-031")))
        self.assertFalse(reanalyze_matches(self.analysis, load_fixture("FS-031")))

    def test_non_dict_analysis_fails(self):
        self.assertFalse(verify_analysis_hash("not a dict", self.fs025))
        self.assertFalse(reanalyze_matches(None, self.fs025))

    def test_float_smuggled_into_analysis_fails(self):
        tampered = copy.deepcopy(self.analysis)
        tampered["results"]["24/1|NDF|HALF_OPEN"]["segments"][0][
            "cumulative_target_boundary"
        ] = 86400.5
        self.assertFalse(verify_analysis_hash(tampered, self.fs025))

    def test_verify_round_trip_on_exported_texts(self):
        scenario_text = export_scenario_json(self.fs025)
        analysis_text = export_analysis_json(self.fs025)
        detail = verify_round_trip(scenario_text, analysis_text)
        self.assertTrue(detail["verified"])
        self.assertTrue(detail["hash_recomputed"])
        self.assertTrue(detail["hash_reanalyzed"])
        self.assertEqual(detail["scenario_id"], "FS-025")
        self.assertEqual(detail["analysis_run_hash"], FS025_RUN_HASH)

    def test_verify_round_trip_rejects_tampered_analysis(self):
        scenario_text = export_scenario_json(self.fs025)
        tampered = copy.deepcopy(self.analysis)
        tampered["shortest_witness"]["delta_target_frames"] = "1/1"
        detail = verify_round_trip(scenario_text, json.dumps(tampered))
        self.assertFalse(detail["verified"])
        self.assertFalse(detail["hash_recomputed"])
        # The stored hash itself is genuine, so re-analysis still
        # matches; only the recomputation leg binds the hash to the
        # exported fields, and it fails — that is what rejects the
        # tampered export.
        self.assertTrue(detail["hash_reanalyzed"])

    def test_verify_round_trip_rejects_unparsable_input(self):
        with self.assertRaises(IoError):
            verify_round_trip("{not json", export_analysis_json(self.fs025))
        with self.assertRaises(IoError):
            verify_round_trip(
                export_scenario_json(self.fs025), fixture_text("FS-025")
            )


class ApiExportScenarioTests(unittest.TestCase):
    def setUp(self):
        self.fs025 = load_fixture("FS-025")

    def test_export_scenario_returns_original_document(self):
        status, content_type, body = post(
            "/api/export", {"document": self.fs025, "format": "scenario"}
        )
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        reimported = load_edit_list(body.decode("utf-8"))
        self.assertEqual(canonical_input(reimported), canonical_input(self.fs025))

    def test_export_scenario_via_query_param(self):
        status, _, body = handle_request(
            "POST",
            "/api/export?format=scenario",
            json.dumps(self.fs025).encode("utf-8"),
            {"Host": "127.0.0.1:8765"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(load_edit_list(body.decode("utf-8"))["id"], "FS-025")

    def test_exported_scenario_reanalyzes_to_same_hash(self):
        _, _, body = post("/api/export", {"document": self.fs025, "format": "scenario"})
        reimported = load_edit_list(body.decode("utf-8"))
        status, _, analysis_body = post("/api/analyze", reimported)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(analysis_body)["run_hash"], FS025_RUN_HASH)

    def test_export_json_and_markdown_still_work(self):
        status, _, body = post("/api/export", {"document": self.fs025, "format": "json"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["run_hash"], FS025_RUN_HASH)
        status, content_type, body = post(
            "/api/export", {"document": self.fs025, "format": "markdown"}
        )
        self.assertEqual(status, 200)
        self.assertIn("text/markdown", content_type)
        text = body.decode("utf-8")
        self.assertIn("## 各假设结果", text)
        self.assertIn("## 最短漂移见证", text)
        self.assertIn(FS025_RUN_HASH, text)

    def test_export_scenario_of_invalid_input_still_exports(self):
        doc = copy.deepcopy(self.fs025)
        doc["segments"][0]["source_out"] = "99:99:99:99"
        status, _, body = post("/api/export", {"document": doc, "format": "scenario"})
        self.assertEqual(status, 200)
        self.assertEqual(load_edit_list(body.decode("utf-8"))["id"], "FS-025")
        status, _, body = post("/api/export", {"document": doc, "format": "json"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "INVALID_INPUT")


if __name__ == "__main__":
    unittest.main()
