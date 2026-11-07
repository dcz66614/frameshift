"""T006 legal hypothesis enumeration tests (PROJECT_BOOK §5.5 / §6.2).

The enumeration contract under test:

- UNKNOWN rate / mode / endpoint fields enumerate; only the 7 legal
  rate/mode pairs (PROJECT_BOOK §4.3) survive, times 2 endpoints,
  so a fully unknown declaration yields exactly 14 hypotheses —
  never more, never a guessed "most likely" one.
- Hypotheses are sorted by hypothesis id (lexicographic, the
  Oracle's order) and each one carries its exact RateProfile, its
  mode and endpoint, a legality reason, and a separator-hint flag.
- An explicit but illegal declaration (e.g. 23.976 + DF) yields
  zero hypotheses, status NO_VALID_HYPOTHESIS and error code
  DECLARATION_CONFLICT — the declaration is never silently
  corrected or rewritten to NDF.
- The separator ';' / ':' is only a syntax hint: ';' under an
  explicit NDF declaration warns SEPARATOR_STYLE_MISMATCH (the
  declaration wins); ':' is neutral and never warns.
- Status is the candidate-count status: 0 -> NO_VALID_HYPOTHESIS,
  1 -> UNAMBIGUOUS_WITHIN_MODEL, >= 2 -> AMBIGUOUS (candidate
  level; the final §7.5 status additionally needs the T007 result
  comparison).

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_hypotheses*.py" -v
"""

import os
import sys
import unittest

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift.hypotheses import (  # noqa: E402
    AMBIGUOUS,
    DECLARATION_CONFLICT,
    MAX_HYPOTHESES,
    NO_VALID_HYPOTHESIS,
    SEPARATOR_STYLE_MISMATCH,
    UNAMBIGUOUS_WITHIN_MODEL,
    UNKNOWN,
    Declarations,
    EnumerationResult,
    ExcludedCombination,
    Hypothesis,
    InvalidDeclarationError,
    candidate_status,
    enumerate_hypotheses,
    hypothesis_id,
    legality_reason,
    separator_hint,
)
from frameshift.rates import is_legal_combination  # noqa: E402

ALL_UNKNOWN = {
    "source_rate_hint": "UNKNOWN",
    "timecode_mode_hint": "UNKNOWN",
    "interval_convention_hint": "UNKNOWN",
    "target_timeline_rate": "24000/1001",
}

# The 14 hypotheses of a fully unknown declaration, in
# lexicographic hypothesis-id order (the Oracle's order).
ALL_FOURTEEN_IDS = (
    "24/1|NDF|CLOSED",
    "24/1|NDF|HALF_OPEN",
    "24000/1001|NDF|CLOSED",
    "24000/1001|NDF|HALF_OPEN",
    "25/1|NDF|CLOSED",
    "25/1|NDF|HALF_OPEN",
    "30000/1001|DF|CLOSED",
    "30000/1001|DF|HALF_OPEN",
    "30000/1001|NDF|CLOSED",
    "30000/1001|NDF|HALF_OPEN",
    "60000/1001|DF|CLOSED",
    "60000/1001|DF|HALF_OPEN",
    "60000/1001|NDF|CLOSED",
    "60000/1001|NDF|HALF_OPEN",
)


def _decl(**overrides):
    doc = dict(ALL_UNKNOWN)
    doc.update(overrides)
    return doc


class TestHypothesisId(unittest.TestCase):
    def test_id_format(self):
        self.assertEqual(
            hypothesis_id("30000/1001", "DF", "HALF_OPEN"),
            "30000/1001|DF|HALF_OPEN",
        )

    def test_id_normalises_display_name(self):
        self.assertEqual(
            hypothesis_id("29.97", "DF", "HALF_OPEN"),
            "30000/1001|DF|HALF_OPEN",
        )

    def test_id_rejects_unknown_mode(self):
        with self.assertRaises(InvalidDeclarationError):
            hypothesis_id("30000/1001", "XX", "HALF_OPEN")

    def test_id_rejects_unknown_endpoint(self):
        with self.assertRaises(InvalidDeclarationError):
            hypothesis_id("30000/1001", "NDF", "BOTH")


