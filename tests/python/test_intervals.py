"""T004 interval endpoint tests (PROJECT_BOOK §4.5 / §7.4).

Covers: the §7.4 canonical pair [100, 150) = 50 address units and
[100, 150] = 51 address units on every legal rate/mode profile
(50 / 51 picture frames at 29.97, 100 / 102 at the 59.94 pair
profile — a CLOSED 59.94 endpoint adds one whole frame pair, two
picture frames, not one); the CLOSED single-address case; zero-length
HALF_OPEN and reversed intervals rejected with INVALID_INTERVAL;
non-integer / negative indices and unknown endpoints rejected; DF
minute-boundary intervals (29.97 and 59.94 pair); propagation of
T002 parse rejections (skipped DF label, 59.94 full-frame vendor
label, illegal DF combination); exact Fraction durations; and the
no-float rule for intervals.py.

All expected values are integers or Fraction values; no expected
value is written as a decimal literal. Run from the project root;
on this Linux VM the interpreter is ``python3`` (there is no bare
``python`` command — see ``evidence/environment/ADR-T004.md``):

    PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_intervals*.py" -v
"""

import os
import sys
import unittest
from dataclasses import FrozenInstanceError
from fractions import Fraction

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift.intervals import (  # noqa: E402
    CLOSED,
    HALF_OPEN,
    InvalidIntervalError,
    address_units,
    interval_from_label_indices,
    interval_from_labels,
    picture_frames,
)
from frameshift.rates import InvalidCombinationError, legal_combinations  # noqa: E402
from frameshift.timecode import (  # noqa: E402
    InvalidTimecodeError,
    Unsupported59_94FullFrameProfileError,
)

# The 7 legal (rate_id, mode) profiles (PROJECT_BOOK §4.3 / §10).
LEGAL = legal_combinations()

# pictures_per_label per rate id (PROJECT_BOOK §4.1).
PPL = {
    "24000/1001": 1,
    "24/1": 1,
    "25/1": 1,
    "30000/1001": 1,
    "60000/1001": 2,
}


class TestCanonicalSection74(unittest.TestCase):
    """PROJECT_BOOK §7.4: in=100, out=150 on 29.97 and 59.94 pair."""

    def test_half_open_100_150_2997_is_50_frames(self):
        self.assertEqual(address_units(100, 150, HALF_OPEN), 50)
        self.assertEqual(picture_frames(100, 150, "30000/1001", HALF_OPEN), 50)
        r = interval_from_label_indices(100, 150, "30000/1001", "NDF", HALF_OPEN)
        self.assertEqual(r.address_units, 50)
        self.assertEqual(r.picture_frames, 50)
        self.assertEqual(r.in_picture_frame_index, 100)
        self.assertEqual(r.out_picture_frame_index, 150)
        self.assertEqual(r.duration_seconds, Fraction(1001, 600))

    def test_closed_100_150_2997_is_51_frames(self):
        self.assertEqual(address_units(100, 150, CLOSED), 51)
        self.assertEqual(picture_frames(100, 150, "30000/1001", CLOSED), 51)
        r = interval_from_label_indices(100, 150, "30000/1001", "NDF", CLOSED)
        self.assertEqual(r.address_units, 51)
        self.assertEqual(r.picture_frames, 51)
        self.assertEqual(r.duration_seconds, Fraction(17017, 10000))

    def test_half_open_100_150_5994_pair_is_100_frames(self):
        # 50 address units x 2 pictures per label.
        self.assertEqual(address_units(100, 150, HALF_OPEN), 50)
        self.assertEqual(picture_frames(100, 150, "60000/1001", HALF_OPEN), 100)
        r = interval_from_label_indices(100, 150, "60000/1001", "NDF", HALF_OPEN)
        self.assertEqual(r.address_units, 50)
        self.assertEqual(r.picture_frames, 100)
        self.assertEqual(r.in_picture_frame_index, 200)
        self.assertEqual(r.out_picture_frame_index, 300)
        self.assertEqual(r.duration_seconds, Fraction(1001, 600))

    def test_closed_100_150_5994_pair_is_102_frames(self):
        # CLOSED adds ONE frame pair = TWO picture frames, not one.
        self.assertEqual(address_units(100, 150, CLOSED), 51)
        self.assertEqual(picture_frames(100, 150, "60000/1001", CLOSED), 102)
        r = interval_from_label_indices(100, 150, "60000/1001", "NDF", CLOSED)
        self.assertEqual(r.address_units, 51)
        self.assertEqual(r.picture_frames, 102)
        self.assertEqual(r.in_picture_frame_index, 200)
        self.assertEqual(r.out_picture_frame_index, 300)
        self.assertEqual(r.duration_seconds, Fraction(17017, 10000))


