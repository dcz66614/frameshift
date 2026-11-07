#!/usr/bin/env python3
"""T004 Oracle cross-check: independent TS BigInt Oracle vs IV fixtures.

Runs the frozen T003 Oracle CLI (``node web/oracle/dist/cli.js
--fixture``) over every ``tests/fixtures/intervals/IV-*.json`` file
and compares the Oracle's own analysis against the fixture's
hand-computed ``expected`` block — the same field-by-field
comparison the S0 ``verify-fixtures`` harness applies to FS-001..40
(status, error_code, hypothesis_count, hypothesis_ids, results,
shortest_witness, continuity_findings, warnings).

The Python unit tests (``tests/python/test_intervals_fixtures.py``)
assert the same ``expected`` blocks against the Python core, so
Oracle==expected and Python==expected together establish
Python==Oracle without the Oracle ever importing Python code.

Run from the project root (Oracle must be built first:
``cd web && npm run build:oracle``):

    PYTHONPATH=src_py python3 evidence/handoffs/P017-T004/oracle-crosscheck.py

Exit 0 only when every IV fixture matches on the Oracle side.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FIXTURE_DIR = ROOT / "tests" / "fixtures" / "intervals"
CLI = ROOT / "web" / "oracle" / "dist" / "cli.js"


def compare(fixture_id, doc, analysis):
    expected = doc["expected"]
    errors = []
    for field in ("status", "error_code", "hypothesis_count"):
        if analysis.get(field) != expected.get(field):
            errors.append(
                f"oracle {field}: {analysis.get(field)!r} "
                f"!= expected {expected.get(field)!r}"
            )
    got_ids = [h["id"] for h in analysis.get("valid_hypotheses", [])]
    if got_ids != expected.get("hypothesis_ids"):
        errors.append(
            f"oracle hypothesis_ids: {got_ids!r} "
            f"!= expected {expected.get('hypothesis_ids')!r}"
        )
    if analysis.get("results") != expected.get("results"):
        errors.append("oracle results != expected results")
    if analysis.get("shortest_witness") != expected.get("shortest_witness"):
        errors.append(
            f"oracle shortest_witness: {analysis.get('shortest_witness')!r} "
            f"!= expected {expected.get('shortest_witness')!r}"
        )
    if analysis.get("continuity_findings") != expected.get("continuity_findings"):
        errors.append("oracle continuity_findings != expected continuity_findings")
    if analysis.get("warnings") != expected.get("warnings"):
        errors.append(
            f"oracle warnings: {analysis.get('warnings')!r} "
            f"!= expected {expected.get('warnings')!r}"
        )
    return errors


def main():
    files = sorted(FIXTURE_DIR.glob("IV-*.json"))
    passed = failed = 0
    for path in files:
        fixture_id = path.stem
        doc = json.loads(path.read_text(encoding="utf-8"))
        proc = subprocess.run(
            ["node", str(CLI), "--fixture", str(path)],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            print(f"{fixture_id} FAIL (oracle CLI exit {proc.returncode})")
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
            failed += 1
            continue
        analysis = json.loads(proc.stdout)
        errors = compare(fixture_id, doc, analysis)
        if errors:
            failed += 1
            print(f"{fixture_id} FAIL")
            for err in errors:
                print(f"  - {err}")
        else:
            passed += 1
            print(f"{fixture_id} PASS (oracle==expected)")
    print(f"oracle-crosscheck: {passed}/{passed + failed} IV fixtures pass")
    return 0 if failed == 0 and passed == len(files) else 1


if __name__ == "__main__":
    raise SystemExit(main())
