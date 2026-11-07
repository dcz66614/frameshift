"""T007 shortest drift witness tests (PROJECT_BOOK §5.6 / §6.3 / §7.5).

The witness contract under test:

- Every hypothesis is evaluated over the same segments (T004
  source frames, T002 exact target coordinates, Fraction only);
  the witness is the first divergence in the §5.6 order:
  shortest prefix, then hypothesis-id lexicographic order, then
  the earliest differing boundary.
- The witness reports both exact cumulative boundaries, their
  exact difference, the first different picture frame, and the
  subframe flag — never an invented integer frame when the two
  boundaries differ only below one frame
  (SUBFRAME_BOUNDARY_DIVERGENCE).
- Final §7.5 status is the *result-comparison* status, not the
  T006 candidate-count status: several candidates whose computed
  results agree are UNAMBIGUOUS_WITHIN_MODEL, not AMBIGUOUS.
- A hypothesis under which a segment fails to parse is excluded
  (its failure is not a whole-input failure while others remain);
  no hypothesis enumerated is NO_VALID_HYPOTHESIS /
  DECLARATION_CONFLICT; every hypothesis failing to parse is
  INVALID_INPUT; over 500 segments is BOUNDED_INCOMPLETE.
- Frozen fixtures FS-025/026/027/028/029 are recomputed with the
  Python core only and compared field-for-field with the frozen
  expectation the independent TypeScript BigInt Oracle produced
  in T003 (status, hypothesis ids, per-hypothesis results, and
  the shortest witness dict).

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_witness*.py" -v
"""

import json
import os
import re
import sys
import unittest
from fractions import Fraction

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift.hypotheses import enumerate_hypotheses  # noqa: E402
from frameshift.witness import (  # noqa: E402
    AMBIGUOUS,
    BOUNDED_INCOMPLETE,
    DECLARATION_CONFLICT,
    INVALID_INPUT,
    NO_VALID_HYPOTHESIS,
    SEGMENT_LIMIT_EXCEEDED,
    SUBFRAME_BOUNDARY_DIVERGENCE,
    TARGET_RATE_REQUIRED,
    UNAMBIGUOUS_WITHIN_MODEL,
    HypothesisTimelineResult,
    InvalidWitnessError,
    ShortestWitness,
    WitnessAnalysis,
    analyze_witness,
    determine_status,
    evaluate_hypothesis,
    evaluate_hypotheses,
    find_shortest_witness,
    fraction_str,
)

FIXTURE_DIR = os.path.join(
    os.path.dirname(__file__), "..", "fixtures"
)

ONE_HOUR = [{"id": "C001", "source_in": "00:00:00:00", "source_out": "01:00:00:00"}]


def _load_fixture(fixture_id):
    path = os.path.join(FIXTURE_DIR, fixture_id + ".json")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _decl(rate="UNKNOWN", mode="UNKNOWN", endpoint="UNKNOWN", target="30000/1001"):
    return {
        "source_rate_hint": rate,
        "timecode_mode_hint": mode,
        "interval_convention_hint": endpoint,
        "target_timeline_rate": target,
    }


def _single_hypothesis(rate, mode, endpoint, segments):
    """The one Hypothesis enumerated for an explicit rate/mode/endpoint."""
    enumeration = enumerate_hypotheses(
        _decl(rate=rate, mode=mode, endpoint=endpoint), segments
    )
    assert enumeration.count == 1, enumeration.hypothesis_ids
    return enumeration.hypotheses[0]


class TestFractionStr(unittest.TestCase):
    def test_integers_keep_denominator_one(self):
        self.assertEqual(fraction_str(Fraction(86400, 1)), "86400/1")
        self.assertEqual(fraction_str(Fraction(0, 1)), "0/1")

    def test_fractions_are_reduced(self):
        self.assertEqual(fraction_str(Fraction(86400000, 1001)), "86400000/1001")
        self.assertEqual(fraction_str(Fraction(2, 4)), "1/2")

    def test_non_fraction_rejected(self):
        with self.assertRaises(InvalidWitnessError):
            fraction_str(86400)