class TestAllLegalProfiles(unittest.TestCase):
    def test_half_open_100_150_is_50_units_everywhere(self):
        for rate_id, mode in LEGAL:
            with self.subTest(rate=rate_id, mode=mode):
                self.assertEqual(address_units(100, 150, HALF_OPEN), 50)
                self.assertEqual(
                    picture_frames(100, 150, rate_id, HALF_OPEN),
                    50 * PPL[rate_id],
                )

    def test_closed_100_150_is_51_units_everywhere(self):
        for rate_id, mode in LEGAL:
            with self.subTest(rate=rate_id, mode=mode):
                self.assertEqual(address_units(100, 150, CLOSED), 51)
                self.assertEqual(
                    picture_frames(100, 150, rate_id, CLOSED),
                    51 * PPL[rate_id],
                )

    def test_closed_single_address_is_one_unit_everywhere(self):
        for rate_id, mode in LEGAL:
            with self.subTest(rate=rate_id, mode=mode):
                r = interval_from_label_indices(100, 100, rate_id, mode, CLOSED)
                self.assertEqual(r.address_units, 1)
                self.assertEqual(r.picture_frames, PPL[rate_id])
                self.assertEqual(
                    r.in_picture_frame_index, r.out_picture_frame_index
                )


class TestInvalidIntervals(unittest.TestCase):
    def test_half_open_zero_length_rejected(self):
        for rate_id, mode in LEGAL:
            with self.subTest(rate=rate_id, mode=mode):
                with self.assertRaises(InvalidIntervalError) as ctx:
                    interval_from_label_indices(100, 100, rate_id, mode, HALF_OPEN)
                self.assertEqual(ctx.exception.code, "INVALID_INTERVAL")

    def test_half_open_reversed_rejected(self):
        with self.assertRaises(InvalidIntervalError) as ctx:
            address_units(150, 100, HALF_OPEN)
        self.assertEqual(ctx.exception.code, "INVALID_INTERVAL")

    def test_closed_reversed_rejected(self):
        with self.assertRaises(InvalidIntervalError) as ctx:
            address_units(150, 100, CLOSED)
        self.assertEqual(ctx.exception.code, "INVALID_INTERVAL")

    def test_negative_label_index_rejected(self):
        for bad_in, bad_out in ((-1, 10), (0, -1)):
            with self.subTest(bad_in=bad_in, bad_out=bad_out):
                with self.assertRaises(InvalidIntervalError):
                    address_units(bad_in, bad_out, HALF_OPEN)

    def test_non_integer_label_index_rejected(self):
        # A float index would smuggle inexact arithmetic in; bools
        # are ints in disguise and are rejected too.
        for bad in (100.0, 150.5, True, "100", None):
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidIntervalError):
                    address_units(bad, 150, HALF_OPEN)
                with self.assertRaises(InvalidIntervalError):
                    address_units(100, bad, HALF_OPEN)

    def test_unknown_endpoint_rejected(self):
        for bad in ("OPEN", "HALF-CLOSED", "", "UNKNOWN"):
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidIntervalError) as ctx:
                    address_units(100, 150, bad)
                self.assertEqual(ctx.exception.code, "INVALID_ENDPOINT")

    def test_endpoint_name_is_normalised(self):
        # Mirrors how rates normalises the timecode mode.
        self.assertEqual(address_units(100, 150, "closed"), 51)
        self.assertEqual(address_units(100, 150, " Half_Open "), 50)

    def test_illegal_df_combination_rejected_not_rewritten(self):
        # 23.976 / 24 / 25 have no DF mode (PROJECT_BOOK §4.3).
        for rate_id in ("24000/1001", "24/1", "25/1"):
            with self.subTest(rate=rate_id):
                with self.assertRaises(InvalidCombinationError):
                    interval_from_label_indices(100, 150, rate_id, "DF", CLOSED)
                with self.assertRaises(InvalidCombinationError):
                    interval_from_labels(
                        "00:00:03:10", "00:00:05:00", rate_id, "DF", CLOSED
                    )