class TestDeclarations(unittest.TestCase):
    def test_from_dict_round_trip(self):
        decl = Declarations.from_dict(ALL_UNKNOWN)
        self.assertEqual(decl.source_rate_hint, "UNKNOWN")
        self.assertEqual(decl.timecode_mode_hint, "UNKNOWN")
        self.assertEqual(decl.interval_convention_hint, "UNKNOWN")
        self.assertEqual(decl.target_timeline_rate, "24000/1001")
        self.assertEqual(decl.to_dict(), ALL_UNKNOWN)

    def test_from_dict_normalises_display_name_rate_hint(self):
        # T006: a rate hint display name still normalises to the
        # canonical rate id. Canonical mode / endpoint hints pass
        # through unchanged.
        decl = Declarations.from_dict(
            {
                "source_rate_hint": "29.97",
                "timecode_mode_hint": "NDF",
                "interval_convention_hint": "HALF_OPEN",
            }
        )
        self.assertEqual(decl.source_rate_hint, "30000/1001")
        self.assertEqual(decl.timecode_mode_hint, "NDF")
        self.assertEqual(decl.interval_convention_hint, "HALF_OPEN")
        self.assertIsNone(decl.target_timeline_rate)

    def test_from_dict_keeps_lowercase_hints_verbatim(self):
        # FIX-T013 (R-04): hint values are matched strictly — no
        # case folding. Lowercase hints are kept verbatim (they
        # match no candidate at enumeration time, exactly as the
        # Oracle's strict-equality enumerateHypotheses rejects them).
        decl = Declarations.from_dict(
            {
                "source_rate_hint": "unknown",
                "timecode_mode_hint": "ndf",
                "interval_convention_hint": "half_open",
            }
        )
        self.assertEqual(decl.source_rate_hint, "unknown")
        self.assertEqual(decl.timecode_mode_hint, "ndf")
        self.assertEqual(decl.interval_convention_hint, "half_open")

    def test_from_dict_keeps_unknown_rate_value_verbatim(self):
        # An unknown rate *value* is a conflict for enumeration, not
        # a malformed document: it must survive to the
        # DECLARATION_CONFLICT path.
        decl = Declarations.from_dict(_decl(source_rate_hint="30/1"))
        self.assertEqual(decl.source_rate_hint, "30/1")

    def test_from_dict_rejects_non_dict(self):
        with self.assertRaises(InvalidDeclarationError):
            Declarations.from_dict("UNKNOWN")

    def test_from_dict_rejects_missing_key(self):
        with self.assertRaises(InvalidDeclarationError):
            Declarations.from_dict(
                {"source_rate_hint": "UNKNOWN", "timecode_mode_hint": "UNKNOWN"}
            )

    def test_from_dict_rejects_non_string_hint(self):
        with self.assertRaises(InvalidDeclarationError):
            Declarations.from_dict(_decl(source_rate_hint=24))

    def test_from_dict_rejects_empty_hint(self):
        with self.assertRaises(InvalidDeclarationError):
            Declarations.from_dict(_decl(timecode_mode_hint="  "))


