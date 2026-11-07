"""T002 timecode conversion tests (PROJECT_BOOK §5.2/§5.3/§7).

Covers: all 5 rates and all 7 legal rate/mode profiles, the DF
non-ten-minute boundary (29.97 DF 00:00:59;29 -> 00:01:00;02 as
consecutive picture frames), illegal DF labels, the 59.94
frame-pair rules (one label = 2 frames, DF skips two pair labels
per non-ten-minute, one-hour DF count), illegal-combination
rejection through the parser, the 23.976/24 one-hour divergence
(§7.1), the 29.97 DF one hour (§7.2), and reverse conversion.

All expected values are integers or Fraction values; no expected
value is written as a decimal literal.
"""

import os
import sys
import unittest
from fractions import Fraction

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift.rates import DF, NDF, InvalidCombinationError  # noqa: E402
from frameshift.timecode import (  # noqa: E402
    InvalidTimecodeError,
    PairResolutionLimitError,
    Unsupported59_94FullFrameProfileError,
    duration_seconds,
    label_to_picture_frame_index,
    parse_timecode,
    picture_frame_index_to_label,
    picture_frame_index_to_timecode,
    target_frame_coordinate,
)


def f(text, rate, mode):
    return label_to_picture_frame_index(text, rate, mode)


class TestOneSecondPerRate(unittest.TestCase):
    def test_23976_ndf_one_second(self):
        p = parse_timecode("00:00:01:00", "24000/1001", NDF)
        self.assertEqual(p.nominal_label_ordinal, 24)
        self.assertEqual(p.label_index, 24)
        self.assertEqual(p.picture_frame_index, 24)
        self.assertEqual(duration_seconds(24, "24000/1001"), Fraction(1001, 1000))

    def test_24_ndf_one_second(self):
        self.assertEqual(f("00:00:01:00", "24/1", NDF), 24)
        self.assertEqual(duration_seconds(24, "24/1"), Fraction(1, 1))

    def test_25_ndf_one_second(self):
        self.assertEqual(f("00:00:01:00", "25/1", NDF), 25)
        self.assertEqual(duration_seconds(25, "25/1"), Fraction(1, 1))

    def test_2997_ndf_one_second(self):
        self.assertEqual(f("00:00:01:00", "30000/1001", NDF), 30)
        self.assertEqual(duration_seconds(30, "30000/1001"), Fraction(1001, 1000))

    def test_5994_ndf_pair_one_second(self):
        # One second = 30 pair labels = 60 picture frames.
        p = parse_timecode("00:00:01:00", "60000/1001", NDF)
        self.assertEqual(p.nominal_label_ordinal, 30)
        self.assertEqual(p.label_index, 30)
        self.assertEqual(p.picture_frame_index, 60)
        self.assertEqual(duration_seconds(60, "60000/1001"), Fraction(1001, 1000))

    def test_zero_label(self):
        for rate_id, mode in (("24000/1001", NDF), ("24/1", NDF),
                              ("25/1", NDF), ("30000/1001", NDF),
                              ("30000/1001", DF), ("60000/1001", NDF),
                              ("60000/1001", DF)):
            self.assertEqual(f("00:00:00:00", rate_id, mode), 0, (rate_id, mode))


