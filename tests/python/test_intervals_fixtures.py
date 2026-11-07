"""T004 endpoint fixture tests (PROJECT_BOOK §4.5 / §7.4).

Each file in ``tests/fixtures/intervals/IV-*.json`` is an edit-list
in the same schema as the frozen FS-001..FS-040 fixtures, with a
hand-computed ``expected`` block. These tests recompute every
expected number with the Python core only (T002 parser +
T004 intervals) and compare: source in/out picture-frame indices,
picture frames, exact duration, and the cumulative target-timeline
boundary. Error fixtures must raise ``InvalidIntervalError`` with
code ``INVALID_INTERVAL``.

The same fixture files are also run through the independent
TypeScript BigInt Oracle (``node web/oracle/dist/cli.js --fixture``)
in the T004 handoff cross-check; Oracle==expected and
Python==expected together establish Python==Oracle. The frozen
FS-001..FS-040 set is not touched by this file.

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_intervals*.py" -v
"""

import json
import os
import sys
import unittest
from fractions import Fraction

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

from frameshift.intervals import (  # noqa: E402
    InvalidIntervalError,
    interval_from_labels,
)
from frameshift.timecode import (  # noqa: E402
    label_to_picture_frame_index,
    target_frame_coordinate,
)

FIXTURE_DIR = os.path.join(
    os.path.dirname(__file__), "..", "fixtures", "intervals"
)


def _frac_str(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def _load_fixture_ids():
    return sorted(
        fname[:-5]
        for fname in os.listdir(FIXTURE_DIR)
        if fname.startswith("IV-") and fname.endswith(".json")
    )


class TestIntervalFixtures(unittest.TestCase):
    def test_fixture_set_is_complete(self):
        ids = _load_fixture_ids()
        self.assertEqual(
            ids,
            [f"IV-{n:03d}" for n in range(1, 11)],
            "expected IV-001..IV-010",
        )

    def test_all_interval_fixtures(self):
        for fixture_id in _load_fixture_ids():
            with self.subTest(fixture=fixture_id):
                path = os.path.join(FIXTURE_DIR, fixture_id + ".json")
                with open(path, encoding="utf-8") as fh:
                    doc = json.load(fh)
                self._check_fixture(fixture_id, doc)

    def _check_fixture(self, fixture_id, doc):
        decl = doc["declarations"]
        expected = doc["expected"]
        rate = decl["source_rate_hint"]
        mode = decl["timecode_mode_hint"]
        endpoint = decl["interval_convention_hint"]
        target = decl["target_timeline_rate"]
        seg = doc["segments"][0]
        hyp_id = f"{rate}|{mode}|{endpoint}"
        if expected["error_code"] == "INVALID_INTERVAL":
            self.assertEqual(expected["status"], "INVALID_INPUT", fixture_id)
            with self.assertRaises(InvalidIntervalError) as ctx:
                interval_from_labels(
                    seg["source_in"], seg["source_out"], rate, mode, endpoint
                )
            self.assertEqual(ctx.exception.code, "INVALID_INTERVAL")
            return
        self.assertEqual(expected["status"], "UNAMBIGUOUS_WITHIN_MODEL", fixture_id)
        self.assertEqual(expected["hypothesis_ids"], [hyp_id], fixture_id)
        hyp_result = expected["results"][hyp_id]
        seg_exp = hyp_result["segments"][0]
        # Independent recomputation with the Python core.
        in_idx = label_to_picture_frame_index(seg["source_in"], rate, mode)
        out_idx = label_to_picture_frame_index(seg["source_out"], rate, mode)
        result = interval_from_labels(
            seg["source_in"], seg["source_out"], rate, mode, endpoint
        )
        self.assertEqual(in_idx, seg_exp["source_in_picture_frame"], fixture_id)
        self.assertEqual(out_idx, seg_exp["source_out_picture_frame"], fixture_id)
        self.assertEqual(result.picture_frames, seg_exp["picture_frames"], fixture_id)
        self.assertEqual(
            _frac_str(result.duration_seconds),
            seg_exp["duration_seconds"],
            fixture_id,
        )
        cumulative = target_frame_coordinate(
            result.picture_frames, rate, target
        )
        self.assertEqual(
            _frac_str(cumulative),
            seg_exp["cumulative_target_boundary"],
            fixture_id,
        )
        self.assertEqual(
            hyp_result["total_picture_frames"], result.picture_frames, fixture_id
        )
        self.assertEqual(
            hyp_result["total_duration_seconds"],
            seg_exp["duration_seconds"],
            fixture_id,
        )
        self.assertEqual(
            hyp_result["final_target_boundary"],
            seg_exp["cumulative_target_boundary"],
            fixture_id,
        )
        self.assertEqual(
            seg_exp["off_grid"], cumulative.denominator != 1, fixture_id
        )


if __name__ == "__main__":
    unittest.main()