class TestLowercaseHints(unittest.TestCase):
    """FIX-T013 (R-04): lowercase hints are strictly rejected.

    Python used to case-fold hints (``"ndf"`` -> ``"NDF"``), so a
    lowercase mode hint enumerated 10 hypotheses while the Oracle's
    strict-equality ``enumerateHypotheses`` returned 0. The
    convention is now strict on both sides: a lowercase hint
    matches no candidate and the analysis reports
    ``NO_VALID_HYPOTHESIS`` / ``DECLARATION_CONFLICT``. The Oracle
    side of this contract is nailed down by the matching tests in
    ``web/oracle/fixturesOracle.test.ts``.
    """

    def test_lowercase_mode_hint_enumerates_zero(self):
        result = enumerate_hypotheses(_decl(timecode_mode_hint="ndf"))
        self.assertEqual(result.count, 0)
        self.assertEqual(result.hypotheses, ())
        self.assertEqual(result.status, NO_VALID_HYPOTHESIS)
        self.assertEqual(result.error_code, DECLARATION_CONFLICT)

    def test_lowercase_endpoint_hint_enumerates_zero(self):
        result = enumerate_hypotheses(
            _decl(interval_convention_hint="half_open")
        )
        self.assertEqual(result.count, 0)
        self.assertEqual(result.status, NO_VALID_HYPOTHESIS)
        self.assertEqual(result.error_code, DECLARATION_CONFLICT)

    def test_lowercase_unknown_enumerates_zero(self):
        # "unknown" is not the canonical "UNKNOWN" literal on either
        # side: rate, mode and endpoint all fail the strict match.
        for overrides in (
            {"source_rate_hint": "unknown"},
            {"timecode_mode_hint": "unknown"},
            {"interval_convention_hint": "unknown"},
        ):
            with self.subTest(overrides=overrides):
                result = enumerate_hypotheses(_decl(**overrides))
                self.assertEqual(result.count, 0)
                self.assertEqual(result.status, NO_VALID_HYPOTHESIS)
                self.assertEqual(result.error_code, DECLARATION_CONFLICT)

    def test_lowercase_hint_analyze_is_no_valid_hypothesis(self):
        from frameshift.analyze import analyze  # noqa: PLC0415 - local import keeps this module enumeration-only at import time

        for overrides in (
            {"timecode_mode_hint": "ndf"},
            {"interval_convention_hint": "half_open"},
            {"source_rate_hint": "unknown"},
        ):
            with self.subTest(overrides=overrides):
                decl = _decl(**overrides)
                doc = {
                    "schema": "frameshift.edit-list/v1",
                    "id": "R04-LOWER",
                    "source_kind": "AI_GENERATED",
                    "declarations": decl,
                    "segments": [
                        {
                            "id": "C001",
                            "source_in": "00:00:00:00",
                            "source_out": "01:00:00:00",
                        },
                    ],
                }
                result = analyze(doc)
                self.assertEqual(result["status"], NO_VALID_HYPOTHESIS)
                self.assertEqual(result["error_code"], DECLARATION_CONFLICT)
                self.assertEqual(result["hypothesis_count"], 0)


class TestSeparatorHint(unittest.TestCase):
    def test_semicolon_suggests_df(self):
        self.assertEqual(separator_hint("00:01:00;02"), "DF")

    def test_colon_is_not_df(self):
        self.assertEqual(separator_hint("00:01:00:02"), "NDF")

    def test_unparseable_label_has_no_hint(self):
        self.assertIsNone(separator_hint("not-a-label"))
        self.assertIsNone(separator_hint(""))
        self.assertIsNone(separator_hint(None))
        self.assertIsNone(separator_hint(42))


