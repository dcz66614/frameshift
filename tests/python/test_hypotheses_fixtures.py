"""T006 hypothesis fixture tests (PROJECT_BOOK §5.5 / §6 / §7).

Each frozen fixture below carries declarations and a frozen
``expected`` block (status, hypothesis_count, hypothesis_ids,
warnings) that the independent TypeScript BigInt Oracle produced
in T003. These tests recompute the enumeration with the Python
core only (T002 rates + T006 hypotheses) and compare the full
enumeration — count, ids in order, candidate-count status,
warnings, and the excluded illegal combinations — against the
frozen expectation.

The frozen expectation is NOT the source of the implementation:
the implementation follows PROJECT_BOOK §5.5 and the Oracle's
``enumerateHypotheses`` rules, and the live Oracle is compared
field-for-field against the same Python results by the T006
handoff cross-check script (``oracle-crosscheck.py``), so
Python == Oracle == expected is established from two independent
sides. The frozen FS-001..FS-040 set is not modified by this file.

Note on status: the fixture ``expected.status`` is the *analysis*
status (candidates compared by computed results, T007). For the
seven fixtures used here the candidate-count status and the
analysis status coincide — FS-025/026/027 enumerate several
candidates whose results differ, FS-038 enumerates exactly one,
and FS-017/018/019 enumerate none — so the equality asserted
here is exact for these fixtures, not a general identity. See
``hypotheses.py`` module docstring for the general rule.

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_hypotheses*.py" -v
"""

import json
import os
import sys
import unittest

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift.hypotheses import enumerate_hypotheses  # noqa: E402
from frameshift.rates import is_legal_combination  # noqa: E402

FIXTURE_DIR = os.path.join(
    os.path.dirname(__file__), "..", "fixtures"
)

FIXTURE_IDS = ["FS-017", "FS-018", "FS-019", "FS-025", "FS-026", "FS-027", "FS-038"]

FIXTURE_THEMES = {
    "FS-017": "23.976 + DF explicit -> NO_VALID_HYPOTHESIS",
    "FS-018": "24 + DF explicit -> NO_VALID_HYPOTHESIS",
    "FS-019": "25 + DF explicit -> NO_VALID_HYPOTHESIS",
    "FS-025": "source rate UNKNOWN, 1h -> 7 hypotheses, AMBIGUOUS",
    "FS-026": "mode UNKNOWN at 29.97 -> 2 hypotheses, AMBIGUOUS",
    "FS-027": "endpoint UNKNOWN -> 2 hypotheses, AMBIGUOUS",
    "FS-038": "separator/mode hint conflict -> 1 hypothesis + warning",
}


class TestHypothesesFixtures(unittest.TestCase):
    def test_fixture_set_is_complete(self):
        present = sorted(
            fname[:-5]
            for fname in os.listdir(FIXTURE_DIR)
            if fname.startswith("FS-0") and fname.endswith(".json")
        )
        for fixture_id in FIXTURE_IDS:
            self.assertIn(fixture_id, present, fixture_id)

    def test_all_hypothesis_fixtures(self):
        for fixture_id in FIXTURE_IDS:
            with self.subTest(
                fixture=fixture_id, theme=FIXTURE_THEMES[fixture_id]
            ):
                self._check_fixture(fixture_id)

    def _check_fixture(self, fixture_id):
        path = os.path.join(FIXTURE_DIR, fixture_id + ".json")
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        expected = doc["expected"]
        # Recompute with the Python core only — no Oracle, no fixture
        # expectation field is read as an input.
        result = enumerate_hypotheses(doc["declarations"], doc["segments"])
        self.assertEqual(
            result.count,
            expected["hypothesis_count"],
            f"{fixture_id}: Python count {result.count} != frozen "
            f"expected {expected['hypothesis_count']}",
        )
        self.assertEqual(
            list(result.hypothesis_ids),
            expected["hypothesis_ids"],
            f"{fixture_id}: Python ids {list(result.hypothesis_ids)!r} "
            f"!= frozen expected {expected['hypothesis_ids']!r}",
        )
        self.assertEqual(
            result.status,
            expected["status"],
            f"{fixture_id}: Python status {result.status} != frozen "
            f"expected {expected['status']}",
        )
        self.assertEqual(
            list(result.warnings),
            expected["warnings"],
            f"{fixture_id}: Python warnings {list(result.warnings)!r} "
            f"!= frozen expected {expected['warnings']!r}",
        )
        self.assertEqual(
            result.error_code,
            expected["error_code"],
            f"{fixture_id}: Python error_code {result.error_code!r} "
            f"!= frozen expected {expected['error_code']!r}",
        )
        # Every enumerated hypothesis is legal, and every excluded
        # combination is genuinely illegal.
        for hyp in result.hypotheses:
            self.assertTrue(
                is_legal_combination(hyp.rate, hyp.mode), hyp.id
            )
            self.assertTrue(hyp.legality_reason, hyp.id)
        for item in result.excluded_combinations:
            self.assertFalse(
                is_legal_combination(item.rate, item.mode),
                f"{item.rate}|{item.mode}",
            )
            self.assertTrue(item.reason)
        # FS-038: the single NDF candidate is flagged for the ';'
        # labels even though the declaration (not the hint) wins.
        if fixture_id == "FS-038":
            self.assertEqual(result.count, 1)
            self.assertTrue(result.hypotheses[0].separator_mismatch)
        # FS-017/018/019: exactly one excluded combination, the
        # declared illegal pair, with a standard-based reason.
        if fixture_id in ("FS-017", "FS-018", "FS-019"):
            self.assertEqual(len(result.excluded_combinations), 1)
            item = result.excluded_combinations[0]
            self.assertEqual(item.rate, doc["declarations"]["source_rate_hint"])
            self.assertEqual(item.mode, "DF")
            self.assertIn("SMPTE ST 12-1", item.reason)


if __name__ == "__main__":
    unittest.main()
