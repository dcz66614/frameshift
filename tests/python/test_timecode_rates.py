"""T002 rate-profile tests (PROJECT_BOOK §4.1/§4.3/§5.1).

Covers: the 5 exact rate profiles, the 7 legal rate/mode
combinations, rejection (never silent rewrite to NDF) of every
illegal combination, and that no conversion value is produced with
floating-point arithmetic (source scan for a float() call).
"""

import os
import sys
import unittest
from fractions import Fraction

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift import rates  # noqa: E402
from frameshift.rates import (  # noqa: E402
    DF,
    NDF,
    InvalidCombinationError,
    InvalidRateError,
    RateProfile,
    all_profiles,
    get_profile,
    get_profile_for_mode,
    is_legal_combination,
    legal_combinations,
)


class TestFiveExactProfiles(unittest.TestCase):
    def test_five_profiles_in_spec_order(self):
        profiles = all_profiles()
        self.assertEqual(len(profiles), 5)
        self.assertEqual(
            [p.rate_id for p in profiles],
            ["24000/1001", "24/1", "25/1", "30000/1001", "60000/1001"],
        )
        self.assertEqual(
            [p.display_name for p in profiles],
            ["23.976", "24", "25", "29.97", "59.94"],
        )

    def test_profile_tuples_match_spec_section_5_1(self):
        expected = {
            # rate_id: (num, den, label_rate, pics/label, drop, modes)
            "24000/1001": (24000, 1001, 24, 1, 0, {NDF}),
            "24/1": (24, 1, 24, 1, 0, {NDF}),
            "25/1": (25, 1, 25, 1, 0, {NDF}),
            "30000/1001": (30000, 1001, 30, 1, 2, {NDF, DF}),
            "60000/1001": (60000, 1001, 30, 2, 2, {NDF, DF}),
        }
        for rate_id, (num, den, label_rate, ppl, drop, modes) in expected.items():
            p = get_profile(rate_id)
            self.assertEqual(
                (p.picture_rate_num, p.picture_rate_den,
                 p.nominal_label_rate, p.pictures_per_label,
                 p.drop_count, set(p.allowed_modes)),
                (num, den, label_rate, ppl, drop, modes),
                rate_id,
            )

    def test_picture_rate_is_exact_fraction(self):
        self.assertEqual(get_profile("24000/1001").picture_rate, Fraction(24000, 1001))
        self.assertEqual(get_profile("30000/1001").picture_rate, Fraction(30000, 1001))
        self.assertEqual(get_profile("60000/1001").picture_rate, Fraction(60000, 1001))
        self.assertEqual(get_profile("24/1").picture_rate, Fraction(24, 1))
        self.assertEqual(get_profile("25/1").picture_rate, Fraction(25, 1))
        for p in all_profiles():
            self.assertIsInstance(p.picture_rate, Fraction)

    def test_5994_is_frame_pair_not_60_labels(self):
        p = get_profile("60000/1001")
        # SMPTE ST 12-1 frame-pair: nominal label rate 30 pair/s,
        # one label = 2 picture frames. Never 60 labels/s.
        self.assertEqual(p.nominal_label_rate, 30)
        self.assertEqual(p.pictures_per_label, 2)
        self.assertNotEqual(p.nominal_label_rate, 60)

    def test_profiles_are_frozen_dataclasses(self):
        p = get_profile("30000/1001")
        self.assertIsInstance(p, RateProfile)
        with self.assertRaises(AttributeError):
            p.picture_rate_num = 30  # type: ignore[attr-defined]

    def test_lookup_by_display_name_fraction_and_pair(self):
        self.assertEqual(get_profile("23.976").rate_id, "24000/1001")
        self.assertEqual(get_profile("29.97").rate_id, "30000/1001")
        self.assertEqual(get_profile("59.94").rate_id, "60000/1001")
        self.assertEqual(get_profile("24").rate_id, "24/1")
        self.assertEqual(get_profile("25").rate_id, "25/1")
        self.assertEqual(get_profile(Fraction(30000, 1001)).rate_id, "30000/1001")
        self.assertEqual(get_profile(Fraction(24000, 1001)).rate_id, "24000/1001")
        self.assertEqual(get_profile((60000, 1001)).rate_id, "60000/1001")
        self.assertEqual(get_profile((24, 1)).rate_id, "24/1")

    def test_unknown_rate_is_rejected_not_approximated(self):
        for bad in ("30/1", "60/1", "23.98", "29.9", Fraction(30, 1),
                    Fraction(60000, 1000), (30, 1), "", None, 29.97):
            with self.assertRaises(InvalidRateError, msg=repr(bad)):
                get_profile(bad)


class TestSevenLegalCombinations(unittest.TestCase):
    def test_exactly_seven_legal_combinations(self):
        expected = {
            ("24000/1001", NDF),
            ("24/1", NDF),
            ("25/1", NDF),
            ("30000/1001", NDF),
            ("30000/1001", DF),
            ("60000/1001", NDF),
            ("60000/1001", DF),
        }
        self.assertEqual(set(legal_combinations()), expected)
        self.assertEqual(len(legal_combinations()), 7)

    def test_is_legal_combination(self):
        for rate_id, mode in legal_combinations():
            self.assertTrue(is_legal_combination(rate_id, mode))
        self.assertTrue(is_legal_combination("29.97", DF))
        self.assertTrue(is_legal_combination("59.94", NDF))

    def test_illegal_df_combinations_rejected_not_rewritten(self):
        # PROJECT_BOOK §4.3: 23.976 / 24 / 25 have no DF mode.
        for rate_id in ("24000/1001", "24/1", "25/1"):
            self.assertFalse(is_legal_combination(rate_id, DF))
            with self.assertRaises(InvalidCombinationError) as ctx:
                get_profile_for_mode(rate_id, DF)
            self.assertEqual(ctx.exception.code, "INVALID_RATE_MODE_COMBINATION")
            # The error must state the reason, not silently fall back.
            self.assertIn("DF", str(ctx.exception))
            self.assertIn("NDF", str(ctx.exception))

    def test_unknown_mode_rejected(self):
        with self.assertRaises(InvalidCombinationError):
            get_profile_for_mode("30000/1001", "DROP")
        with self.assertRaises(InvalidCombinationError):
            get_profile_for_mode("30000/1001", "")
        self.assertFalse(is_legal_combination("30000/1001", "DROP"))
        self.assertFalse(is_legal_combination("not-a-rate", NDF))

    def test_legal_profile_returned_for_each_combination(self):
        for rate_id, mode in legal_combinations():
            profile = get_profile_for_mode(rate_id, mode)
            self.assertEqual(profile.rate_id, rate_id)
            self.assertIn(mode, profile.allowed_modes)


class TestNoFloatInCore(unittest.TestCase):
    def test_rates_and_timecode_contain_no_float_call(self):
        src_dir = os.path.join(
            os.path.dirname(__file__), "..", "..", "src_py", "frameshift"
        )
        for filename in ("rates.py", "timecode.py"):
            with open(os.path.join(src_dir, filename), encoding="utf-8") as fh:
                source = fh.read()
            self.assertNotIn("float(", source, filename)
            self.assertNotIn("float (", source, filename)


if __name__ == "__main__":
    unittest.main()