class TestFullEnumeration(unittest.TestCase):
    def test_all_unknown_yields_fourteen(self):
        result = enumerate_hypotheses(ALL_UNKNOWN)
        self.assertEqual(result.count, 14)
        self.assertEqual(result.count, MAX_HYPOTHESES)
        self.assertEqual(result.hypothesis_ids, ALL_FOURTEEN_IDS)
        self.assertEqual(result.status, AMBIGUOUS)
        self.assertIsNone(result.error_code)
        self.assertEqual(result.warnings, ())

    def test_all_unknown_excludes_exactly_three_illegal_combos(self):
        result = enumerate_hypotheses(ALL_UNKNOWN)
        excluded = [(item.rate, item.mode) for item in result.excluded_combinations]
        self.assertEqual(
            excluded,
            [
                ("24/1", "DF"),
                ("24000/1001", "DF"),
                ("25/1", "DF"),
            ],
        )
        for item in result.excluded_combinations:
            self.assertIsInstance(item, ExcludedCombination)
            # The reason names the standard; it is never empty.
            self.assertIn("SMPTE ST 12-1", item.reason)
            self.assertNotIn("NDF", item.reason.split(";", 1)[0])

    def test_hypotheses_are_sorted_by_id(self):
        result = enumerate_hypotheses(ALL_UNKNOWN)
        ids = list(result.hypothesis_ids)
        self.assertEqual(ids, sorted(ids))

    def test_every_hypothesis_is_legal(self):
        result = enumerate_hypotheses(ALL_UNKNOWN)
        for hyp in result.hypotheses:
            self.assertTrue(
                is_legal_combination(hyp.rate, hyp.mode),
                hyp.id,
            )
            self.assertEqual(hyp.id, f"{hyp.rate}|{hyp.mode}|{hyp.endpoint}")

    def test_every_hypothesis_carries_profile_mode_endpoint_reason(self):
        result = enumerate_hypotheses(ALL_UNKNOWN)
        for hyp in result.hypotheses:
            self.assertIsInstance(hyp, Hypothesis)
            self.assertEqual(hyp.profile.rate_id, hyp.rate)
            self.assertEqual(hyp.mode, hyp.id.split("|")[1])
            self.assertEqual(hyp.endpoint, hyp.id.split("|")[2])
            self.assertTrue(hyp.legality_reason, hyp.id)
            self.assertIsInstance(hyp.separator_mismatch, bool)
            detail = hyp.to_detail_dict()
            self.assertEqual(detail["rate"], hyp.rate)
            self.assertEqual(detail["legality_reason"], hyp.legality_reason)
            self.assertEqual(
                detail["separator_mismatch"], hyp.separator_mismatch
            )
            self.assertIn("picture_rate", detail)
            self.assertIn("pictures_per_label", detail)

    def test_5994_pair_profile_in_detail(self):
        result = enumerate_hypotheses(ALL_UNKNOWN)
        pair = [h for h in result.hypotheses if h.rate == "60000/1001"]
        self.assertEqual(len(pair), 4)
        for hyp in pair:
            self.assertEqual(hyp.profile.pictures_per_label, 2)
            self.assertEqual(hyp.profile.nominal_label_rate, 30)

    def test_to_dict_is_oracle_shape(self):
        result = enumerate_hypotheses(ALL_UNKNOWN)
        hyp = result.hypotheses[0]
        self.assertEqual(
            hyp.to_dict(),
            {
                "id": "24/1|NDF|CLOSED",
                "rate": "24/1",
                "mode": "NDF",
                "endpoint": "CLOSED",
            },
        )
        self.assertEqual(
            list(hyp.to_dict()), ["id", "rate", "mode", "endpoint"]
        )

    def test_no_probability_ranking(self):
        # §5.5 / T006: no probability ordering, no LLM, no default
        # "most likely" choice. A hypothesis must not carry any
        # score / rank / probability field.
        result = enumerate_hypotheses(ALL_UNKNOWN)
        for hyp in result.hypotheses:
            for forbidden in ("score", "rank", "probability", "likelihood"):
                self.assertFalse(hasattr(hyp, forbidden), (hyp.id, forbidden))
                self.assertNotIn(forbidden, hyp.to_detail_dict())
        self.assertEqual(result.hypotheses[0].id, "24/1|NDF|CLOSED")

    def test_enumeration_is_deterministic(self):
        first = enumerate_hypotheses(ALL_UNKNOWN)
        second = enumerate_hypotheses(ALL_UNKNOWN)
        self.assertEqual(first, second)
        self.assertEqual(first.to_dict(), second.to_dict())

    def test_narrowing_notes_state_the_unknowns(self):
        result = enumerate_hypotheses(ALL_UNKNOWN)
        notes = "\n".join(result.narrowing_notes)
        self.assertIn("all 5 rates considered", notes)
        self.assertIn("both modes", notes)
        self.assertIn("both endpoints", notes)
        self.assertIn("7 of 7", notes)
        self.assertIn("enumerated 14", notes)

    def test_no_float_in_source(self):
        # No floating-point value is used as a truth value (§9.4).
        path = os.path.join(
            os.path.dirname(__file__), "..", "..", "src_py",
            "frameshift", "hypotheses.py",
        )
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotIn("float(", source)
        self.assertNotIn("float (", source)


