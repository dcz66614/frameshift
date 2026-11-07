"""T008 canonical output and SHA-256 tests (PROJECT_BOOK §7.1 / §8.2).

The canonical contract under test:

- Integers are JSON numbers; exact times are never JSON numbers:
  a ``Fraction`` serializes as the normalized
  ``"numerator/denominator"`` string (denominator 1 included);
  floats are rejected outright — no inexact decimal may enter a
  canonical document, not even as a hash input.
- Canonical JSON has stable key order, no whitespace differences
  and literal UTF-8, so the same document always produces the
  same bytes regardless of dict insertion order.
- ``run_hash`` covers exactly the normalized input, the algorithm
  version and the normalized result (without ``run_hash`` itself)
  — no wall-clock time, no random run id, no UI state — and is
  recomputable from the input and the result alone.
- :func:`frameshift.analyze.analyze` wires T002-T007 together:
  enumeration + witness + continuity into one
  ``frameshift.analysis/v1`` dict with ``user_value_status`` and
  ``run_hash``; malformed input (missing hint / segment field,
  missing or unsupported target, malformed assertion) maps to
  ``INVALID_INPUT`` instead of leaking an exception.
- All 40 frozen fixtures recomputed with the Python core only
  match their frozen expectation field-for-field (status,
  hypothesis ids, results, shortest witness, continuity
  findings, warnings, error code — under the frozen S0
  error-code equivalence for skipped DF labels).

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_canonical*.py" -v
"""

import hashlib
import json
import os
import re
import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift.analyze import analyze, canonical_input  # noqa: E402
from frameshift.canonical import (  # noqa: E402
    ANALYSIS_SCHEMA,
    CANONICAL_VERSION,
    EDIT_LIST_SCHEMA,
    USER_VALUE_STATUS,
    CanonicalError,
    canonical_bytes,
    canonical_json,
    canonicalize,
    compute_run_hash,
    fraction_str,
    sha256_hex,
)

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures"
SRC_DIR = Path(__file__).resolve().parents[2] / "src_py" / "frameshift"

# Frozen S0 error-code equivalence (evidence/s0/oracle-report.md §6):
# the Oracle reports a skipped DF label as INVALID_DF_LABEL, while
# the frozen T002 Python core raises InvalidTimecodeError (code
# INVALID_TIMECODE) for the same condition. Only this comparison
# translates the code; the analysis itself never remaps it.
ERROR_CODE_EQUIVALENTS = {"INVALID_DF_LABEL": {"INVALID_TIMECODE"}}


def _load_fixture(fixture_id):
    return json.loads((FIXTURE_DIR / f"{fixture_id}.json").read_text(encoding="utf-8"))


def _fs025_doc():
    return _load_fixture("FS-025")


class TestFractionStrings(unittest.TestCase):
    def test_fraction_str_integer_carries_denominator(self):
        self.assertEqual(fraction_str(Fraction(86400, 1)), "86400/1")
        self.assertEqual(fraction_str(Fraction(0, 1)), "0/1")

    def test_fraction_str_reduces(self):
        self.assertEqual(fraction_str(Fraction(18018, 5)), "18018/5")
        self.assertEqual(fraction_str(Fraction(4, 2)), "2/1")
        self.assertEqual(fraction_str(Fraction(-3, 6)), "-1/2")

    def test_fraction_str_rejects_non_fraction(self):
        for bad in (86400, 86400.0, "86400/1", None):
            with self.assertRaises(CanonicalError):
                fraction_str(bad)


