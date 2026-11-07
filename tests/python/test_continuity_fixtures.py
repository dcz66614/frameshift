"""T005 continuity fixture tests (PROJECT_BOOK §5.7 / §6).

Each frozen fixture FS-030..FS-036 carries one explicit
``continuity_assertion`` and one frozen ``expected``
``continuity_findings`` entry. These tests recompute the finding
with the Python core only (T002 parser + T005 continuity) and
compare the full finding dict — classification, actual step,
expected step, missing frames, and skipped labels — against the
frozen expectation.

The frozen expectation is NOT the source of the implementation:
the implementation follows PROJECT_BOOK §5.7 and the Oracle's
``classifyContinuity`` decision order, and the live Oracle is
compared field-for-field against the same Python results by the
T005 handoff cross-check script (``oracle-crosscheck.py``), so
Python == Oracle == expected is established from two independent
sides. The frozen FS-001..FS-040 set is not modified by this file.

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_continuity*.py" -v
"""

import json
import os
import sys
import unittest

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift.continuity import classify_assertions  # noqa: E402

FIXTURE_DIR = os.path.join(
    os.path.dirname(__file__), "..", "fixtures"
)

FIXTURE_IDS = [f"FS-{n:03d}" for n in range(30, 37)]

# What each fixture is, in one line, for the failure message only.
FIXTURE_THEMES = {
    "FS-030": "59.94 pair odd step -> RESOLUTION_INSUFFICIENT",
    "FS-031": "29.97 DF label skip only",
    "FS-032": "29.97 DF actual gap",
    "FS-033": "59.94 pair DF label skip only",
    "FS-034": "59.94 pair DF actual gap",
    "FS-035": "NDF contiguous",
    "FS-036": "duplicate / reversed",
}


class TestContinuityFixtures(unittest.TestCase):
    def test_fixture_set_is_complete(self):
        present = sorted(
            fname[:-5]
            for fname in os.listdir(FIXTURE_DIR)
            if fname.startswith("FS-0") and fname.endswith(".json")
        )
        for fixture_id in FIXTURE_IDS:
            self.assertIn(fixture_id, present, fixture_id)

    def test_all_continuity_fixtures(self):
        for fixture_id in FIXTURE_IDS:
            with self.subTest(
                fixture=fixture_id, theme=FIXTURE_THEMES[fixture_id]
            ):
                self._check_fixture(fixture_id)

    def _check_fixture(self, fixture_id):
        path = os.path.join(FIXTURE_DIR, fixture_id + ".json")
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        decl = doc["declarations"]
        expected = doc["expected"]
        rate = decl["source_rate_hint"]
        mode = decl["timecode_mode_hint"]
        endpoint = decl["interval_convention_hint"]
        hypothesis_id = f"{rate}|{mode}|{endpoint}"
        self.assertEqual(expected["hypothesis_ids"], [hypothesis_id], fixture_id)
        self.assertEqual(len(doc["continuity_assertions"]), 1, fixture_id)
        self.assertEqual(len(expected["continuity_findings"]), 1, fixture_id)
        # Recompute with the Python core only — no Oracle, no fixture
        # classification field is read as an input.
        findings = classify_assertions(
            doc["continuity_assertions"], hypothesis_id, rate, mode
        )
        self.assertEqual(len(findings), 1, fixture_id)
        self.assertEqual(
            findings[0].to_dict(),
            expected["continuity_findings"][0],
            f"{fixture_id} ({FIXTURE_THEMES[fixture_id]}): "
            f"Python {findings[0].to_dict()!r} != frozen expected "
            f"{expected['continuity_findings'][0]!r}",
        )


if __name__ == "__main__":
    unittest.main()