class TestDropFrameBoundary(unittest.TestCase):
    def test_2997_df_minute_boundary_is_consecutive(self):
        # §4.4 / §5.7: 00:00:59;29 -> 00:01:00;02 are consecutive frames.
        self.assertEqual(f("00:00:59;29", "30000/1001", DF), 1799)
        self.assertEqual(f("00:01:00;02", "30000/1001", DF), 1800)
        self.assertEqual(
            f("00:01:00;02", "30000/1001", DF)
            - f("00:00:59;29", "30000/1001", DF),
            1,
        )

    def test_2997_ndf_same_labels_are_three_apart(self):
        self.assertEqual(f("00:00:59;29", "30000/1001", NDF), 1799)
        self.assertEqual(f("00:01:00;02", "30000/1001", NDF), 1802)

    def test_5994_df_pair_minute_boundary(self):
        # Same pair labels, but each label is 2 picture frames.
        self.assertEqual(f("00:00:59;29", "60000/1001", DF), 3598)
        self.assertEqual(f("00:01:00;02", "60000/1001", DF), 3600)
        self.assertEqual(
            f("00:01:00;02", "60000/1001", DF)
            - f("00:00:59;29", "60000/1001", DF),
            2,
        )

    def test_df_ten_minute_boundary_is_legal_and_consecutive(self):
        # No drop at the ten-minute mark: 00:09:59;29 -> 00:10:00;00.
        self.assertEqual(f("00:09:59;29", "30000/1001", DF), 17981)
        self.assertEqual(f("00:10:00;00", "30000/1001", DF), 17982)
        self.assertEqual(f("00:10:00;00", "60000/1001", DF), 35964)
        self.assertEqual(f("00:20:00;00", "30000/1001", DF), 35964)
        self.assertEqual(f("00:20:00;01", "30000/1001", DF), 35965)

    def test_df_second_minute_skip_count(self):
        # Minute 2: skipped = 2 * (2 - 0) = 4 labels.
        self.assertEqual(f("00:02:00;02", "30000/1001", DF), 3598)
        # Minute 1, second 30: nominal 2700, skipped 2 -> 2698.
        self.assertEqual(f("00:01:30;00", "30000/1001", DF), 2698)


class TestIllegalDfLabels(unittest.TestCase):
    def test_skipped_labels_rejected_2997(self):
        for label in ("00:01:00;00", "00:01:00;01", "00:02:00;00",
                      "00:02:00;01", "00:11:00;00", "00:11:00;01",
                      "00:59:00;00", "00:59:00;01"):
            with self.assertRaises(InvalidTimecodeError, msg=label):
                f(label, "30000/1001", DF)

    def test_skipped_labels_rejected_5994_pair(self):
        for label in ("00:01:00;00", "00:01:00;01", "00:02:00;01",
                      "00:11:00;00"):
            with self.assertRaises(InvalidTimecodeError, msg=label):
                f(label, "60000/1001", DF)

    def test_same_labels_are_legal_in_ndf(self):
        self.assertEqual(f("00:01:00;00", "30000/1001", NDF), 1800)
        self.assertEqual(f("00:01:00;01", "30000/1001", NDF), 1801)
        self.assertEqual(f("00:01:00;00", "60000/1001", NDF), 3600)

    def test_skipped_labels_legal_at_ten_minute_marks(self):
        for label in ("00:10:00;00", "00:10:00;01", "00:20:00;00",
                      "00:30:00;01", "00:00:00;00", "00:00:00;01"):
            self.assertIsInstance(f(label, "30000/1001", DF), int)


class TestMalformedAndOutOfRange(unittest.TestCase):
    def test_malformed_labels(self):
        for label in ("", "00:00:00", "00:00:00:00:00", "0:00:00:00",
                      "00:00:00:0", "aa:00:00:00", "00:00:00-00",
                      "00:00:00:00 ", " 00:00:00:00", None, 12345):
            # Leading/trailing whitespace is stripped by the parser,
            # so the padded form is legal; check it separately.
            if isinstance(label, str) and label.strip() == "00:00:00:00":
                self.assertEqual(f(label, "24/1", NDF), 0)
                continue
            with self.assertRaises(InvalidTimecodeError, msg=repr(label)):
                f(label, "24/1", NDF)

    def test_out_of_range_fields(self):
        for label in ("00:60:00:00", "00:00:60:00", "00:00:00:24",
                      "00:00:00:30", "00:00:00:25"):
            with self.assertRaises(InvalidTimecodeError, msg=label):
                f(label, "24/1", NDF)
        with self.assertRaises(InvalidTimecodeError):
            f("00:00:00:30", "30000/1001", NDF)  # FF max 29 at 29.97
        with self.assertRaises(InvalidTimecodeError):
            f("00:00:00:60", "60000/1001", NDF)  # FF 60 is out of range entirely

    def test_illegal_combination_rejected_by_parser(self):
        for rate_id in ("24000/1001", "24/1", "25/1"):
            with self.assertRaises(InvalidCombinationError, msg=rate_id):
                f("00:00:00:00", rate_id, DF)

    def test_separator_is_a_hint_not_a_verdict(self):
        # §5.5: ':' and ';' are accepted regardless of mode.
        self.assertEqual(f("00:01:00:02", "30000/1001", DF), 1800)
        self.assertEqual(f("00:01:00;02", "30000/1001", DF), 1800)
        self.assertEqual(f("00:01:00;00", "30000/1001", NDF), 1800)
        self.assertEqual(f("00:01:00:00", "30000/1001", NDF), 1800)