class TestIntervalFromLabels(unittest.TestCase):
    def test_2997_ndf_labels(self):
        r = interval_from_labels(
            "00:00:03:10", "00:00:05:00", "30000/1001", "NDF", HALF_OPEN
        )
        self.assertEqual((r.in_label_index, r.out_label_index), (100, 150))
        self.assertEqual((r.in_picture_frame_index, r.out_picture_frame_index), (100, 150))
        self.assertEqual(r.picture_frames, 50)
        self.assertEqual(r.rate_id, "30000/1001")
        self.assertEqual(r.mode, "NDF")
        self.assertEqual(r.endpoint, HALF_OPEN)

    def test_5994_pair_labels(self):
        r = interval_from_labels(
            "00:00:03:10", "00:00:05:00", "60000/1001", "NDF", CLOSED
        )
        self.assertEqual((r.in_label_index, r.out_label_index), (100, 150))
        self.assertEqual((r.in_picture_frame_index, r.out_picture_frame_index), (200, 300))
        self.assertEqual(r.picture_frames, 102)

    def test_2997_df_minute_boundary_half_open_is_one_frame(self):
        # §4.4: 00:00:59;29 -> 00:01:00;02 are consecutive labels.
        r = interval_from_labels(
            "00:00:59;29", "00:01:00;02", "30000/1001", "DF", HALF_OPEN
        )
        self.assertEqual((r.in_label_index, r.out_label_index), (1799, 1800))
        self.assertEqual(r.address_units, 1)
        self.assertEqual(r.picture_frames, 1)

    def test_2997_df_minute_boundary_closed_is_two_frames(self):
        r = interval_from_labels(
            "00:00:59;29", "00:01:00;02", "30000/1001", "DF", CLOSED
        )
        self.assertEqual(r.address_units, 2)
        self.assertEqual(r.picture_frames, 2)

    def test_5994_df_minute_boundary_half_open_is_two_frames(self):
        r = interval_from_labels(
            "00:00:59;29", "00:01:00;02", "60000/1001", "DF", HALF_OPEN
        )
        self.assertEqual((r.in_label_index, r.out_label_index), (1799, 1800))
        self.assertEqual((r.in_picture_frame_index, r.out_picture_frame_index), (3598, 3600))
        self.assertEqual(r.address_units, 1)
        self.assertEqual(r.picture_frames, 2)

    def test_5994_df_minute_boundary_closed_is_four_frames(self):
        r = interval_from_labels(
            "00:00:59;29", "00:01:00;02", "60000/1001", "DF", CLOSED
        )
        self.assertEqual(r.address_units, 2)
        self.assertEqual(r.picture_frames, 4)

    def test_23976_closed_one_hour_is_86401_frames(self):
        r = interval_from_labels(
            "00:00:00:00", "01:00:00:00", "24000/1001", "NDF", CLOSED
        )
        self.assertEqual(r.picture_frames, 86401)
        self.assertEqual(r.duration_seconds, Fraction(86487401, 24000))

    def test_skipped_df_label_propagates_parse_rejection(self):
        # 00:01:00;00 does not exist in DF mode (§5.3).
        with self.assertRaises(InvalidTimecodeError):
            interval_from_labels(
                "00:00:59;29", "00:01:00;00", "30000/1001", "DF", HALF_OPEN
            )

    def test_5994_full_frame_vendor_label_propagates_rejection(self):
        # FF 30..59 is the unsupported vendor profile (§4.2).
        with self.assertRaises(Unsupported59_94FullFrameProfileError) as ctx:
            interval_from_labels(
                "00:00:03:30", "00:00:05:00", "60000/1001", "NDF", HALF_OPEN
            )
        self.assertEqual(
            ctx.exception.code, "UNSUPPORTED_59_94_FULL_FRAME_PROFILE"
        )

    def test_result_is_frozen_and_exactly_typed(self):
        r = interval_from_labels(
            "00:00:03:10", "00:00:05:00", "30000/1001", "NDF", CLOSED
        )
        with self.assertRaises(FrozenInstanceError):
            r.picture_frames = 999  # type: ignore[misc]
        for value in (
            r.in_label_index,
            r.out_label_index,
            r.in_picture_frame_index,
            r.out_picture_frame_index,
            r.address_units,
            r.picture_frames,
        ):
            self.assertIsInstance(value, int, type(value).__name__)
            self.assertNotIsInstance(value, bool)
        self.assertIsInstance(r.duration_seconds, Fraction)


class TestNoFloatInIntervals(unittest.TestCase):
    def test_intervals_contains_no_float_call(self):
        path = os.path.join(
            os.path.dirname(__file__), "..", "..", "src_py", "frameshift",
            "intervals.py",
        )
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotIn("float(", source)
        self.assertNotIn("float (", source)


if __name__ == "__main__":
    unittest.main()
