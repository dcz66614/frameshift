"""T005 continuity classification tests (PROJECT_BOOK §5.7).

Covers: the six statuses (CONTIGUOUS, LABEL_SKIP_ONLY,
ACTUAL_FRAME_GAP, DUPLICATE_OR_REVERSED, RESOLUTION_INSUFFICIENT,
NOT_ASSERTED); the Oracle's exact decision order (59.94 odd-step
resolution check first, then actual <= 0, then actual == expected,
then the ACTUAL_FRAME_GAP fall-through); label-skip arithmetic
(NDF 0, DF minute boundary 2, ten-minute boundary 0, reversed
DF-boundary pair -2); the §5.7 worked examples (29.97 DF
59;29 -> 1;02 is LABEL_SKIP_ONLY, 59;29 -> 1;03 is
ACTUAL_FRAME_GAP, 59.94 pair equivalents with 2-picture steps);
59.94 pair resolution; unparseable assertions becoming
NOT_ASSERTED (never a guess); malformed assertions and illegal
rate/mode combinations raising; the T004 interval contract as a
step source; no inference without an explicit assertion; and the
no-float rule for continuity.py.

All expected values are hand-computed integers from §5.2 / §5.7
(nominal ordinals minus DF skipped labels, times
pictures_per_label) — none is copied from an Oracle run. The
frozen FS-030..FS-036 fixtures are checked separately in
test_continuity_fixtures.py, and the live Oracle is compared
field-for-field by the T005 handoff cross-check script.

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_continuity*.py" -v
"""

import os
import sys
import unittest
from dataclasses import FrozenInstanceError

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift.continuity import (  # noqa: E402
    ACTUAL_FRAME_GAP,
    CONTIGUOUS,
    DUPLICATE_OR_REVERSED,
    LABEL_SKIP_ONLY,
    NOT_ASSERTED,
    RESOLUTION_INSUFFICIENT,
    ContinuityAssertion,
    ContinuityFinding,
    InvalidContinuityError,
    classify_assertion,
    classify_assertions,
    classify_continuity,
    classify_step,
    label_skip_labels,
    not_asserted_finding,
)
from frameshift.intervals import interval_from_labels  # noqa: E402
from frameshift.rates import InvalidCombinationError  # noqa: E402
from frameshift.timecode import (  # noqa: E402
    InvalidTimecodeError,
    Unsupported59_94FullFrameProfileError,
    parse_timecode,
)

RATE_2997 = "30000/1001"
RATE_5994 = "60000/1001"
RATE_23976 = "24000/1001"


def _finding(**kwargs):
    """Build the expected ContinuityFinding for one case."""
    base = {
        "id": "A001",
        "hypothesis_id": "H",
        "classification": CONTIGUOUS,
        "actual_picture_frame_step": 1,
        "expected_picture_frame_step": 1,
        "missing_picture_frames": 0,
        "label_skip_labels": 0,
    }
    base.update(kwargs)
    return ContinuityFinding(**base)


class TestLabelSkipArithmetic(unittest.TestCase):
    """label_skip_labels: nominal jump minus label-index jump (§5.2/§5.3)."""

    def test_ndf_skip_is_zero(self):
        skip = label_skip_labels(
            parse_timecode("00:00:00:10", RATE_2997, "NDF"),
            parse_timecode("00:00:00:11", RATE_2997, "NDF"),
        )
        self.assertEqual(skip, 0)

    def test_df_minute_boundary_skip_is_two(self):
        # 00:00:59;29 nominal 1799, label 1799 (minute 0: no drop yet);
        # 00:01:00;02 nominal 1802, label 1800 (2 labels dropped).
        skip = label_skip_labels(
            parse_timecode("00:00:59;29", RATE_2997, "DF"),
            parse_timecode("00:01:00;02", RATE_2997, "DF"),
        )
        self.assertEqual(skip, 2)

    def test_df_second_minute_boundary_skip_is_two(self):
        # 00:01:59;29 -> 00:02:00;02: nominal 3599 -> 3602 (jump 3),
        # label 3597 -> 3598 (jump 1); 3 - 1 = 2.
        skip = label_skip_labels(
            parse_timecode("00:01:59;29", RATE_2997, "DF"),
            parse_timecode("00:02:00;02", RATE_2997, "DF"),
        )
        self.assertEqual(skip, 2)

    def test_df_ten_minute_boundary_skip_is_zero(self):
        # 00:09:59;29 -> 00:10:00;00: nominal 17999 -> 18000 (jump 1),
        # label 17981 -> 17982 (jump 1); no drop at a ten-minute mark.
        skip = label_skip_labels(
            parse_timecode("00:09:59;29", RATE_2997, "DF"),
            parse_timecode("00:10:00;00", RATE_2997, "DF"),
        )
        self.assertEqual(skip, 0)

    def test_df_pair_skip_is_two_labels(self):
        # 59.94 pair: labels skipped are pair labels (2), even though
        # each pair is 2 picture frames.
        skip = label_skip_labels(
            parse_timecode("00:00:59;29", RATE_5994, "DF"),
            parse_timecode("00:01:00;02", RATE_5994, "DF"),
        )
        self.assertEqual(skip, 2)

    def test_reversed_df_boundary_skip_is_negative_two(self):
        # Reversed across the boundary: nominal 1802 -> 1799 (-3),
        # label 1800 -> 1799 (-1); -3 - (-1) = -2. Oracle arithmetic,
        # preserved unclamped (see continuity.py docstring).
        skip = label_skip_labels(
            parse_timecode("00:01:00;02", RATE_2997, "DF"),
            parse_timecode("00:00:59;29", RATE_2997, "DF"),
        )
        self.assertEqual(skip, -2)


