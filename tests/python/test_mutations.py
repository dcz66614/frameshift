"""T012 mutation tests (IMPLEMENTATION_PLAN §8.3).

One test per injected mutant. Each test pins the exact distinguishing
value through the public API (``frameshift.timecode`` /
``frameshift.intervals`` / ``frameshift.analyze`` /
``frameshift.canonical`` / ``frameshift.rates``) so that the test
FAILS if that mutant were present. Several invariants are also pinned
by earlier suites (cited per test); this file is the §8.3 map that
names each mutant and gives it a single home, so T012 evidence can
point at one file per mutant instead of hunting across suites.

No test touches core algorithm code, frozen fixtures, or the Oracle;
no test reads a real video file, uses a float as a truth value, or
touches the network. All expected values are integers or
``fractions.Fraction`` values; no expected value is a decimal literal.
"""

from __future__ import annotations

import json
import os
import re
import unittest
from fractions import Fraction
from pathlib import Path

from frameshift.analyze import analyze
from frameshift.canonical import (
    CanonicalError,
    canonical_json,
    compute_run_hash,
    fraction_str,
)
from frameshift.intervals import (
    InvalidIntervalError,
    address_units,
    picture_frames,
)
from frameshift.rates import DF, NDF, get_profile
from frameshift.timecode import (
    InvalidTimecodeError,
    Unsupported59_94FullFrameProfileError,
    duration_seconds,
    label_to_picture_frame_index,
    target_frame_coordinate,
)

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"
SRC_DIR = Path(__file__).resolve().parent.parent.parent / "src_py" / "frameshift"


def f(text, rate, mode):
    return label_to_picture_frame_index(text, rate, mode)


def load_fixture(fixture_id: str) -> dict:
    return json.loads((FIXTURES_DIR / f"{fixture_id}.json").read_text(encoding="utf-8"))


def doc(segments, rate="UNKNOWN", mode="UNKNOWN", endpoint="UNKNOWN",
        target="24000/1001", assertions=()):
    return {
        "schema": "frameshift.edit-list/v1",
        "id": "MUT",
        "source_kind": "AI_GENERATED",
        "declarations": {
            "source_rate_hint": rate,
            "timecode_mode_hint": mode,
            "interval_convention_hint": endpoint,
            "target_timeline_rate": target,
        },
        "segments": segments,
        "continuity_assertions": list(assertions),
    }


def one_hour_segment(seg_id="C001"):
    return {"id": seg_id, "source_in": "00:00:00:00", "source_out": "01:00:00:00"}


class TestMutant01Rate23976As24(unittest.TestCase):
    """M1: 23.976 wrongly treated as 24/1.

    Distinguisher: 86,400 frames at 24000/1001 last exactly
    Fraction(18018, 5) s (3603.6 s), not 3600 s; the profile fraction
    itself is 24000/1001, not 24/1. Also pinned by
    test_timecode.py::TestOneHourDivergence and FS-008.
    """

    def test_profile_fraction_is_24000_over_1001_not_24(self):
        profile = get_profile("24000/1001")
        self.assertEqual(profile.picture_rate, Fraction(24000, 1001))
        self.assertNotEqual(profile.picture_rate, Fraction(24, 1))

    def test_one_hour_duration_is_3603_6_seconds_not_3600(self):
        self.assertEqual(duration_seconds(86400, "24000/1001"), Fraction(18018, 5))
        self.assertEqual(duration_seconds(86400, "24/1"), Fraction(3600, 1))
        self.assertNotEqual(
            duration_seconds(86400, "24000/1001"),
            duration_seconds(86400, "24/1"),
        )

    def test_one_hour_target_coordinate_differs_by_86400_over_1001(self):
        coord_23976 = target_frame_coordinate(86400, "24000/1001", "24000/1001")
        coord_24 = target_frame_coordinate(86400, "24/1", "24000/1001")
        self.assertEqual(coord_23976, Fraction(86400, 1))
        self.assertEqual(coord_24, Fraction(86400000, 1001))
        self.assertEqual(coord_23976 - coord_24, Fraction(86400, 1001))