class TestNarrowing(unittest.TestCase):
    def test_rate_unknown_endpoint_half_open_is_seven(self):
        # FS-025 shape: rate + mode unknown, endpoint fixed.
        result = enumerate_hypotheses(
            _decl(interval_convention_hint="HALF_OPEN")
        )
        self.assertEqual(result.count, 7)
        self.assertEqual(result.status, AMBIGUOUS)
        self.assertEqual(
            result.hypothesis_ids,
            (
                "24/1|NDF|HALF_OPEN",
                "24000/1001|NDF|HALF_OPEN",
                "25/1|NDF|HALF_OPEN",
                "30000/1001|DF|HALF_OPEN",
                "30000/1001|NDF|HALF_OPEN",
                "60000/1001|DF|HALF_OPEN",
                "60000/1001|NDF|HALF_OPEN",
            ),
        )

    def test_mode_unknown_at_2997_is_two(self):
        # FS-026 shape: rate + endpoint fixed, mode unknown.
        result = enumerate_hypotheses(
            _decl(
                source_rate_hint="30000/1001",
                interval_convention_hint="HALF_OPEN",
            )
        )
        self.assertEqual(result.count, 2)
        self.assertEqual(
            result.hypothesis_ids,
            ("30000/1001|DF|HALF_OPEN", "30000/1001|NDF|HALF_OPEN"),
        )
        self.assertEqual(result.status, AMBIGUOUS)
        self.assertEqual(result.excluded_combinations, ())

    def test_endpoint_unknown_at_2997_ndf_is_two(self):
        # FS-027 shape: rate + mode fixed, endpoint unknown.
        result = enumerate_hypotheses(
            _decl(
                source_rate_hint="30000/1001",
                timecode_mode_hint="NDF",
            )
        )
        self.assertEqual(result.count, 2)
        self.assertEqual(
            result.hypothesis_ids,
            ("30000/1001|NDF|CLOSED", "30000/1001|NDF|HALF_OPEN"),
        )

    def test_single_explicit_legal_combination(self):
        result = enumerate_hypotheses(
            _decl(
                source_rate_hint="30000/1001",
                timecode_mode_hint="NDF",
                interval_convention_hint="HALF_OPEN",
            )
        )
        self.assertEqual(result.count, 1)
        self.assertEqual(result.status, UNAMBIGUOUS_WITHIN_MODEL)
        self.assertIsNone(result.error_code)
        self.assertEqual(
            result.hypothesis_ids, ("30000/1001|NDF|HALF_OPEN",)
        )

    def test_narrowing_notes_name_the_fixed_dimensions(self):
        result = enumerate_hypotheses(
            _decl(source_rate_hint="30000/1001")
        )
        notes = "\n".join(result.narrowing_notes)
        self.assertIn("rates narrowed to 1 of 5", notes)
        self.assertIn("both modes", notes)
        self.assertIn("both endpoints", notes)
        self.assertIn("legal rate/mode combinations: 2 of 7", notes)
        self.assertIn("enumerated 4", notes)

    def test_accepts_declarations_object(self):
        decl = Declarations.from_dict(_decl(source_rate_hint="25/1"))
        result = enumerate_hypotheses(decl)
        self.assertEqual(result.count, 2)
        self.assertEqual(
            result.hypothesis_ids,
            ("25/1|NDF|CLOSED", "25/1|NDF|HALF_OPEN"),
        )