class TestClassifyStepPure(unittest.TestCase):
    """The integer decision tree, without any label parsing."""

    def test_contiguous(self):
        self.assertEqual(classify_step(1, 1, 0, RATE_2997), (CONTIGUOUS, 0))

    def test_label_skip_only(self):
        self.assertEqual(classify_step(1, 1, 2, RATE_2997), (LABEL_SKIP_ONLY, 0))

    def test_actual_gap(self):
        self.assertEqual(classify_step(2, 1, 2, RATE_2997), (ACTUAL_FRAME_GAP, 1))

    def test_actual_gap_5994_pair(self):
        self.assertEqual(classify_step(4, 2, 2, RATE_5994), (ACTUAL_FRAME_GAP, 2))

    def test_duplicate_zero_step(self):
        self.assertEqual(classify_step(0, 1, 0, RATE_2997), (DUPLICATE_OR_REVERSED, -1))

    def test_reversed_negative_step(self):
        self.assertEqual(classify_step(-1, 1, 0, RATE_2997), (DUPLICATE_OR_REVERSED, -2))

    def test_fewer_than_expected_is_oracle_gap_with_negative_missing(self):
        # 0 < actual < expected: the Oracle fall-through classifies
        # this ACTUAL_FRAME_GAP with missing = actual - expected = -3.
        # PROJECT_BOOK §5.7 as revised by ADR-T013-R01
        # (evidence/environment/ADR-T013-R01.md): a positive actual
        # step that differs from the expected step is a gap; smaller
        # than expected is a shortfall (missing < 0), not a real loss.
        self.assertEqual(classify_step(2, 5, 0, RATE_2997), (ACTUAL_FRAME_GAP, -3))

    def test_resolution_insufficient_beats_duplicate(self):
        # Oracle order: the 59.94 odd-step check comes before the
        # actual <= 0 check, so even a duplicate pair is
        # RESOLUTION_INSUFFICIENT when the expected step is odd.
        self.assertEqual(
            classify_step(0, 1, 0, RATE_5994), (RESOLUTION_INSUFFICIENT, None)
        )

    def test_resolution_insufficient_even_step_is_classified(self):
        self.assertEqual(classify_step(2, 2, 0, RATE_5994), (CONTIGUOUS, 0))

    def test_resolution_rule_is_5994_only(self):
        # Odd expected steps are fine at 29.97 (1 picture / label).
        self.assertEqual(classify_step(1, 1, 0, RATE_2997), (CONTIGUOUS, 0))
        self.assertEqual(classify_step(3, 3, 0, RATE_23976), (CONTIGUOUS, 0))

    def test_non_integer_steps_rejected(self):
        for bad in (1.0, "1", True, None):
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidContinuityError):
                    classify_step(bad, 1, 0, RATE_2997)
                with self.assertRaises(InvalidContinuityError):
                    classify_step(1, bad, 0, RATE_2997)

    def test_unknown_rate_rejected(self):
        with self.assertRaises(Exception):
            classify_step(1, 1, 0, "30/1")