class TestCanonicalize(unittest.TestCase):
    def test_passthrough_types(self):
        self.assertIsNone(canonicalize(None))
        self.assertIs(canonicalize(True), True)
        self.assertIs(canonicalize(False), False)
        self.assertEqual(canonicalize(42), 42)
        self.assertEqual(canonicalize("C001"), "C001")

    def test_int_is_not_bool_confused(self):
        # A bool stays a bool; an int stays an int.
        self.assertIsInstance(canonicalize(True), bool)
        self.assertIsInstance(canonicalize(1), int)
        self.assertNotIsInstance(canonicalize(1), bool)

    def test_fraction_becomes_normalized_string(self):
        self.assertEqual(canonicalize(Fraction(86400000, 1001)), "86400000/1001")
        self.assertEqual(canonicalize(Fraction(7, 1)), "7/1")

    def test_nested_structures(self):
        value = {
            "boundary": Fraction(1000, 1001),
            "segments": [{"id": "C001", "frames": 24}],
            "off_grid": True,
        }
        self.assertEqual(
            canonicalize(value),
            {
                "boundary": "1000/1001",
                "segments": [{"id": "C001", "frames": 24}],
                "off_grid": True,
            },
        )

    def test_tuple_becomes_list(self):
        self.assertEqual(canonicalize((1, Fraction(1, 2))), [1, "1/2"])

    def test_rejects_float_anywhere(self):
        for bad in (1.5, 0.1, float("nan"), float("inf")):
            with self.assertRaises(CanonicalError):
                canonicalize(bad)
        with self.assertRaises(CanonicalError):
            canonicalize({"duration_seconds": 3603.6})
        with self.assertRaises(CanonicalError):
            canonicalize([1, 2.5])

    def test_rejects_non_string_keys(self):
        with self.assertRaises(CanonicalError):
            canonicalize({1: "one"})
        with self.assertRaises(CanonicalError):
            canonicalize({("a", "b"): 1})

    def test_rejects_other_types(self):
        for bad in ({1, 2}, object(), b"bytes"):
            with self.assertRaises(CanonicalError):
                canonicalize(bad)

    def test_idempotent(self):
        value = {"b": [Fraction(3, 2), {"a": 1}], "c": None}
        once = canonicalize(value)
        self.assertEqual(canonicalize(once), once)

    def test_canonical_error_is_not_a_frameshift_error(self):
        # A serialization failure must never be caught by the
        # analysis layer's INVALID_INPUT mapping (different class).
        from frameshift.rates import FrameShiftError

        self.assertFalse(issubclass(CanonicalError, FrameShiftError))