class TestMutant02Rate2997As30(unittest.TestCase):
    """M2: 29.97 wrongly treated as 30/1.

    Distinguisher: 30 frames at 30000/1001 last Fraction(1001, 1000) s,
    not 1 s; one hour is 108,000 frames NDF / 107,892 DF. Also pinned
    by test_timecode.py::TestOneSecondPerRate / FS-004 / FS-009 / FS-010.
    """

    def test_profile_fraction_is_30000_over_1001_not_30(self):
        self.assertEqual(get_profile("30000/1001").picture_rate, Fraction(30000, 1001))
        self.assertNotEqual(get_profile("30000/1001").picture_rate, Fraction(30, 1))

    def test_one_second_is_1001_over_1000_not_one(self):
        self.assertEqual(duration_seconds(30, "30000/1001"), Fraction(1001, 1000))

    def test_one_hour_frame_counts(self):
        self.assertEqual(f("01:00:00:00", "30000/1001", NDF), 108000)
        self.assertEqual(f("01:00:00:00", "30000/1001", DF), 107892)


class TestMutant03Rate5994PairAs60Labels(unittest.TestCase):
    """M3: 59.94 pair wrongly treated as 60 labels/s.

    Distinguisher: the 59.94 profile has nominal_label_rate 30 (one
    label = one frame pair), not 60; one second is 30 labels = 60
    picture frames; one DF hour is 215,784 picture frames. Also pinned
    by test_timecode_rates.py::test_5994_is_frame_pair_not_60_labels
    and FS-006 / FS-007 / FS-011.
    """

    def test_nominal_label_rate_is_30_not_60(self):
        profile = get_profile("60000/1001")
        self.assertEqual(profile.nominal_label_rate, 30)
        self.assertEqual(profile.pictures_per_label, 2)
        self.assertEqual(profile.picture_rate, Fraction(60000, 1001))

    def test_one_second_is_30_labels_60_frames(self):
        self.assertEqual(f("00:00:01:00", "60000/1001", NDF), 60)
        self.assertEqual(duration_seconds(60, "60000/1001"), Fraction(1001, 1000))

    def test_one_hour_df_is_215784_frames(self):
        self.assertEqual(f("01:00:00:00", "60000/1001", DF), 215784)


class TestMutant04PicturesPerLabelOne(unittest.TestCase):
    """M4: 59.94 pair ``pictures_per_label`` wrongly set to 1.

    Distinguisher: one address unit is two picture frames, so
    ``picture_frames(0, 1, "60000/1001", HALF_OPEN)`` is 2, not 1;
    a CLOSED single-label interval is 4 frames, not 2. Also pinned by
    test_api.py::test_rates_five_exact_profiles and FS-006.
    """

    def test_one_label_is_two_picture_frames(self):
        self.assertEqual(picture_frames(0, 1, "60000/1001", "HALF_OPEN"), 2)
        self.assertEqual(picture_frames(0, 30, "60000/1001", "HALF_OPEN"), 60)

    def test_closed_single_label_is_four_frames(self):
        # CLOSED [0, 1] covers 2 address units x 2 frames = 4.
        self.assertEqual(picture_frames(0, 1, "60000/1001", "CLOSED"), 4)


class TestMutant05DfDropsEveryMinute(unittest.TestCase):
    """M5: DF drops labels every minute (ten-minute exception forgotten).

    Distinguisher: one 29.97 DF hour is 107,892 frames — 108 labels
    skipped (2 x 54 non-ten-minute minutes), not 120. Also pinned by
    FS-010 and test_timecode.py::TestDropFrameOneHour.
    """

    def test_df_one_hour_skips_108_not_120(self):
        self.assertEqual(f("01:00:00:00", "30000/1001", DF), 107892)
        self.assertEqual(
            108000 - f("01:00:00:00", "30000/1001", DF), 108
        )

    def test_59_94_df_one_hour_skips_108_pair_labels(self):
        self.assertEqual(f("01:00:00:00", "60000/1001", DF), 215784)
        self.assertEqual(216000 - f("01:00:00:00", "60000/1001", DF), 216)


class TestMutant06DfDropsAtTenMinuteBoundary(unittest.TestCase):
    """M6: DF still drops at the ten-minute boundary.

    Distinguisher: 00:10:00;00 is a LEGAL DF label (no drop at a
    ten-minute mark) with exact index 17,982, while 00:01:00;00 is an
    illegal skipped label. Also pinned by FS-014 / FS-016.
    """

    def test_minute_10_frame_00_is_legal_with_exact_index(self):
        self.assertEqual(f("00:10:00;00", "30000/1001", DF), 17982)
        self.assertEqual(f("00:10:00;00", "60000/1001", DF), 35964)

    def test_minute_1_frame_00_is_an_illegal_skipped_label(self):
        with self.assertRaises(InvalidTimecodeError):
            f("00:01:00;00", "30000/1001", DF)
        with self.assertRaises(InvalidTimecodeError):
            f("00:01:00;01", "30000/1001", DF)