class TestClassifyContinuityLabels(unittest.TestCase):
    """§5.7 worked examples, end to end through the T002 parser."""

    def test_2997_df_label_skip_only(self):
        # 00:00:59;29 (frame 1799) -> 00:01:00;02 (frame 1800):
        # actual 1 == expected 1, 2 labels skipped.
        got = classify_continuity(
            "A001", "30000/1001|DF|HALF_OPEN",
            "00:00:59;29", "00:01:00;02", 1, RATE_2997, "DF",
        )
        self.assertEqual(
            got,
            _finding(
                hypothesis_id="30000/1001|DF|HALF_OPEN",
                classification=LABEL_SKIP_ONLY,
                label_skip_labels=2,
            ),
        )

    def test_2997_df_actual_gap(self):
        # -> 00:01:00;03 is frame 1801: actual 2, expected 1, missing 1.
        got = classify_continuity(
            "A001", "30000/1001|DF|HALF_OPEN",
            "00:00:59;29", "00:01:00;03", 1, RATE_2997, "DF",
        )
        self.assertEqual(
            got,
            _finding(
                hypothesis_id="30000/1001|DF|HALF_OPEN",
                classification=ACTUAL_FRAME_GAP,
                actual_picture_frame_step=2,
                missing_picture_frames=1,
                label_skip_labels=2,
            ),
        )

    def test_5994_pair_df_label_skip_only(self):
        # Pair labels: 00:00:59;29 is picture 3598, 00:01:00;02 is
        # picture 3600: actual 2 == expected 2, 2 pair labels skipped.
        got = classify_continuity(
            "A001", "60000/1001|DF|HALF_OPEN",
            "00:00:59;29", "00:01:00;02", 2, RATE_5994, "DF",
        )
        self.assertEqual(
            got,
            _finding(
                hypothesis_id="60000/1001|DF|HALF_OPEN",
                classification=LABEL_SKIP_ONLY,
                actual_picture_frame_step=2,
                expected_picture_frame_step=2,
                label_skip_labels=2,
            ),
        )

    def test_5994_pair_df_actual_gap(self):
        # -> 00:01:00;03 is picture 3602: actual 4, expected 2, missing 2.
        got = classify_continuity(
            "A001", "60000/1001|DF|HALF_OPEN",
            "00:00:59;29", "00:01:00;03", 2, RATE_5994, "DF",
        )
        self.assertEqual(
            got,
            _finding(
                hypothesis_id="60000/1001|DF|HALF_OPEN",
                classification=ACTUAL_FRAME_GAP,
                actual_picture_frame_step=4,
                expected_picture_frame_step=2,
                missing_picture_frames=2,
                label_skip_labels=2,
            ),
        )

    def test_5994_pair_odd_expected_step(self):
        # FS-030: 00:00:00:00 -> 00:00:00:01 is 2 pictures, but the
        # asserted step 1 is odd and unrepresentable at pair resolution.
        got = classify_continuity(
            "A001", "60000/1001|NDF|HALF_OPEN",
            "00:00:00:00", "00:00:00:01", 1, RATE_5994, "NDF",
        )
        self.assertEqual(
            got,
            _finding(
                hypothesis_id="60000/1001|NDF|HALF_OPEN",
                classification=RESOLUTION_INSUFFICIENT,
                actual_picture_frame_step=2,
                missing_picture_frames=None,
            ),
        )

    def test_ndf_contiguous(self):
        got = classify_continuity(
            "A001", "30000/1001|NDF|HALF_OPEN",
            "00:00:00:10", "00:00:00:11", 1, RATE_2997, "NDF",
        )
        self.assertEqual(got, _finding(hypothesis_id="30000/1001|NDF|HALF_OPEN"))

    def test_duplicate_same_label(self):
        got = classify_continuity(
            "A001", "30000/1001|NDF|HALF_OPEN",
            "00:00:00:10", "00:00:00:10", 1, RATE_2997, "NDF",
        )
        self.assertEqual(
            got,
            _finding(
                hypothesis_id="30000/1001|NDF|HALF_OPEN",
                classification=DUPLICATE_OR_REVERSED,
                actual_picture_frame_step=0,
                missing_picture_frames=-1,
            ),
        )

    def test_reversed_labels(self):
        got = classify_continuity(
            "A001", "30000/1001|NDF|HALF_OPEN",
            "00:00:00:11", "00:00:00:10", 1, RATE_2997, "NDF",
        )
        self.assertEqual(
            got,
            _finding(
                hypothesis_id="30000/1001|NDF|HALF_OPEN",
                classification=DUPLICATE_OR_REVERSED,
                actual_picture_frame_step=-1,
                missing_picture_frames=-2,
            ),
        )

    def test_23976_ndf_contiguous(self):
        got = classify_continuity(
            "A001", "24000/1001|NDF|HALF_OPEN",
            "00:00:00:00", "00:00:00:01", 1, RATE_23976, "NDF",
        )
        self.assertEqual(
            got, _finding(hypothesis_id="24000/1001|NDF|HALF_OPEN")
        )

    def test_25_ndf_multi_frame_step(self):
        got = classify_continuity(
            "A001", "25/1|NDF|HALF_OPEN",
            "00:00:01:00", "00:00:01:05", 5, "25/1", "NDF",
        )
        self.assertEqual(
            got,
            _finding(
                hypothesis_id="25/1|NDF|HALF_OPEN",
                classification=CONTIGUOUS,
                actual_picture_frame_step=5,
                expected_picture_frame_step=5,
            ),
        )

    def test_df_ten_minute_boundary_is_contiguous_not_skip(self):
        # 00:09:59;29 -> 00:10:00;00: actual 1 == expected 1 and no
        # label is skipped at a ten-minute mark, so CONTIGUOUS.
        got = classify_continuity(
            "A001", "30000/1001|DF|HALF_OPEN",
            "00:09:59;29", "00:10:00;00", 1, RATE_2997, "DF",
        )
        self.assertEqual(
            got,
            _finding(
                hypothesis_id="30000/1001|DF|HALF_OPEN",
                classification=CONTIGUOUS,
                label_skip_labels=0,
            ),
        )

    def test_skipped_df_label_raises_not_guessed(self):
        # 00:01:00;00 does not exist in DF mode: the strict entry
        # point raises the T002 error, it never invents a step.
        with self.assertRaises(InvalidTimecodeError):
            classify_continuity(
                "A001", "H", "00:00:59;29", "00:01:00;00", 1, RATE_2997, "DF",
            )

    def test_5994_full_frame_vendor_label_raises(self):
        with self.assertRaises(Unsupported59_94FullFrameProfileError):
            classify_continuity(
                "A001", "H", "00:00:00:30", "00:00:00:31", 2, RATE_5994, "NDF",
            )

    def test_illegal_df_combination_raises(self):
        with self.assertRaises(InvalidCombinationError):
            classify_continuity(
                "A001", "H", "00:00:00:00", "00:00:00:01", 1, RATE_23976, "DF",
            )

    def test_mode_and_rate_normalisation(self):
        got = classify_continuity(
            "A001", "H", "00:00:00:10", "00:00:00:11", 1, "29.97", " ndf ",
        )
        self.assertEqual(got.classification, CONTIGUOUS)
        self.assertEqual(got.actual_picture_frame_step, 1)