class TestDeclarationConflict(unittest.TestCase):
    def test_23976_df_is_no_valid_hypothesis(self):
        # FS-017 shape: 23.976 + DF is illegal (§4.3).
        result = enumerate_hypotheses(
            _decl(source_rate_hint="24000/1001", timecode_mode_hint="DF")
        )
        self.assertEqual(result.count, 0)
        self.assertEqual(result.hypotheses, ())
        self.assertEqual(result.status, NO_VALID_HYPOTHESIS)
        self.assertEqual(result.error_code, DECLARATION_CONFLICT)
        self.assertEqual(len(result.excluded_combinations), 1)
        item = result.excluded_combinations[0]
        self.assertEqual((item.rate, item.mode), ("24000/1001", "DF"))
        self.assertIn("SMPTE ST 12-1 §7.2", item.reason)
        self.assertIn("DECLARATION_CONFLICT", "\n".join(result.narrowing_notes))

    def test_24_df_and_25_df_conflict(self):
        # FS-018 / FS-019 shapes.
        for rate_id in ("24/1", "25/1"):
            with self.subTest(rate=rate_id):
                result = enumerate_hypotheses(
                    _decl(source_rate_hint=rate_id, timecode_mode_hint="DF")
                )
                self.assertEqual(result.status, NO_VALID_HYPOTHESIS)
                self.assertEqual(result.error_code, DECLARATION_CONFLICT)
                self.assertEqual(result.count, 0)

    def test_illegal_combo_is_not_rewritten_to_ndf(self):
        # The excluded DF combination must not reappear as an NDF
        # hypothesis for the same explicit declaration.
        result = enumerate_hypotheses(
            _decl(source_rate_hint="24000/1001", timecode_mode_hint="DF")
        )
        self.assertEqual(result.hypothesis_ids, ())

    def test_unknown_rate_value_conflicts(self):
        result = enumerate_hypotheses(_decl(source_rate_hint="30/1"))
        self.assertEqual(result.status, NO_VALID_HYPOTHESIS)
        self.assertEqual(result.error_code, DECLARATION_CONFLICT)
        self.assertEqual(result.count, 0)
        self.assertIn("no supported rate matches", "\n".join(result.narrowing_notes))

    def test_unknown_mode_value_conflicts(self):
        result = enumerate_hypotheses(_decl(timecode_mode_hint="XX"))
        self.assertEqual(result.status, NO_VALID_HYPOTHESIS)
        self.assertEqual(result.error_code, DECLARATION_CONFLICT)

    def test_unknown_endpoint_value_conflicts(self):
        result = enumerate_hypotheses(_decl(interval_convention_hint="BOTH"))
        self.assertEqual(result.status, NO_VALID_HYPOTHESIS)
        self.assertEqual(result.error_code, DECLARATION_CONFLICT)

    def test_conflict_result_is_a_valid_enumeration_result(self):
        result = enumerate_hypotheses(
            _decl(source_rate_hint="25/1", timecode_mode_hint="DF")
        )
        self.assertIsInstance(result, EnumerationResult)
        self.assertEqual(result.to_dict()["hypothesis_count"], 0)
        self.assertEqual(result.to_dict()["status"], NO_VALID_HYPOTHESIS)


class TestCandidateStatus(unittest.TestCase):
    def test_status_by_count(self):
        self.assertEqual(candidate_status(0), NO_VALID_HYPOTHESIS)
        self.assertEqual(candidate_status(1), UNAMBIGUOUS_WITHIN_MODEL)
        self.assertEqual(candidate_status(2), AMBIGUOUS)
        self.assertEqual(candidate_status(14), AMBIGUOUS)

    def test_status_rejects_bad_counts(self):
        with self.assertRaises(InvalidDeclarationError):
            candidate_status(-1)
        with self.assertRaises(InvalidDeclarationError):
            candidate_status(1.5)
        with self.assertRaises(InvalidDeclarationError):
            candidate_status(True)


class TestLegalityReason(unittest.TestCase):
    def test_each_legal_combo_has_a_reason(self):
        for rate_id, mode in (
            ("24000/1001", "NDF"),
            ("24/1", "NDF"),
            ("25/1", "NDF"),
            ("30000/1001", "NDF"),
            ("30000/1001", "DF"),
            ("60000/1001", "NDF"),
            ("60000/1001", "DF"),
        ):
            with self.subTest(rate=rate_id, mode=mode):
                reason = legality_reason(rate_id, mode)
                self.assertTrue(reason)
        self.assertIn("SMPTE", legality_reason("24000/1001", "NDF"))
        self.assertIn("SMPTE", legality_reason("25/1", "NDF"))
        self.assertIn("frame-pair", legality_reason("60000/1001", "DF"))

    def test_illegal_combo_raises(self):
        from frameshift.rates import InvalidCombinationError

        with self.assertRaises(InvalidCombinationError):
            legality_reason("24000/1001", "DF")