class TestMutant07DfSkipAsRealGap(unittest.TestCase):
    """M7: a DF label skip treated as a real frame loss.

    Distinguisher: FS-031 (00:00:59;29 -> 00:01:00;02, expected step 1)
    is LABEL_SKIP_ONLY with 0 missing frames, not ACTUAL_FRAME_GAP;
    FS-032 (same start, -> 00:01:00;03) IS ACTUAL_FRAME_GAP with 1
    missing frame. Also pinned by test_canonical.py FS-031/FS-033
    and the continuity suite.
    """

    def test_fs031_label_skip_only_not_a_gap(self):
        out = analyze(load_fixture("FS-031"))
        self.assertEqual(out["status"], "UNAMBIGUOUS_WITHIN_MODEL")
        (finding,) = out["continuity_findings"]
        self.assertEqual(finding["classification"], "LABEL_SKIP_ONLY")
        self.assertEqual(finding["actual_picture_frame_step"], 1)
        self.assertEqual(finding["expected_picture_frame_step"], 1)
        self.assertEqual(finding["missing_picture_frames"], 0)
        self.assertEqual(finding["label_skip_labels"], 2)

    def test_fs032_real_gap_is_still_a_gap(self):
        out = analyze(load_fixture("FS-032"))
        (finding,) = out["continuity_findings"]
        self.assertEqual(finding["classification"], "ACTUAL_FRAME_GAP")
        self.assertEqual(finding["actual_picture_frame_step"], 2)
        self.assertEqual(finding["missing_picture_frames"], 1)


class TestMutant08ClosedMissesPlusOne(unittest.TestCase):
    """M8: CLOSED endpoint forgets the ``+1``.

    Distinguisher: [100, 150] covers 51 address units (51 frames at
    29.97, 102 frames at 59.94 pair), not 50 / 100. Also pinned by
    FS-020 / FS-022 and test_intervals.py.
    """

    def test_closed_100_150_is_51_address_units(self):
        self.assertEqual(address_units(100, 150, "CLOSED"), 51)
        self.assertEqual(picture_frames(100, 150, "30000/1001", "CLOSED"), 51)

    def test_closed_100_150_at_59_94_pair_is_102_frames(self):
        self.assertEqual(picture_frames(100, 150, "60000/1001", "CLOSED"), 102)

    def test_closed_single_address_is_one_unit(self):
        self.assertEqual(address_units(100, 100, "CLOSED"), 1)


class TestMutant09HalfOpenAddsPlusOne(unittest.TestCase):
    """M9: HALF_OPEN wrongly adds ``+1``.

    Distinguisher: [100, 150) covers 50 address units (50 frames at
    29.97, 100 frames at 59.94 pair), not 51 / 102; a zero-length
    HALF_OPEN interval is rejected, not silently counted as 1.
    Also pinned by FS-021 / FS-023 and test_intervals.py.
    """

    def test_half_open_100_150_is_50_address_units(self):
        self.assertEqual(address_units(100, 150, "HALF_OPEN"), 50)
        self.assertEqual(picture_frames(100, 150, "30000/1001", "HALF_OPEN"), 50)

    def test_half_open_100_150_at_59_94_pair_is_100_frames(self):
        self.assertEqual(picture_frames(100, 150, "60000/1001", "HALF_OPEN"), 100)

    def test_half_open_zero_length_is_rejected(self):
        with self.assertRaises(InvalidIntervalError):
            address_units(100, 100, "HALF_OPEN")