class TestHourDrift23976Vs24(unittest.TestCase):
    """PROJECT_BOOK §7.1: 23.976 vs 24 over one hour, target 23.976."""

    def setUp(self):
        self.analysis = analyze_witness(
            _decl(endpoint="HALF_OPEN", target="24000/1001"), ONE_HOUR
        )

    def test_status_ambiguous_and_seven_hypotheses(self):
        self.assertEqual(self.analysis.status, AMBIGUOUS)
        self.assertEqual(self.analysis.hypothesis_count, 7)

    def test_witness_is_the_book_example_pair(self):
        witness = self.analysis.shortest_witness
        self.assertIsNotNone(witness)
        self.assertEqual(witness.prefix_segment_count, 1)
        self.assertEqual(witness.segment_id, "C001")
        self.assertEqual(witness.hypothesis_a, "24/1|NDF|HALF_OPEN")
        self.assertEqual(witness.hypothesis_b, "24000/1001|NDF|HALF_OPEN")
        self.assertEqual(witness.timeline_boundary_a, Fraction(86400000, 1001))
        self.assertEqual(witness.timeline_boundary_b, Fraction(86400, 1))
        self.assertEqual(witness.delta_target_frames, Fraction(86400, 1001))
        self.assertEqual(witness.first_different_picture_frame, 86313)
        self.assertFalse(witness.subframe_boundary_divergence)

    def test_witness_dict_matches_book_example_shape(self):
        self.assertEqual(
            self.analysis.shortest_witness.to_dict(),
            {
                "prefix_segment_count": 1,
                "segment_id": "C001",
                "hypothesis_a": "24/1|NDF|HALF_OPEN",
                "hypothesis_b": "24000/1001|NDF|HALF_OPEN",
                "timeline_boundary_a": "86400000/1001",
                "timeline_boundary_b": "86400/1",
                "delta_target_frames": "86400/1001",
                "first_different_picture_frame": 86313,
                "subframe_boundary_divergence": False,
            },
        )

    def test_both_one_hour_results(self):
        results = self.analysis.results
        self.assertEqual(
            results["24000/1001|NDF|HALF_OPEN"].segments[0].picture_frames, 86400
        )
        self.assertEqual(
            results["24000/1001|NDF|HALF_OPEN"].segments[0].duration_seconds,
            Fraction(18018, 5),
        )
        self.assertEqual(
            results["24/1|NDF|HALF_OPEN"].segments[0].duration_seconds,
            Fraction(3600, 1),
        )
        # 24 fps over one hour is off the 23.976 target grid.
        self.assertTrue(results["24/1|NDF|HALF_OPEN"].segments[0].off_grid)
        self.assertFalse(
            results["24000/1001|NDF|HALF_OPEN"].segments[0].off_grid
        )


class TestDfVsNdf(unittest.TestCase):
    """§7.2: 29.97 DF vs NDF over one hour differ by 108 frames."""

    def test_df_ndf_one_hour(self):
        analysis = analyze_witness(
            _decl(rate="30000/1001", mode="UNKNOWN", endpoint="HALF_OPEN"),
            ONE_HOUR,
        )
        self.assertEqual(analysis.status, AMBIGUOUS)
        self.assertEqual(analysis.hypothesis_count, 2)
        witness = analysis.shortest_witness
        self.assertEqual(witness.hypothesis_a, "30000/1001|DF|HALF_OPEN")
        self.assertEqual(witness.hypothesis_b, "30000/1001|NDF|HALF_OPEN")
        self.assertEqual(witness.timeline_boundary_a, Fraction(107892, 1))
        self.assertEqual(witness.timeline_boundary_b, Fraction(108000, 1))
        self.assertEqual(witness.delta_target_frames, Fraction(108, 1))
        self.assertEqual(witness.first_different_picture_frame, 107892)
        self.assertFalse(witness.subframe_boundary_divergence)