class Test5994FullFrameProfile(unittest.TestCase):
    def test_ff_30_to_59_rejected_as_full_frame_profile(self):
        for ff in (30, 31, 45, 59):
            label = f"00:00:00:{ff:02d}"
            with self.assertRaises(
                Unsupported59_94FullFrameProfileError, msg=label
            ) as ctx:
                f(label, "60000/1001", NDF)
            self.assertEqual(
                ctx.exception.code, "UNSUPPORTED_59_94_FULL_FRAME_PROFILE"
            )
        with self.assertRaises(Unsupported59_94FullFrameProfileError):
            f("00:01:00;45", "60000/1001", DF)

    def test_ff_29_is_the_last_pair_label(self):
        self.assertEqual(f("00:00:00:29", "60000/1001", NDF), 58)
        self.assertEqual(f("00:00:01:00", "60000/1001", NDF), 60)


class TestOneHour(unittest.TestCase):
    def test_23976_vs_24_one_hour_divergence_section_7_1(self):
        # Both: 86,400 source picture frames at 01:00:00:00.
        self.assertEqual(f("01:00:00:00", "24000/1001", NDF), 86400)
        self.assertEqual(f("01:00:00:00", "24/1", NDF), 86400)
        # 23.976: exact duration 3603.6 s = Fraction(18018, 5);
        # target (24000/1001) coordinate exactly 86400.
        self.assertEqual(
            duration_seconds(86400, "24000/1001"), Fraction(18018, 5)
        )
        self.assertEqual(
            target_frame_coordinate(86400, "24000/1001", "24000/1001"),
            Fraction(86400, 1),
        )
        # 24: exact duration 3600 s; target coordinate 86400000/1001.
        self.assertEqual(duration_seconds(86400, "24/1"), Fraction(3600, 1))
        self.assertEqual(
            target_frame_coordinate(86400, "24/1", "24000/1001"),
            Fraction(86400000, 1001),
        )
        # Difference: 86400/1001 target frames; the 24-fps reading is
        # off the integer target grid (denominator != 1 -> OFF_GRID).
        delta = Fraction(86400, 1) - Fraction(86400000, 1001)
        self.assertEqual(delta, Fraction(86400, 1001))
        coord_24 = target_frame_coordinate(86400, "24/1", "24000/1001")
        self.assertNotEqual(coord_24.denominator, 1)

    def test_2997_df_one_hour_section_7_2(self):
        self.assertEqual(f("01:00:00:00", "30000/1001", NDF), 108000)
        self.assertEqual(f("01:00:00:00", "30000/1001", DF), 107892)
        self.assertEqual(
            f("01:00:00:00", "30000/1001", NDF)
            - f("01:00:00:00", "30000/1001", DF),
            108,
        )

    def test_5994_df_one_hour(self):
        # FS-011: 215,784 picture frames (107,892 pair labels x 2).
        self.assertEqual(f("01:00:00:00", "60000/1001", NDF), 216000)
        self.assertEqual(f("01:00:00:00", "60000/1001", DF), 215784)

    def test_25_one_hour(self):
        self.assertEqual(f("01:00:00:00", "25/1", NDF), 90000)