class TestMutant10UnknownRewrittenToCommon(unittest.TestCase):
    """M10: ``UNKNOWN`` silently rewritten to a common value.

    Distinguisher: a fully unknown declaration enumerates exactly 14
    hypotheses (7 legal rate/mode combinations x 2 endpoints) and
    reports AMBIGUOUS — it never collapses to one "most common"
    reading. Also pinned by test_hypotheses.py::test_all_unknown_yields_fourteen
    and FS-025 / FS-026 / FS-027.
    """

    def test_fully_unknown_yields_14_hypotheses_and_ambiguous(self):
        out = analyze(doc([one_hour_segment()]))
        self.assertEqual(out["status"], "AMBIGUOUS")
        self.assertEqual(out["hypothesis_count"], 14)
        ids = [h["id"] for h in out["valid_hypotheses"]]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(len(set(ids)), 14)

    def test_unknown_spans_both_endpoints_and_both_df_modes(self):
        out = analyze(doc([one_hour_segment()]))
        ids = {h["id"] for h in out["valid_hypotheses"]}
        self.assertIn("24000/1001|NDF|CLOSED", ids)
        self.assertIn("24000/1001|NDF|HALF_OPEN", ids)
        self.assertIn("30000/1001|DF|HALF_OPEN", ids)
        self.assertIn("30000/1001|NDF|HALF_OPEN", ids)
        self.assertIn("60000/1001|DF|CLOSED", ids)
        # No illegal combination is smuggled in as a "common" default.
        self.assertNotIn("24000/1001|DF|HALF_OPEN", ids)
        self.assertNotIn("25/1|DF|HALF_OPEN", ids)


class TestMutant11FloatLongSequence(unittest.TestCase):
    """M11: float used to accumulate a long sequence.

    Distinguisher: 500 one-second 23.976 segments accumulate to the
    EXACT Fraction total duration 1001/2 s and final target boundary
    12012/1 frames (target 24/1) — a float accumulation cannot
    represent 3003/125 exactly and would fail an exact-Fraction
    comparison; floats are also rejected outright by canonicalize.
    Also pinned by the no-float source scans in test_timecode_rates.py
    and test_witness.py.
    """

    def test_500_segment_cumulative_boundary_is_exact(self):
        segments = [
            {"id": f"C{i + 1:03d}", "source_in": "00:00:00:00",
             "source_out": "00:00:01:00"}
            for i in range(500)
        ]
        out = analyze(doc(
            segments, rate="24000/1001", mode="NDF",
            endpoint="HALF_OPEN", target="24/1",
        ))
        self.assertEqual(out["status"], "UNAMBIGUOUS_WITHIN_MODEL")
        result = out["results"]["24000/1001|NDF|HALF_OPEN"]
        self.assertEqual(result["total_picture_frames"], 500 * 24)
        self.assertEqual(result["total_duration_seconds"], "1001/2")
        self.assertEqual(result["final_target_boundary"], "12012/1")
        self.assertEqual(len(result["segments"]), 500)
        last = result["segments"][-1]
        self.assertEqual(last["cumulative_target_boundary"], "12012/1")
        self.assertFalse(last["off_grid"])

    def test_canonicalize_rejects_floats_outright(self):
        with self.assertRaises(CanonicalError):
            canonical_json({"duration": 3603.6})
        self.assertEqual(fraction_str(Fraction(3003, 125)), "3003/125")


class TestMutant12FractionRoundedToDecimal(unittest.TestCase):
    """M12: Fraction output converted to a rounded decimal.

    Distinguisher: exact boundary strings keep their ``numerator/
    denominator`` form (e.g. "86400000/1001", never "862..."); every
    duration / boundary string in the FS-029 OFF_GRID output matches
    ``digits/digits`` with no decimal point. Also pinned by
    test_canonical.py::test_fs029_off_grid_exact_fraction_not_rounded
    and test_rejects_float_anywhere.
    """

    def test_fs025_witness_boundaries_are_exact_fractions(self):
        out = analyze(load_fixture("FS-025"))
        witness = out["shortest_witness"]
        self.assertEqual(witness["timeline_boundary_a"], "86400000/1001")
        self.assertEqual(witness["timeline_boundary_b"], "86400/1")
        self.assertEqual(witness["delta_target_frames"], "86400/1001")
        for value in witness.values():
            if isinstance(value, str) and "/" in value:
                self.assertNotIn(".", value)

    def test_fs029_off_grid_strings_have_no_decimal_point(self):
        out = analyze(load_fixture("FS-029"))
        self.assertEqual(out["status"], "UNAMBIGUOUS_WITHIN_MODEL")
        for result in out["results"].values():
            for key in ("total_duration_seconds", "final_target_boundary"):
                self.assertRegex(result[key], r"^\d+/\d+$")
            for seg in result["segments"]:
                self.assertRegex(seg["duration_seconds"], r"^\d+/\d+$")
                self.assertRegex(seg["cumulative_target_boundary"], r"^-?\d+/\d+$")