class TestEndpointDifference(unittest.TestCase):
    """§7.4: CLOSED 51 vs HALF_OPEN 50 for in=100, out=150."""

    def test_endpoint_witness(self):
        segments = [
            {"id": "C001", "source_in": "00:00:03:10", "source_out": "00:00:05:00"}
        ]
        analysis = analyze_witness(
            _decl(rate="30000/1001", mode="NDF", endpoint="UNKNOWN"),
            segments,
        )
        self.assertEqual(analysis.status, AMBIGUOUS)
        witness = analysis.shortest_witness
        self.assertEqual(witness.prefix_segment_count, 1)
        self.assertEqual(witness.hypothesis_a, "30000/1001|NDF|CLOSED")
        self.assertEqual(witness.hypothesis_b, "30000/1001|NDF|HALF_OPEN")
        self.assertEqual(witness.delta_target_frames, Fraction(1, 1))
        self.assertEqual(witness.first_different_picture_frame, 50)
        self.assertEqual(
            analysis.results["30000/1001|NDF|CLOSED"].segments[0].picture_frames,
            51,
        )
        self.assertEqual(
            analysis.results["30000/1001|NDF|HALF_OPEN"].segments[0].picture_frames,
            50,
        )

    def test_endpoint_witness_59_94_pair_adds_two_frames(self):
        segments = [
            {"id": "C001", "source_in": "00:00:03:10", "source_out": "00:00:05:00"}
        ]
        analysis = analyze_witness(
            _decl(rate="60000/1001", mode="NDF", endpoint="UNKNOWN",
                  target="60000/1001"),
            segments,
        )
        self.assertEqual(analysis.status, AMBIGUOUS)
        witness = analysis.shortest_witness
        # 59.94 pair: CLOSED adds one pair = 2 picture frames.
        self.assertEqual(witness.delta_target_frames, Fraction(2, 1))
        self.assertEqual(witness.first_different_picture_frame, 100)
        self.assertEqual(
            analysis.results["60000/1001|NDF|CLOSED"].segments[0].picture_frames,
            102,
        )
        self.assertEqual(
            analysis.results["60000/1001|NDF|HALF_OPEN"].segments[0].picture_frames,
            100,
        )