class TestNotAssertedAndExplicitOnly(unittest.TestCase):
    """No assertion -> no verdict; unparseable assertion -> NOT_ASSERTED."""

    def test_no_assertions_yields_no_findings(self):
        self.assertEqual(classify_assertions([], "H", RATE_2997, "DF"), [])

    def test_unparseable_assertion_becomes_not_asserted(self):
        # 00:01:00;00 is a skipped DF label: under DF the finding is
        # NOT_ASSERTED with the Oracle catch-branch shape.
        findings = classify_assertions(
            [{"id": "A001", "from_timecode": "00:00:59;29",
              "to_timecode": "00:01:00;00", "expected_picture_frame_step": 1}],
            "30000/1001|DF|HALF_OPEN", RATE_2997, "DF",
        )
        self.assertEqual(
            findings,
            [ContinuityFinding(
                id="A001",
                hypothesis_id="30000/1001|DF|HALF_OPEN",
                classification=NOT_ASSERTED,
                actual_picture_frame_step=0,
                expected_picture_frame_step=1,
                missing_picture_frames=None,
                label_skip_labels=0,
            )],
        )

    def test_same_assertion_parses_under_ndf(self):
        # The same labels are legal NDF (no labels are skipped), so
        # the verdict is a real classification, not NOT_ASSERTED.
        findings = classify_assertions(
            [{"id": "A001", "from_timecode": "00:01:00:00",
              "to_timecode": "00:01:00:01", "expected_picture_frame_step": 1}],
            "30000/1001|NDF|HALF_OPEN", RATE_2997, "NDF",
        )
        self.assertEqual(findings[0].classification, CONTIGUOUS)

    def test_not_asserted_finding_shape(self):
        found = not_asserted_finding("A001", "H", 2)
        self.assertEqual(found.to_dict(), {
            "id": "A001",
            "hypothesis_id": "H",
            "classification": NOT_ASSERTED,
            "actual_picture_frame_step": 0,
            "expected_picture_frame_step": 2,
            "missing_picture_frames": None,
            "label_skip_labels": 0,
        })

    def test_malformed_assertion_raises_not_not_asserted(self):
        # A missing key / non-integer step is a caller bug, not an
        # unparseable label: it raises instead of becoming NOT_ASSERTED.
        with self.assertRaises(InvalidContinuityError):
            classify_assertions(
                [{"id": "A001", "from_timecode": "00:00:00:00",
                  "to_timecode": "00:00:00:01"}],
                "H", RATE_2997, "NDF",
            )
        with self.assertRaises(InvalidContinuityError):
            classify_assertion(
                {"id": "A001", "from_timecode": "00:00:00:00",
                 "to_timecode": "00:00:00:01",
                 "expected_picture_frame_step": 1.0},
                "H", RATE_2997, "NDF",
            )

    def test_assertion_object_and_dict_agree(self):
        obj = ContinuityAssertion("A001", "00:00:59;29", "00:01:00;02", 1)
        by_obj = classify_assertion(obj, "H", RATE_2997, "DF")
        by_dict = classify_assertion(
            {"id": "A001", "from_timecode": "00:00:59;29",
             "to_timecode": "00:01:00;02", "expected_picture_frame_step": 1},
            "H", RATE_2997, "DF",
        )
        self.assertEqual(by_obj, by_dict)
        self.assertEqual(by_obj.classification, LABEL_SKIP_ONLY)

    def test_multiple_assertions_keep_order(self):
        findings = classify_assertions(
            [
                {"id": "A001", "from_timecode": "00:00:00:10",
                 "to_timecode": "00:00:00:11", "expected_picture_frame_step": 1},
                {"id": "A002", "from_timecode": "00:00:00:11",
                 "to_timecode": "00:00:00:10", "expected_picture_frame_step": 1},
            ],
            "H", RATE_2997, "NDF",
        )
        self.assertEqual([f.id for f in findings], ["A001", "A002"])
        self.assertEqual(
            [f.classification for f in findings],
            [CONTIGUOUS, DUPLICATE_OR_REVERSED],
        )