class TestMutant13LongestWitnessChosen(unittest.TestCase):
    """M13: prefix search picks a LONGER witness instead of the shortest.

    Distinguisher: in a two-segment document where the 23.976/24 pair
    already diverges at segment 1 (but the 29.97 DF/NDF pair only
    diverges at segment 2, after the minute-1 boundary), the witness
    prefix must be 1 — a longest-first search would return 2.
    Also pinned by test_witness.py::test_shortest_prefix_beats_later_pair
    and FS-028 (where the honest answer IS 2, because segment 1 agrees).
    """

    def test_witness_prefix_is_1_not_2(self):
        segments = [
            {"id": "C001", "source_in": "00:00:00:00",
             "source_out": "00:00:30:00"},
            {"id": "C002", "source_in": "00:00:30:00",
             "source_out": "00:01:30:00"},
        ]
        out = analyze(doc(segments, endpoint="HALF_OPEN"))
        self.assertEqual(out["status"], "AMBIGUOUS")
        witness = out["shortest_witness"]
        self.assertIsNotNone(witness)
        self.assertEqual(witness["prefix_segment_count"], 1)
        self.assertEqual(witness["segment_id"], "C001")

    def test_fs028_honest_prefix_is_2_because_segment_1_agrees(self):
        out = analyze(load_fixture("FS-028"))
        self.assertEqual(out["shortest_witness"]["prefix_segment_count"], 2)
        self.assertEqual(out["shortest_witness"]["segment_id"], "C002")


class TestMutant14HashMixesTimestamp(unittest.TestCase):
    """M14: the 100-run hash mixes in a timestamp / random id.

    Distinguisher: (a) no core module source calls wall-clock or
    randomness APIs; (b) the same input hashed twice gives the same
    value; (c) the analysis output field set contains no timestamp /
    run-id field at all. Also pinned by test_canonical.py::
    test_deterministic and the CLI ``repeat-hash --runs 100`` gate.
    """

    BANNED = (
        re.compile(r"time\.time\s*\("),
        re.compile(r"datetime\."),
        re.compile(r"import random"),
        re.compile(r"random\."),
        re.compile(r"\buuid\b"),
        re.compile(r"os\.urandom"),
        re.compile(r"monotonic\s*\("),
        re.compile(r"time\.perf_counter\s*\("),
    )

    def test_no_core_module_calls_clock_or_randomness(self):
        offenders = []
        for path in sorted(SRC_DIR.glob("*.py")):
            source = path.read_text(encoding="utf-8")
            for pattern in self.BANNED:
                if pattern.search(source):
                    offenders.append(f"{path.name}: {pattern.pattern}")
        self.assertEqual(offenders, [])

    def test_same_input_hashes_identically_twice(self):
        doc25 = load_fixture("FS-025")
        first = analyze(doc25)
        second = analyze(load_fixture("FS-025"))
        self.assertEqual(first["run_hash"], second["run_hash"])
        self.assertEqual(
            compute_run_hash({"a": [1, Fraction(1, 2)]}, {"b": {"c": 3}}),
            compute_run_hash({"a": [1, Fraction(1, 2)]}, {"b": {"c": 3}}),
        )

    def test_output_has_no_timestamp_or_run_id_field(self):
        out = analyze(load_fixture("FS-025"))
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
        self.assertRegex(out["run_hash"], r"^sha256:[0-9a-f]{64}$")


class TestMutant155994FullFrameSilentlyAccepted(unittest.TestCase):
    """M15: a 59.94 full-frame (00–59) vendor profile silently accepted.

    Distinguisher: a 59.94 label with FF=59 is rejected with
    UNSUPPORTED_59_94_FULL_FRAME_PROFILE (INVALID_INPUT at the
    analyze level), never interpreted as an ST 12-1 pair label.
    Also pinned by FS-039 and
    test_witness.py::test_59_94_full_frame_label_is_invalid_input.
    """

    def test_ff_59_label_raises_full_frame_profile_error(self):
        with self.assertRaises(Unsupported59_94FullFrameProfileError):
            f("00:00:00:59", "60000/1001", NDF)

    def test_fs039_reports_unsupported_profile_not_a_result(self):
        out = analyze(load_fixture("FS-039"))
        self.assertEqual(out["status"], "INVALID_INPUT")
        self.assertEqual(
            out["error_code"], "UNSUPPORTED_59_94_FULL_FRAME_PROFILE"
        )
        self.assertEqual(out["hypothesis_count"], 0)


if __name__ == "__main__":
    unittest.main()