class TestCanonicalJson(unittest.TestCase):
    def test_sorts_keys_and_removes_whitespace(self):
        self.assertEqual(
            canonical_json({"b": 1, "a": {"d": 4, "c": 3}}),
            '{"a":{"c":3,"d":4},"b":1}',
        )

    def test_dict_insertion_order_is_irrelevant(self):
        first = {"status": "AMBIGUOUS", "hypothesis_count": 7, "schema": ANALYSIS_SCHEMA}
        second = {"schema": ANALYSIS_SCHEMA, "hypothesis_count": 7, "status": "AMBIGUOUS"}
        self.assertEqual(canonical_json(first), canonical_json(second))

    def test_keeps_unicode_literal(self):
        text = canonical_json({"label": "开场"})
        self.assertIn('"开场"', text)
        self.assertNotIn("\\u", text)
        self.assertEqual(canonical_bytes({"label": "开场"}), text.encode("utf-8"))

    def test_exact_times_are_strings_not_numbers(self):
        text = canonical_json({"boundary": Fraction(86400, 1), "frames": 86400})
        self.assertIn('"boundary":"86400/1"', text)
        self.assertIn('"frames":86400', text)
        self.assertNotIn("86400.0", text)

    def test_sha256_hex_known_vectors(self):
        self.assertEqual(
            sha256_hex(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        )
        self.assertEqual(
            sha256_hex(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )
        self.assertEqual(sha256_hex(b"abc"), hashlib.sha256(b"abc").hexdigest())

    def test_sha256_hex_rejects_text(self):
        with self.assertRaises(CanonicalError):
            sha256_hex("abc")


class TestComputeRunHash(unittest.TestCase):
    def test_format(self):
        digest = compute_run_hash({"schema": EDIT_LIST_SCHEMA}, {"status": "AMBIGUOUS"})
        self.assertTrue(digest.startswith("sha256:"))
        self.assertRegex(digest, r"^sha256:[0-9a-f]{64}$")

    def test_recomputable_by_hand(self):
        # Independent recomputation with hashlib only: rebuild the
        # hash document exactly as documented and compare.
        canonical_in = {"schema": EDIT_LIST_SCHEMA, "scenario_id": "FS-025"}
        result = {"status": "AMBIGUOUS", "hypothesis_count": 7}
        expected_doc = {
            "algorithm_version": CANONICAL_VERSION,
            "input": canonical_in,
            "result": result,
        }
        expected = "sha256:" + hashlib.sha256(
            json.dumps(
                expected_doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8")
        ).hexdigest()
        self.assertEqual(compute_run_hash(canonical_in, result), expected)

    def test_changes_with_input(self):
        base = compute_run_hash({"rate": "24/1"}, {"status": "AMBIGUOUS"})
        self.assertNotEqual(base, compute_run_hash({"rate": "24000/1001"}, {"status": "AMBIGUOUS"}))

    def test_changes_with_result(self):
        base = compute_run_hash({"rate": "24/1"}, {"status": "AMBIGUOUS"})
        self.assertNotEqual(
            base, compute_run_hash({"rate": "24/1"}, {"status": "UNAMBIGUOUS_WITHIN_MODEL"})
        )

    def test_changes_with_algorithm_version(self):
        # The version is part of the hashed document: the same
        # input/result under a different version hashes differently.
        doc_a = {
            "algorithm_version": CANONICAL_VERSION,
            "input": {"rate": "24/1"},
            "result": {"status": "AMBIGUOUS"},
        }
        doc_b = dict(doc_a, algorithm_version="frameshift.canonical/v2")
        self.assertNotEqual(
            sha256_hex(canonical_bytes(doc_a)), sha256_hex(canonical_bytes(doc_b))
        )

    def test_deterministic(self):
        first = compute_run_hash({"a": [1, Fraction(1, 2)]}, {"b": {"c": 3}})
        second = compute_run_hash({"a": [1, Fraction(1, 2)]}, {"b": {"c": 3}})
        self.assertEqual(first, second)


class TestCanonicalInput(unittest.TestCase):
    def test_normalizes_display_name_rate_hint(self):
        doc = _fs025_doc()
        doc["declarations"] = dict(doc["declarations"], source_rate_hint="29.97")
        normalized = canonical_input(doc)
        self.assertEqual(normalized["declarations"]["source_rate_hint"], "30000/1001")

    def test_drops_unconsumed_metadata(self):
        doc = _fs025_doc()
        normalized = canonical_input(doc)
        self.assertEqual(
            set(normalized),
            {"schema", "scenario_id", "declarations", "segments", "continuity_assertions"},
        )
        self.assertNotIn("expected", normalized)
        self.assertNotIn("notes", normalized)
        self.assertNotIn("title", normalized)
        self.assertNotIn("source_kind", normalized)

    def test_segments_keep_only_contract_fields_in_order(self):
        doc = _fs025_doc()
        doc["segments"] = [
            {"id": "C002", "label": "第二段", "source_in": "00:00:00:00", "source_out": "00:00:01:00"},
            {"id": "C001", "source_in": "00:00:01:00", "source_out": "00:00:02:00"},
        ]
        normalized = canonical_input(doc)
        self.assertEqual(
            normalized["segments"],
            [
                {"id": "C002", "source_in": "00:00:00:00", "source_out": "00:00:01:00"},
                {"id": "C001", "source_in": "00:00:01:00", "source_out": "00:00:02:00"},
            ],
        )

    def test_non_dict_doc_has_stable_shape(self):
        normalized = canonical_input("not a dict")
        self.assertEqual(
            normalized,
            {
                "schema": None,
                "scenario_id": None,
                "declarations": None,
                "segments": [],
                "continuity_assertions": [],
            },
        )

    def test_malformed_values_sanitize_deterministically(self):
        # A float step is malformed input, but the hash input must
        # still be canonicalizable and stable across runs.
        doc = _fs025_doc()
        doc["continuity_assertions"] = [
            {"id": "A001", "from_timecode": "00:00:00:00", "to_timecode": "00:00:00:01",
             "expected_picture_frame_step": 1.5}
        ]
        first = canonical_input(doc)
        second = canonical_input(doc)
        self.assertEqual(first, second)
        canonical_json(first)  # must not raise
        self.assertIn("<float:1.5>", canonical_json(first))


class TestAnalyzeOutput(unittest.TestCase):
    def test_fs025_full_output_matches_frozen_expected(self):
        doc = _fs025_doc()
        out = analyze(doc)
        expected = doc["expected"]
        self.assertEqual(out["schema"], ANALYSIS_SCHEMA)
        self.assertEqual(out["scenario_id"], "FS-025")
        self.assertEqual(out["status"], expected["status"])
        self.assertEqual(out["user_value_status"], USER_VALUE_STATUS)
        self.assertEqual(out["hypothesis_count"], expected["hypothesis_count"])
        self.assertEqual(
            [h["id"] for h in out["valid_hypotheses"]], expected["hypothesis_ids"]
        )
        self.assertEqual(out["error_code"], expected["error_code"])
        self.assertEqual(out["results"], expected["results"])
        self.assertEqual(out["shortest_witness"], expected["shortest_witness"])
        self.assertEqual(out["continuity_findings"], expected["continuity_findings"])
        self.assertEqual(out["warnings"], expected["warnings"])
        self.assertEqual(out["segment_count"], 1)
        self.assertEqual(out["excluded_hypotheses"], [])
        self.assertRegex(out["run_hash"], r"^sha256:[0-9a-f]{64}$")

    def test_output_field_set_is_exactly_documented(self):
        out = analyze(_fs025_doc())
        self.assertEqual(
            set(out),
            {
                "schema", "scenario_id", "status", "user_value_status",
                "hypothesis_count", "valid_hypotheses", "error_code",
                "results", "shortest_witness", "continuity_findings",
                "warnings", "segment_count", "excluded_hypotheses",
                "run_hash",
            },
        )

    def test_valid_hypotheses_shape_and_order(self):
        out = analyze(_fs025_doc())
        for entry in out["valid_hypotheses"]:
            self.assertEqual(set(entry), {"id", "rate", "mode", "endpoint"})
        ids = [entry["id"] for entry in out["valid_hypotheses"]]
        self.assertEqual(ids, sorted(ids))

    def test_all_40_fixtures_match_frozen_expected(self):
        failures = []
        for path in sorted(FIXTURE_DIR.glob("FS-*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            expected = doc["expected"]
            out = analyze(doc)
            errors = []
            if out["status"] != expected["status"]:
                errors.append(f"status {out['status']} != {expected['status']}")
            if out["hypothesis_count"] != expected["hypothesis_count"]:
                errors.append(
                    f"count {out['hypothesis_count']} != {expected['hypothesis_count']}"
                )
            if [h["id"] for h in out["valid_hypotheses"]] != expected.get("hypothesis_ids"):
                errors.append("hypothesis ids differ")
            if out["results"] != expected.get("results"):
                errors.append("results differ")
            if out["shortest_witness"] != expected.get("shortest_witness"):
                errors.append("shortest_witness differ")
            if out["continuity_findings"] != expected.get("continuity_findings"):
                errors.append("continuity_findings differ")
            if out["warnings"] != expected.get("warnings"):
                errors.append(f"warnings {out['warnings']} != {expected.get('warnings')}")
            code, expected_code = out["error_code"], expected.get("error_code")
            if not (
                code == expected_code
                or code in ERROR_CODE_EQUIVALENTS.get(expected_code, set())
            ):
                errors.append(f"error_code {code} != {expected_code}")
            if out["user_value_status"] != USER_VALUE_STATUS:
                errors.append("user_value_status missing")
            if not re.match(r"^sha256:[0-9a-f]{64}$", out["run_hash"]):
                errors.append("run_hash malformed")
            if errors:
                failures.append(f"{doc['id']}: {'; '.join(errors)}")
        self.assertEqual(failures, [], msg="\n".join(failures))

    def test_fs029_off_grid_exact_fraction_not_rounded(self):
        out = analyze(_load_fixture("FS-029"))
        self.assertEqual(out["status"], "UNAMBIGUOUS_WITHIN_MODEL")
        result = out["results"]["24/1|NDF|HALF_OPEN"]
        self.assertEqual(
            result["segments"][0]["cumulative_target_boundary"], "1000/1001"
        )
        self.assertTrue(result["segments"][0]["off_grid"])
        self.assertIsNone(out["shortest_witness"])

    def test_fs037_exact_target_fraction(self):
        # 25 fps, one second, target 29.97: a single hypothesis,
        # but the target boundary is the exact fraction 30000/1001
        # (off-grid), never rounded.
        out = analyze(_load_fixture("FS-037"))
        self.assertEqual(out["status"], "UNAMBIGUOUS_WITHIN_MODEL")
        result = out["results"]["25/1|NDF|HALF_OPEN"]
        self.assertEqual(result["segments"][0]["cumulative_target_boundary"], "30000/1001")
        self.assertTrue(result["segments"][0]["off_grid"])

    def test_fs031_continuity_label_skip_only(self):
        out = analyze(_load_fixture("FS-031"))
        self.assertEqual(out["status"], "UNAMBIGUOUS_WITHIN_MODEL")
        self.assertEqual(
            out["continuity_findings"],
            [
                {
                    "id": "A001",
                    "hypothesis_id": "30000/1001|DF|HALF_OPEN",
                    "classification": "LABEL_SKIP_ONLY",
                    "actual_picture_frame_step": 1,
                    "expected_picture_frame_step": 1,
                    "missing_picture_frames": 0,
                    "label_skip_labels": 2,
                }
            ],
        )
        self.assertIsNone(out["shortest_witness"])

    def test_fs033_59_94_pair_label_skip_only(self):
        out = analyze(_load_fixture("FS-033"))
        self.assertEqual(
            out["continuity_findings"][0]["classification"], "LABEL_SKIP_ONLY"
        )
        self.assertEqual(
            out["continuity_findings"][0]["actual_picture_frame_step"], 2
        )

    def test_continuity_findings_per_surviving_hypothesis(self):
        # UNKNOWN mode, one DF minute-boundary assertion: the DF
        # hypothesis sees a label skip, the NDF hypothesis sees a
        # real gap against the same assertion.
        doc = {
            "schema": EDIT_LIST_SCHEMA,
            "id": "T008-CONT-001",
            "declarations": {
                "source_rate_hint": "30000/1001",
                "timecode_mode_hint": "UNKNOWN",
                "interval_convention_hint": "HALF_OPEN",
                "target_timeline_rate": "30000/1001",
            },
            "segments": [
                {"id": "C001", "source_in": "00:00:59;29", "source_out": "00:01:00;02"}
            ],
            "continuity_assertions": [
                {
                    "id": "A001",
                    "from_timecode": "00:00:59;29",
                    "to_timecode": "00:01:00;02",
                    "expected_picture_frame_step": 1,
                }
            ],
        }
        out = analyze(doc)
        self.assertEqual(out["hypothesis_count"], 2)
        by_hypothesis = {
            finding["hypothesis_id"]: finding["classification"]
            for finding in out["continuity_findings"]
        }
        self.assertEqual(
            by_hypothesis,
            {
                "30000/1001|DF|HALF_OPEN": "LABEL_SKIP_ONLY",
                "30000/1001|NDF|HALF_OPEN": "ACTUAL_FRAME_GAP",
            },
        )

    def test_excluded_hypothesis_is_recorded_not_hidden(self):
        # 00:01:00;00 is a skipped DF label but a legal NDF label:
        # the DF hypothesis is excluded, the NDF one survives.
        doc = {
            "schema": EDIT_LIST_SCHEMA,
            "id": "T008-EXCL-001",
            "declarations": {
                "source_rate_hint": "30000/1001",
                "timecode_mode_hint": "UNKNOWN",
                "interval_convention_hint": "HALF_OPEN",
                "target_timeline_rate": "30000/1001",
            },
            "segments": [
                {"id": "C001", "source_in": "00:01:00;00", "source_out": "00:01:00;05"}
            ],
            "continuity_assertions": [],
        }
        out = analyze(doc)
        self.assertEqual(out["status"], "UNAMBIGUOUS_WITHIN_MODEL")
        self.assertEqual(out["hypothesis_count"], 1)
        self.assertEqual(
            [h["id"] for h in out["valid_hypotheses"]],
            ["30000/1001|NDF|HALF_OPEN"],
        )
        self.assertEqual(len(out["excluded_hypotheses"]), 1)
        self.assertEqual(
            out["excluded_hypotheses"][0]["hypothesis_id"],
            "30000/1001|DF|HALF_OPEN",
        )
        self.assertEqual(out["excluded_hypotheses"][0]["error_code"], "INVALID_TIMECODE")
        self.assertIsNone(out["shortest_witness"])

    def test_no_valid_hypothesis(self):
        doc = {
            "schema": EDIT_LIST_SCHEMA,
            "id": "T008-NVH-001",
            "declarations": {
                "source_rate_hint": "24000/1001",
                "timecode_mode_hint": "DF",
                "interval_convention_hint": "HALF_OPEN",
                "target_timeline_rate": "24/1",
            },
            "segments": [
                {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:01:00"}
            ],
            "continuity_assertions": [],
        }
        out = analyze(doc)
        self.assertEqual(out["status"], "NO_VALID_HYPOTHESIS")
        self.assertEqual(out["error_code"], "DECLARATION_CONFLICT")
        self.assertEqual(out["hypothesis_count"], 0)
        self.assertEqual(out["results"], {})
        self.assertIsNone(out["shortest_witness"])
        self.assertRegex(out["run_hash"], r"^sha256:[0-9a-f]{64}$")

    def test_bounded_incomplete_501_segments(self):
        doc = _fs025_doc()
        doc["segments"] = [
            {"id": f"C{i:03d}", "source_in": "00:00:00:00", "source_out": "00:00:00:01"}
            for i in range(501)
        ]
        out = analyze(doc)
        self.assertEqual(out["status"], "BOUNDED_INCOMPLETE")
        self.assertEqual(out["error_code"], "SEGMENT_LIMIT_EXCEEDED")
        self.assertEqual(out["segment_count"], 501)
        self.assertEqual(out["hypothesis_count"], 0)

    def test_500_segments_allowed(self):
        doc = {
            "schema": EDIT_LIST_SCHEMA,
            "id": "T008-500-001",
            "declarations": {
                "source_rate_hint": "24/1",
                "timecode_mode_hint": "NDF",
                "interval_convention_hint": "HALF_OPEN",
                "target_timeline_rate": "24/1",
            },
            "segments": [
                {"id": f"C{i:03d}", "source_in": "00:00:00:00", "source_out": "00:00:00:01"}
                for i in range(500)
            ],
            "continuity_assertions": [],
        }
        out = analyze(doc)
        self.assertEqual(out["status"], "UNAMBIGUOUS_WITHIN_MODEL")
        self.assertEqual(out["segment_count"], 500)
        self.assertEqual(out["hypothesis_count"], 1)
        self.assertEqual(
            out["results"]["24/1|NDF|HALF_OPEN"]["total_picture_frames"], 500
        )

    def test_analyze_output_is_json_ready(self):
        # No Fraction (or any non-JSON value) survives into the
        # returned dict: it must round-trip through canonical JSON.
        out = analyze(_fs025_doc())
        text = canonical_json(out)
        self.assertEqual(json.loads(text), out)

        def _scan(value):
            self.assertNotIsInstance(value, Fraction)
            if isinstance(value, dict):
                for item in value.values():
                    _scan(item)
            elif isinstance(value, list):
                for item in value:
                    _scan(item)

        _scan(out)


class TestInvalidInputMapping(unittest.TestCase):
    def _base_doc(self):
        return {
            "schema": EDIT_LIST_SCHEMA,
            "id": "T008-INV-001",
            "declarations": {
                "source_rate_hint": "UNKNOWN",
                "timecode_mode_hint": "UNKNOWN",
                "interval_convention_hint": "HALF_OPEN",
                "target_timeline_rate": "24000/1001",
            },
            "segments": [
                {"id": "C001", "source_in": "00:00:00:00", "source_out": "01:00:00:00"}
            ],
            "continuity_assertions": [],
        }

    def _assert_invalid(self, doc, error_code):
        out = analyze(doc)
        self.assertEqual(out["status"], "INVALID_INPUT")
        self.assertEqual(out["error_code"], error_code)
        self.assertEqual(out["hypothesis_count"], 0)
        self.assertEqual(out["results"], {})
        self.assertIsNone(out["shortest_witness"])
        self.assertEqual(out["user_value_status"], USER_VALUE_STATUS)
        self.assertRegex(out["run_hash"], r"^sha256:[0-9a-f]{64}$")
        return out

    def test_missing_hint_key(self):
        doc = self._base_doc()
        del doc["declarations"]["source_rate_hint"]
        self._assert_invalid(doc, "INVALID_DECLARATION")

    def test_missing_segment_field(self):
        doc = self._base_doc()
        del doc["segments"][0]["source_out"]
        self._assert_invalid(doc, "INVALID_WITNESS_INPUT")

    def test_missing_target(self):
        doc = self._base_doc()
        del doc["declarations"]["target_timeline_rate"]
        self._assert_invalid(doc, "TARGET_RATE_REQUIRED")

    def test_unsupported_target(self):
        doc = self._base_doc()
        doc["declarations"]["target_timeline_rate"] = "30/1"
        self._assert_invalid(doc, "TARGET_RATE_REQUIRED")

    def test_display_name_target_is_rejected(self):
        # The target gate is the Oracle's exact-id membership test:
        # a display name such as "29.97" is not a canonical rate id.
        doc = self._base_doc()
        doc["declarations"]["target_timeline_rate"] = "29.97"
        self._assert_invalid(doc, "TARGET_RATE_REQUIRED")

    def test_wrong_schema(self):
        # The Oracle's frozen error code for this branch.
        doc = self._base_doc()
        doc["schema"] = "frameshift.edit-list/v2"
        self._assert_invalid(doc, "INVALID_TIMECODE")

    def test_missing_schema(self):
        doc = self._base_doc()
        del doc["schema"]
        self._assert_invalid(doc, "INVALID_TIMECODE")

    def test_non_dict_doc(self):
        out = analyze("not a dict")
        self.assertEqual(out["status"], "INVALID_INPUT")
        self.assertEqual(out["error_code"], "INVALID_TIMECODE")
        self.assertEqual(out["scenario_id"], "")
        self.assertEqual(out["segment_count"], 0)
        self.assertRegex(out["run_hash"], r"^sha256:[0-9a-f]{64}$")

    def test_missing_declarations(self):
        doc = self._base_doc()
        del doc["declarations"]
        self._assert_invalid(doc, "TARGET_RATE_REQUIRED")

    def test_malformed_assertion_missing_step(self):
        doc = self._base_doc()
        doc["continuity_assertions"] = [
            {"id": "A001", "from_timecode": "00:00:00:00", "to_timecode": "00:00:00:01"}
        ]
        self._assert_invalid(doc, "INVALID_CONTINUITY_ASSERTION")

    def test_malformed_assertion_float_step(self):
        doc = self._base_doc()
        doc["continuity_assertions"] = [
            {
                "id": "A001",
                "from_timecode": "00:00:00:00",
                "to_timecode": "00:00:00:01",
                "expected_picture_frame_step": 1.5,
            }
        ]
        self._assert_invalid(doc, "INVALID_CONTINUITY_ASSERTION")

    def test_all_hypotheses_parse_fail_is_invalid_input(self):
        # Every hypothesis fails on the same labels: the input
        # itself is bad (FF=99 under every rate/mode).
        doc = self._base_doc()
        doc["segments"] = [
            {"id": "C001", "source_in": "00:00:00:99", "source_out": "00:00:01:00"}
        ]
        out = analyze(doc)
        self.assertEqual(out["status"], "INVALID_INPUT")
        self.assertEqual(out["error_code"], "INVALID_TIMECODE")
        self.assertEqual(out["hypothesis_count"], 0)


class TestRunHashDeterminism(unittest.TestCase):
    def test_100_runs_identical(self):
        # Same input 100 times: identical canonical JSON and hash
        # (no wall-clock time, no random run id in the hash input).
        for fixture_id in ("FS-025", "FS-029", "FS-031"):
            doc = _load_fixture(fixture_id)
            hashes = {analyze(doc)["run_hash"] for _ in range(100)}
            self.assertEqual(len(hashes), 1, msg=fixture_id)
            texts = {canonical_json(analyze(doc)) for _ in range(10)}
            self.assertEqual(len(texts), 1, msg=fixture_id)

    def test_hash_sensitive_to_rate_hint(self):
        doc = _fs025_doc()
        base = analyze(doc)["run_hash"]
        doc["declarations"] = dict(doc["declarations"], source_rate_hint="24/1")
        self.assertNotEqual(analyze(doc)["run_hash"], base)

    def test_hash_sensitive_to_endpoint_hint(self):
        doc = _fs025_doc()
        base = analyze(doc)["run_hash"]
        doc["declarations"] = dict(doc["declarations"], interval_convention_hint="CLOSED")
        self.assertNotEqual(analyze(doc)["run_hash"], base)

    def test_hash_sensitive_to_target_rate(self):
        doc = _fs025_doc()
        base = analyze(doc)["run_hash"]
        doc["declarations"] = dict(doc["declarations"], target_timeline_rate="24/1")
        self.assertNotEqual(analyze(doc)["run_hash"], base)

    def test_hash_sensitive_to_segment_label(self):
        doc = _fs025_doc()
        base = analyze(doc)["run_hash"]
        doc["segments"] = [
            {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:30:00:00"}
        ]
        self.assertNotEqual(analyze(doc)["run_hash"], base)

    def test_hash_sensitive_to_scenario_id(self):
        doc = _fs025_doc()
        base = analyze(doc)["run_hash"]
        doc["id"] = "FS-025-X"
        self.assertNotEqual(analyze(doc)["run_hash"], base)

    def test_hash_sensitive_to_assertion(self):
        doc = _load_fixture("FS-031")
        base = analyze(doc)["run_hash"]
        doc["continuity_assertions"] = [
            dict(doc["continuity_assertions"][0], expected_picture_frame_step=2)
        ]
        self.assertNotEqual(analyze(doc)["run_hash"], base)

    def test_hash_differs_across_fixtures(self):
        hashes = {
            fixture_id: analyze(_load_fixture(fixture_id))["run_hash"]
            for fixture_id in ("FS-025", "FS-026", "FS-027", "FS-028", "FS-029")
        }
        self.assertEqual(len(set(hashes.values())), len(hashes))

    def test_hash_insensitive_to_dict_key_order(self):
        doc = _fs025_doc()
        base = analyze(doc)["run_hash"]
        reordered = {
            "continuity_assertions": doc["continuity_assertions"],
            "segments": doc["segments"],
            "declarations": {
                "target_timeline_rate": "24000/1001",
                "interval_convention_hint": "HALF_OPEN",
                "timecode_mode_hint": "UNKNOWN",
                "source_rate_hint": "UNKNOWN",
            },
            "id": "FS-025",
            "schema": EDIT_LIST_SCHEMA,
        }
        self.assertEqual(analyze(reordered)["run_hash"], base)

    def test_hash_insensitive_to_display_name_rate_hint(self):
        # "29.97" and "30000/1001" normalize to the same semantic
        # input, so they hash the same.
        doc = _load_fixture("FS-031")
        base = analyze(doc)["run_hash"]
        doc["declarations"] = dict(doc["declarations"], source_rate_hint="29.97")
        self.assertEqual(analyze(doc)["run_hash"], base)

    def test_hash_insensitive_to_unconsumed_metadata(self):
        doc = _fs025_doc()
        base = analyze(doc)["run_hash"]
        doc["title"] = "renamed title"
        doc["source_kind"] = "MANUAL"
        doc["notes"] = "extra notes"
        doc["expected"] = {"status": "something else entirely"}
        self.assertEqual(analyze(doc)["run_hash"], base)

    def test_run_hash_recomputable_independently(self):
        # The completion definition: hash recomputed from the input
        # and the normalized result alone, with hashlib only.
        doc = _fs025_doc()
        out = analyze(doc)
        result_wo_hash = {key: value for key, value in out.items() if key != "run_hash"}
        recomputed = compute_run_hash(canonical_input(doc), result_wo_hash)
        self.assertEqual(recomputed, out["run_hash"])
        # And again straight from the canonical JSON text: parse
        # the output back and recompute — same hash.
        reparsed = json.loads(canonical_json(out))
        result_wo_hash_2 = {
            key: value for key, value in reparsed.items() if key != "run_hash"
        }
        self.assertEqual(
            compute_run_hash(canonical_input(doc), result_wo_hash_2), out["run_hash"]
        )

    def test_run_hash_recomputable_for_invalid_input(self):
        doc = {"schema": "wrong", "id": "X"}
        out = analyze(doc)
        result_wo_hash = {key: value for key, value in out.items() if key != "run_hash"}
        self.assertEqual(
            compute_run_hash(canonical_input(doc), result_wo_hash), out["run_hash"]
        )

    def test_no_wall_clock_random_or_float_in_sources(self):
        # §8.3 mutation 14: a timestamp / random id mixed into the
        # hash input would break the 100-run test; the sources must
        # not even contain the means to do it. Word-boundary
        # regexes (as in T007's scan) so prose such as "runtime"
        # or "a float value" does not trip the check.
        for name in ("canonical.py", "analyze.py"):
            text = (SRC_DIR / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(?<![\w.])float\s*\(", msg=name)
            self.assertNotRegex(text, r"(?<![\w.])round\s*\(", msg=name)
            for token in (
                "import random",
                "import time",
                "import datetime",
                "import uuid",
                "time.time",
                "datetime.",
                "random.",
                "uuid.",
            ):
                self.assertNotIn(token, text, msg=f"{name} contains {token!r}")


if __name__ == "__main__":
    unittest.main()