class TestSeparatorMismatch(unittest.TestCase):
    SEGMENTS_SEMICOLON = [
        {"id": "C001", "source_in": "00:00:00;00", "source_out": "00:00:01;00"}
    ]
    SEGMENTS_COLON = [
        {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:01:00"}
    ]
    SEGMENTS_MIXED = [
        {"id": "C001", "source_in": "00:00:00:00", "source_out": "00:00:01;00"}
    ]

    def test_ndf_hint_with_semicolon_warns(self):
        # FS-038 shape: explicit NDF, ';' labels.
        result = enumerate_hypotheses(
            _decl(
                source_rate_hint="30000/1001",
                timecode_mode_hint="NDF",
                interval_convention_hint="HALF_OPEN",
            ),
            segments=self.SEGMENTS_SEMICOLON,
        )
        self.assertEqual(result.warnings, (SEPARATOR_STYLE_MISMATCH,))
        self.assertEqual(result.count, 1)
        self.assertTrue(result.hypotheses[0].separator_mismatch)
        self.assertEqual(result.status, UNAMBIGUOUS_WITHIN_MODEL)

    def test_ndf_hint_with_colon_does_not_warn(self):
        result = enumerate_hypotheses(
            _decl(
                source_rate_hint="30000/1001",
                timecode_mode_hint="NDF",
                interval_convention_hint="HALF_OPEN",
            ),
            segments=self.SEGMENTS_COLON,
        )
        self.assertEqual(result.warnings, ())
        self.assertFalse(result.hypotheses[0].separator_mismatch)

    def test_df_hint_with_semicolon_does_not_warn(self):
        result = enumerate_hypotheses(
            _decl(
                source_rate_hint="30000/1001",
                timecode_mode_hint="DF",
                interval_convention_hint="HALF_OPEN",
            ),
            segments=self.SEGMENTS_SEMICOLON,
        )
        self.assertEqual(result.warnings, ())
        self.assertFalse(result.hypotheses[0].separator_mismatch)

    def test_df_hint_with_colon_does_not_warn(self):
        # ':' is neutral: it is used for both DF and NDF labels.
        result = enumerate_hypotheses(
            _decl(
                source_rate_hint="30000/1001",
                timecode_mode_hint="DF",
                interval_convention_hint="HALF_OPEN",
            ),
            segments=self.SEGMENTS_COLON,
        )
        self.assertEqual(result.warnings, ())
        self.assertFalse(result.hypotheses[0].separator_mismatch)

    def test_unknown_mode_no_top_level_warning_but_ndf_flagged(self):
        result = enumerate_hypotheses(
            _decl(source_rate_hint="30000/1001"),
            segments=self.SEGMENTS_SEMICOLON,
        )
        self.assertEqual(result.warnings, ())
        by_id = {h.id: h for h in result.hypotheses}
        for hyp in result.hypotheses:
            if hyp.mode == "NDF":
                self.assertTrue(hyp.separator_mismatch, hyp.id)
            else:
                self.assertFalse(hyp.separator_mismatch, hyp.id)

    def test_mixed_separator_second_label_warns(self):
        result = enumerate_hypotheses(
            _decl(
                source_rate_hint="30000/1001",
                timecode_mode_hint="NDF",
                interval_convention_hint="HALF_OPEN",
            ),
            segments=self.SEGMENTS_MIXED,
        )
        self.assertEqual(result.warnings, (SEPARATOR_STYLE_MISMATCH,))

    def test_no_segments_no_warning(self):
        result = enumerate_hypotheses(
            _decl(
                source_rate_hint="30000/1001",
                timecode_mode_hint="NDF",
                interval_convention_hint="HALF_OPEN",
            )
        )
        self.assertEqual(result.warnings, ())

    def test_malformed_segments_rejected(self):
        with self.assertRaises(InvalidDeclarationError):
            enumerate_hypotheses(ALL_UNKNOWN, segments="not-a-list")
        with self.assertRaises(InvalidDeclarationError):
            enumerate_hypotheses(ALL_UNKNOWN, segments=["00:00:00:00"])
        with self.assertRaises(InvalidDeclarationError):
            enumerate_hypotheses(
                ALL_UNKNOWN, segments=[{"source_in": 42}]
            )

    def test_malformed_declarations_rejected(self):
        with self.assertRaises(InvalidDeclarationError):
            enumerate_hypotheses("UNKNOWN")
        with self.assertRaises(InvalidDeclarationError):
            enumerate_hypotheses({"source_rate_hint": "UNKNOWN"})


if __name__ == "__main__":
    unittest.main()