class TestShortestPrefix(unittest.TestCase):
    """FS-028: two segments; the first divergence is at segment 2."""

    SEGMENTS = [
        {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:30:00"},
        {"id": "C002", "source_in": "00:00:30:00", "source_out": "00:01:30:00"},
    ]

    def test_first_segment_agrees_second_diverges(self):
        analysis = analyze_witness(
            _decl(rate="30000/1001", mode="UNKNOWN", endpoint="HALF_OPEN"),
            self.SEGMENTS,
        )
        self.assertEqual(analysis.status, AMBIGUOUS)
        witness = analysis.shortest_witness
        self.assertEqual(witness.prefix_segment_count, 2)
        self.assertEqual(witness.segment_id, "C002")
        self.assertEqual(witness.hypothesis_a, "30000/1001|DF|HALF_OPEN")
        self.assertEqual(witness.hypothesis_b, "30000/1001|NDF|HALF_OPEN")
        self.assertEqual(witness.timeline_boundary_a, Fraction(2698, 1))
        self.assertEqual(witness.timeline_boundary_b, Fraction(2700, 1))
        self.assertEqual(witness.delta_target_frames, Fraction(2, 1))
        self.assertEqual(witness.first_different_picture_frame, 2698)
        # Segment 1 agrees exactly under both hypotheses.
        for hyp_id in analysis.valid_hypothesis_ids:
            seg = analysis.results[hyp_id].segments[0]
            self.assertEqual(seg.picture_frames, 900)
            self.assertEqual(seg.cumulative_target_boundary, Fraction(900, 1))

    def test_shortest_prefix_beats_later_pair(self):
        # Three segments: DF/NDF agree on C001, diverge on C002;
        # a third segment can only diverge later, never earlier.
        segments = self.SEGMENTS + [
            # 00:02:00:00 would be a skipped DF label (minute 2, SS=00,
            # FF=00), which would exclude the DF hypothesis entirely;
            # 00:01:59:00 stays legal under both modes.
            {"id": "C003", "source_in": "00:01:30:00", "source_out": "00:01:59:00"}
        ]
        analysis = analyze_witness(
            _decl(rate="30000/1001", mode="UNKNOWN", endpoint="HALF_OPEN"),
            segments,
        )
        self.assertEqual(analysis.shortest_witness.prefix_segment_count, 2)
        self.assertEqual(analysis.shortest_witness.segment_id, "C002")

    def test_lexicographic_pair_wins_at_same_prefix(self):
        # One-hour segment, all rates unknown: many pairs diverge at
        # k=1; the lexicographically first diverging pair must win.
        analysis = analyze_witness(
            _decl(rate="UNKNOWN", mode="UNKNOWN", endpoint="HALF_OPEN",
                  target="30000/1001"),
            ONE_HOUR,
        )
        witness = analysis.shortest_witness
        self.assertEqual(witness.prefix_segment_count, 1)
        self.assertEqual(witness.hypothesis_a, "24/1|NDF|HALF_OPEN")
        self.assertEqual(witness.hypothesis_b, "24000/1001|NDF|HALF_OPEN")
        # "24/1|..." < "24000/1001|..." because '/' (0x2f) < '0' (0x30).
        self.assertLess(witness.hypothesis_a, witness.hypothesis_b)


class TestResultAgreementIsUnambiguous(unittest.TestCase):
    """T006 warning: candidate-count AMBIGUOUS is not final status.

    DF vs NDF labels that never cross a drop boundary compute
    identical results, so the final §7.5 status is
    UNAMBIGUOUS_WITHIN_MODEL and there is no witness — even though
    two candidates were enumerated.
    """

    def test_df_ndf_agree_within_first_minute(self):
        segments = [
            {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:30:00"}
        ]
        analysis = analyze_witness(
            _decl(rate="30000/1001", mode="UNKNOWN", endpoint="HALF_OPEN"),
            segments,
        )
        self.assertEqual(analysis.hypothesis_count, 2)
        self.assertEqual(analysis.status, UNAMBIGUOUS_WITHIN_MODEL)
        self.assertIsNone(analysis.shortest_witness)

    def test_rate_candidates_agree_on_zero_length_timeline(self):
        analysis = analyze_witness(_decl(target="24000/1001"), [])
        self.assertEqual(analysis.hypothesis_count, 14)
        self.assertEqual(analysis.status, UNAMBIGUOUS_WITHIN_MODEL)
        self.assertIsNone(analysis.shortest_witness)

    def test_determine_status_directly(self):
        segments = [
            {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:30:00"}
        ]
        enumeration = enumerate_hypotheses(
            _decl(rate="30000/1001", mode="UNKNOWN", endpoint="HALF_OPEN"),
            segments,
        )
        results, _, _, _ = evaluate_hypotheses(
            enumeration.hypotheses, segments, "30000/1001"
        )
        self.assertEqual(determine_status(results), UNAMBIGUOUS_WITHIN_MODEL)
        self.assertIsNone(find_shortest_witness(results))

    def test_single_hypothesis_never_ambiguous(self):
        analysis = analyze_witness(
            _decl(rate="24/1", mode="NDF", endpoint="HALF_OPEN",
                  target="24000/1001"),
            ONE_HOUR,
        )
        self.assertEqual(analysis.hypothesis_count, 1)
        self.assertEqual(analysis.status, UNAMBIGUOUS_WITHIN_MODEL)
        self.assertIsNone(analysis.shortest_witness)
        self.assertIsNone(analysis.error_code)


class TestSubframeDivergence(unittest.TestCase):
    """§5.6: boundaries differing only below one frame.

    One frame at 24 fps on a 23.976 target is 1000/1001; one frame
    at 25 fps is 960/1001. Both floors are 0, so the divergence is
    subframe-only: no integer frame number is invented.
    """

    SEGMENTS = [
        {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:00:01"}
    ]

    def test_subframe_witness(self):
        hyp_24 = _single_hypothesis("24/1", "NDF", "HALF_OPEN", self.SEGMENTS)
        hyp_25 = _single_hypothesis("25/1", "NDF", "HALF_OPEN", self.SEGMENTS)
        results, valid_ids, _, _ = evaluate_hypotheses(
            [hyp_24, hyp_25], self.SEGMENTS, "24000/1001"
        )
        self.assertEqual(determine_status(results), AMBIGUOUS)
        witness = find_shortest_witness(results, valid_ids)
        self.assertIsNotNone(witness)
        self.assertEqual(witness.prefix_segment_count, 1)
        self.assertEqual(witness.timeline_boundary_a, Fraction(1000, 1001))
        self.assertEqual(witness.timeline_boundary_b, Fraction(960, 1001))
        self.assertEqual(witness.delta_target_frames, Fraction(40, 1001))
        self.assertTrue(witness.subframe_boundary_divergence)
        self.assertIsNone(witness.first_different_picture_frame)
        self.assertEqual(
            witness.to_dict()["first_different_picture_frame"], None
        )
        self.assertTrue(witness.to_dict()["subframe_boundary_divergence"])

    def test_subframe_token_constant(self):
        self.assertEqual(
            SUBFRAME_BOUNDARY_DIVERGENCE, "SUBFRAME_BOUNDARY_DIVERGENCE"
        )


class TestSourceFrameOnlyDivergence(unittest.TestCase):
    """Boundaries agree but source frames differ (§5.6 branch).

    One hour at 23.976 NDF and at 29.97 NDF both land on target
    boundary 86400/1 (target 23.976), yet the source out frames
    are 86400 vs 108000. The witness delta is 0 and the first
    different picture frame is min(in_a, in_b) = 0.
    """

    def test_boundaries_agree_source_frames_differ(self):
        hyp_23976 = _single_hypothesis(
            "24000/1001", "NDF", "HALF_OPEN", ONE_HOUR
        )
        hyp_2997 = _single_hypothesis(
            "30000/1001", "NDF", "HALF_OPEN", ONE_HOUR
        )
        results, valid_ids, _, _ = evaluate_hypotheses(
            [hyp_23976, hyp_2997], ONE_HOUR, "24000/1001"
        )
        self.assertEqual(determine_status(results), AMBIGUOUS)
        witness = find_shortest_witness(results, valid_ids)
        self.assertIsNotNone(witness)
        self.assertEqual(witness.timeline_boundary_a, Fraction(86400, 1))
        self.assertEqual(witness.timeline_boundary_b, Fraction(86400, 1))
        self.assertEqual(witness.delta_target_frames, Fraction(0, 1))
        self.assertEqual(witness.first_different_picture_frame, 0)
        self.assertFalse(witness.subframe_boundary_divergence)


class TestHypothesisExclusion(unittest.TestCase):
    """A DF-skipped label is legal NDF but not DF (Oracle rule)."""

    def test_df_hypothesis_excluded_ndf_survives(self):
        segments = [
            {"id": "C001", "source_in": "00:01:00;00", "source_out": "00:01:00:10"}
        ]
        analysis = analyze_witness(
            _decl(rate="30000/1001", mode="UNKNOWN", endpoint="HALF_OPEN"),
            segments,
        )
        self.assertEqual(analysis.hypothesis_count, 1)
        self.assertEqual(
            analysis.valid_hypothesis_ids, ("30000/1001|NDF|HALF_OPEN",)
        )
        self.assertEqual(
            analysis.excluded_hypotheses,
            (("30000/1001|DF|HALF_OPEN", "INVALID_TIMECODE"),),
        )
        self.assertEqual(analysis.status, UNAMBIGUOUS_WITHIN_MODEL)
        self.assertIsNone(analysis.shortest_witness)
        self.assertIsNone(analysis.error_code)

    def test_evaluate_hypothesis_strict_raises(self):
        segments = [
            {"id": "C001", "source_in": "00:01:00;00", "source_out": "00:01:00:10"}
        ]
        hyp_df = _single_hypothesis(
            "30000/1001", "DF", "HALF_OPEN", segments
        )
        with self.assertRaises(Exception) as ctx:
            evaluate_hypothesis(hyp_df, segments, "30000/1001")
        self.assertEqual(getattr(ctx.exception, "code", None), "INVALID_TIMECODE")


class TestNoValidAndInvalidInput(unittest.TestCase):
    def test_declaration_conflict(self):
        analysis = analyze_witness(
            _decl(rate="24000/1001", mode="DF", endpoint="HALF_OPEN"),
            ONE_HOUR,
        )
        self.assertEqual(analysis.status, NO_VALID_HYPOTHESIS)
        self.assertEqual(analysis.error_code, DECLARATION_CONFLICT)
        self.assertEqual(analysis.hypothesis_count, 0)
        self.assertIsNone(analysis.shortest_witness)
        self.assertEqual(analysis.results, {})

    def test_all_hypotheses_fail_is_invalid_input(self):
        # FF=99 is out of range under every rate/mode.
        segments = [
            {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:00:99"}
        ]
        analysis = analyze_witness(_decl(target="24000/1001"), segments)
        self.assertEqual(analysis.status, INVALID_INPUT)
        self.assertEqual(analysis.error_code, "INVALID_TIMECODE")
        self.assertEqual(analysis.hypothesis_count, 0)
        self.assertIsNone(analysis.shortest_witness)
        self.assertEqual(len(analysis.excluded_hypotheses), 14)

    def test_59_94_full_frame_label_is_invalid_input(self):
        segments = [
            {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:00:45"}
        ]
        analysis = analyze_witness(
            _decl(rate="60000/1001", mode="NDF", endpoint="HALF_OPEN",
                  target="60000/1001"),
            segments,
        )
        self.assertEqual(analysis.status, INVALID_INPUT)
        self.assertEqual(
            analysis.error_code, "UNSUPPORTED_59_94_FULL_FRAME_PROFILE"
        )

    def test_missing_target_rate_raises(self):
        with self.assertRaises(InvalidWitnessError) as ctx:
            analyze_witness(
                {
                    "source_rate_hint": "UNKNOWN",
                    "timecode_mode_hint": "UNKNOWN",
                    "interval_convention_hint": "UNKNOWN",
                },
                ONE_HOUR,
            )
        self.assertEqual(ctx.exception.code, TARGET_RATE_REQUIRED)

    def test_unsupported_target_rate_raises(self):
        with self.assertRaises(InvalidWitnessError) as ctx:
            analyze_witness(_decl(target="30/1"), ONE_HOUR)
        self.assertEqual(ctx.exception.code, TARGET_RATE_REQUIRED)

    def test_segment_limit_is_bounded_incomplete(self):
        segments = [
            {"id": f"C{i:03d}", "source_in": "00:00:00:00",
             "source_out": "00:00:00:01"}
            for i in range(501)
        ]
        analysis = analyze_witness(_decl(target="24000/1001"), segments)
        self.assertEqual(analysis.status, BOUNDED_INCOMPLETE)
        self.assertEqual(analysis.error_code, SEGMENT_LIMIT_EXCEEDED)
        self.assertIsNone(analysis.shortest_witness)

    def test_500_segments_is_allowed(self):
        segments = [
            {"id": f"C{i:03d}", "source_in": "00:00:00:00",
             "source_out": "00:00:00:01"}
            for i in range(500)
        ]
        analysis = analyze_witness(
            _decl(rate="24/1", mode="NDF", endpoint="HALF_OPEN",
                  target="24/1"),
            segments,
        )
        self.assertEqual(analysis.status, UNAMBIGUOUS_WITHIN_MODEL)
        self.assertEqual(analysis.hypothesis_count, 1)


class TestMalformedInputs(unittest.TestCase):
    def test_segment_missing_source_out(self):
        with self.assertRaises(InvalidWitnessError):
            analyze_witness(
                _decl(rate="24/1", mode="NDF", endpoint="HALF_OPEN"),
                [{"id": "C001", "source_in": "00:00:00:00"}],
            )

    def test_segment_not_a_dict(self):
        with self.assertRaises(InvalidWitnessError):
            analyze_witness(
                _decl(rate="24/1", mode="NDF", endpoint="HALF_OPEN"),
                ["00:00:00:00"],
            )

    def test_segment_missing_id(self):
        with self.assertRaises(InvalidWitnessError):
            analyze_witness(
                _decl(rate="24/1", mode="NDF", endpoint="HALF_OPEN"),
                [{"source_in": "00:00:00:00", "source_out": "00:00:00:01"}],
            )

    def test_segments_none(self):
        with self.assertRaises(InvalidWitnessError):
            analyze_witness(
                _decl(rate="24/1", mode="NDF", endpoint="HALF_OPEN"), None
            )

    def test_find_witness_requires_matching_segment_counts(self):
        hyp = _single_hypothesis("24/1", "NDF", "HALF_OPEN", ONE_HOUR)
        one = evaluate_hypothesis(hyp, ONE_HOUR, "24000/1001")
        two = HypothesisTimelineResult(
            hypothesis_id="24/1|NDF|HALF_OPEN",
            segments=one.segments + one.segments,
            total_picture_frames=one.total_picture_frames * 2,
            total_duration_seconds=one.total_duration_seconds * 2,
            final_target_boundary=one.final_target_boundary * 2,
        )
        with self.assertRaises(InvalidWitnessError):
            find_shortest_witness(
                {"24/1|NDF|HALF_OPEN": one, "25/1|NDF|HALF_OPEN": two}
            )

    def test_find_witness_with_fewer_than_two_returns_none(self):
        hyp = _single_hypothesis("24/1", "NDF", "HALF_OPEN", ONE_HOUR)
        result = evaluate_hypothesis(hyp, ONE_HOUR, "24000/1001")
        self.assertIsNone(
            find_shortest_witness({"24/1|NDF|HALF_OPEN": result})
        )

    def test_determine_status_requires_a_result(self):
        with self.assertRaises(InvalidWitnessError):
            determine_status({})


class TestDeterminismAndExactness(unittest.TestCase):
    def test_repeated_analysis_is_identical(self):
        first = analyze_witness(_decl(target="24000/1001"), ONE_HOUR)
        second = analyze_witness(_decl(target="24000/1001"), ONE_HOUR)
        self.assertEqual(first.to_dict(), second.to_dict())
        self.assertEqual(first, second)

    def test_accepts_enumeration_result_directly(self):
        enumeration = enumerate_hypotheses(_decl(target="24000/1001"), ONE_HOUR)
        via_enum = analyze_witness(enumeration, ONE_HOUR)
        via_dict = analyze_witness(_decl(target="24000/1001"), ONE_HOUR)
        self.assertEqual(via_enum.to_dict(), via_dict.to_dict())

    def test_accepts_hypothesis_list_directly(self):
        enumeration = enumerate_hypotheses(
            _decl(rate="30000/1001", mode="UNKNOWN", endpoint="HALF_OPEN"),
            ONE_HOUR,
        )
        analysis = analyze_witness(
            list(enumeration.hypotheses), ONE_HOUR, "30000/1001"
        )
        self.assertEqual(analysis.hypothesis_count, 2)
        self.assertEqual(analysis.status, AMBIGUOUS)
        self.assertEqual(
            analysis.shortest_witness.delta_target_frames, Fraction(108, 1)
        )

    def test_no_inexact_decimal_truth_in_witness_source(self):
        path = os.path.join(
            os.path.dirname(__file__), "..", "..", "src_py",
            "frameshift", "witness.py",
        )
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotRegex(source, r"(?<![\w.])float\s*\(")
        self.assertNotRegex(source, r"(?<![\w.])round\s*\(")
        self.assertNotIn("import random", source)
        self.assertNotIn("time.time", source)

    def test_witness_is_a_real_comparison_not_a_conversion(self):
        # A single hypothesis can never produce a witness: the
        # module must compare hypotheses, not convert one timecode.
        analysis = analyze_witness(
            _decl(rate="24/1", mode="NDF", endpoint="HALF_OPEN",
                  target="24000/1001"),
            ONE_HOUR,
        )
        self.assertIsNone(analysis.shortest_witness)
        self.assertIsInstance(analysis, WitnessAnalysis)
        self.assertIsInstance(analysis.shortest_witness, type(None))


class TestFrozenFixtures(unittest.TestCase):
    """FS-025/026/027/028/029: Python recomputation vs frozen Oracle expectation."""

    FIXTURE_IDS = ["FS-025", "FS-026", "FS-027", "FS-028", "FS-029"]

    def test_fixture_set_is_complete(self):
        present = sorted(
            fname[:-5]
            for fname in os.listdir(FIXTURE_DIR)
            if fname.startswith("FS-0") and fname.endswith(".json")
        )
        for fixture_id in self.FIXTURE_IDS:
            self.assertIn(fixture_id, present, fixture_id)

    def test_all_witness_fixtures(self):
        for fixture_id in self.FIXTURE_IDS:
            with self.subTest(fixture=fixture_id):
                self._check_fixture(fixture_id)

    def _check_fixture(self, fixture_id):
        doc = _load_fixture(fixture_id)
        expected = doc["expected"]
        analysis = analyze_witness(
            doc["declarations"], doc["segments"]
        )
        self.assertEqual(
            analysis.status, expected["status"],
            f"{fixture_id}: status {analysis.status} != {expected['status']}",
        )
        self.assertEqual(
            analysis.hypothesis_count, expected["hypothesis_count"],
            f"{fixture_id}: count {analysis.hypothesis_count} != "
            f"{expected['hypothesis_count']}",
        )
        self.assertEqual(
            list(analysis.valid_hypothesis_ids),
            expected["hypothesis_ids"],
            f"{fixture_id}: ids differ",
        )
        self.assertEqual(
            analysis.error_code, expected["error_code"],
            f"{fixture_id}: error_code {analysis.error_code!r} != "
            f"{expected['error_code']!r}",
        )
        self.assertEqual(
            list(analysis.warnings), expected["warnings"],
            f"{fixture_id}: warnings differ",
        )
        # Per-hypothesis results, field for field.
        got_results = {
            hyp_id: result.to_dict()
            for hyp_id, result in analysis.results.items()
        }
        self.assertEqual(
            got_results, expected["results"],
            f"{fixture_id}: per-hypothesis results differ",
        )
        # Shortest witness, field for field (None when unambiguous).
        got_witness = (
            analysis.shortest_witness.to_dict()
            if analysis.shortest_witness is not None
            else None
        )
        self.assertEqual(
            got_witness, expected["shortest_witness"],
            f"{fixture_id}: witness {got_witness!r} != "
            f"{expected['shortest_witness']!r}",
        )


class TestOffGridSingleHypothesis(unittest.TestCase):
    """FS-029: one frame at 24 fps on a 23.976 target is OFF_GRID."""

    def test_off_grid_boundary_is_exact(self):
        doc = _load_fixture("FS-029")
        analysis = analyze_witness(doc["declarations"], doc["segments"])
        self.assertEqual(analysis.status, UNAMBIGUOUS_WITHIN_MODEL)
        self.assertIsNone(analysis.shortest_witness)
        segment = analysis.results["24/1|NDF|HALF_OPEN"].segments[0]
        self.assertEqual(segment.cumulative_target_boundary, Fraction(1000, 1001))
        self.assertTrue(segment.off_grid)
        self.assertEqual(segment.duration_seconds, Fraction(1, 24))


if __name__ == "__main__":
    unittest.main()