class TestIntervalContractAndFindingShape(unittest.TestCase):
    """T004 IntervalResult feeds the classifier; findings are frozen dicts."""

    def test_interval_step_feeds_classifier(self):
        # T004: 29.97 DF 59;29 -> 1;02 HALF_OPEN is 1 picture frame.
        result = interval_from_labels(
            "00:00:59;29", "00:01:00;02", RATE_2997, "DF", "HALF_OPEN"
        )
        self.assertEqual(result.picture_frames, 1)
        actual = (
            result.out_picture_frame_index - result.in_picture_frame_index
        )
        classification, missing = classify_step(actual, 1, 2, RATE_2997)
        self.assertEqual((classification, missing), (LABEL_SKIP_ONLY, 0))

    def test_finding_is_frozen_and_serialises_in_oracle_order(self):
        found = _finding()
        with self.assertRaises(FrozenInstanceError):
            found.classification = ACTUAL_FRAME_GAP  # type: ignore[misc]
        self.assertEqual(
            list(found.to_dict().keys()),
            ["id", "hypothesis_id", "classification",
             "actual_picture_frame_step", "expected_picture_frame_step",
             "missing_picture_frames", "label_skip_labels"],
        )

    def test_continuity_contains_no_float_call(self):
        path = os.path.join(
            os.path.dirname(__file__), "..", "..",
            "src_py", "frameshift", "continuity.py",
        )
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotIn("float(", source)
        self.assertNotIn("float (", source)

    def test_no_segment_inference_entry_point(self):
        # There is no API that takes segments / in-out pairs and
        # infers continuity: classification requires an assertion.
        import frameshift.continuity as cont

        for name in ("classify_segments", "infer_continuity",
                     "classify_interval", "classify_edit_list"):
            self.assertFalse(hasattr(cont, name), name)


if __name__ == "__main__":
    unittest.main()