class TestReverseConversion(unittest.TestCase):
    def test_reverse_zero_and_boundaries(self):
        self.assertEqual(picture_frame_index_to_label(0, "24/1", NDF), "00:00:00:00")
        self.assertEqual(
            picture_frame_index_to_label(1800, "30000/1001", DF), "00:01:00;02"
        )
        self.assertEqual(
            picture_frame_index_to_label(1799, "30000/1001", DF), "00:00:59;29"
        )
        self.assertEqual(
            picture_frame_index_to_label(107892, "30000/1001", DF), "01:00:00;00"
        )
        self.assertEqual(
            picture_frame_index_to_label(215784, "60000/1001", DF), "01:00:00;00"
        )
        self.assertEqual(
            picture_frame_index_to_label(86400, "24000/1001", NDF), "01:00:00:00"
        )
        self.assertEqual(
            picture_frame_index_to_label(3600, "60000/1001", DF), "00:01:00;02"
        )

    def test_reverse_uses_df_separator_and_ndf_separator(self):
        parsed_df = picture_frame_index_to_timecode(1800, "30000/1001", DF)
        self.assertEqual(parsed_df.separator, ";")
        parsed_ndf = picture_frame_index_to_timecode(1800, "30000/1001", NDF)
        self.assertEqual(parsed_ndf.separator, ":")

    def test_reverse_round_trip_all_profiles(self):
        cases = [
            ("24000/1001", NDF, 20000),
            ("24/1", NDF, 20000),
            ("25/1", NDF, 20000),
            ("30000/1001", NDF, 20000),
            ("30000/1001", DF, 20000),
            ("60000/1001", NDF, 10000),  # even indices only
            ("60000/1001", DF, 10000),
        ]
        for rate_id, mode, limit in cases:
            step = 2 if rate_id == "60000/1001" else 1
            for index in range(0, limit, step):
                label = picture_frame_index_to_label(index, rate_id, mode)
                self.assertEqual(
                    f(label, rate_id, mode), index, (rate_id, mode, index)
                )

    def test_reverse_odd_5994_frame_is_pair_resolution_limit(self):
        for odd in (1, 3, 3599, 215783):
            with self.assertRaises(PairResolutionLimitError, msg=str(odd)) as ctx:
                picture_frame_index_to_label(odd, "60000/1001", NDF)
            self.assertEqual(ctx.exception.code, "PAIR_RESOLUTION_LIMIT")
        with self.assertRaises(PairResolutionLimitError):
            picture_frame_index_to_label(1, "60000/1001", DF)

    def test_reverse_rejects_negative_and_non_integer(self):
        for bad in (-1, -100, 1.5, "1800", True, None):
            with self.assertRaises(InvalidTimecodeError, msg=repr(bad)):
                picture_frame_index_to_label(bad, "24/1", NDF)

    def test_reverse_illegal_combination_rejected(self):
        with self.assertRaises(InvalidCombinationError):
            picture_frame_index_to_label(0, "25/1", DF)

    def test_parsed_fields_are_exact_integers(self):
        p = parse_timecode("00:01:00;02", "30000/1001", DF)
        for value in (p.hours, p.minutes, p.seconds, p.frames,
                      p.nominal_label_ordinal, p.label_index,
                      p.picture_frame_index):
            self.assertIsInstance(value, int)
            self.assertNotIsInstance(value, bool)
        self.assertEqual(
            (p.hours, p.minutes, p.seconds, p.frames), (0, 1, 0, 2)
        )
        self.assertEqual(p.nominal_label_ordinal, 1802)
        self.assertEqual(p.label_index, 1800)
        self.assertEqual(p.picture_frame_index, 1800)
        self.assertEqual(p.format(), "00:01:00;02")


if __name__ == "__main__":
    unittest.main()
