"""T005 Oracle cross-check: Python continuity vs live TS BigInt Oracle.

For each frozen fixture FS-030..FS-036 this script:

1. builds the frozen T003 Oracle (``npm run build:oracle``, offline
   local tsc — the Oracle itself is NOT modified);
2. runs the Oracle over the whole fixture set
   (``node web/oracle/dist/cli.js --all tests/fixtures``);
3. recomputes the continuity finding with the Python core only
   (``frameshift.continuity.classify_assertions`` — the assertion
   fields are read from the fixture, but the *classification* is
   computed, never copied from the fixture's ``expected`` block);
4. asserts, per fixture, Python == Oracle == frozen expected
   (all three sides, field for field).

Exit 0 only when all 7 fixtures pass on all three sides.

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 evidence/handoffs/P017-T005/oracle-crosscheck.py
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src_py"))

from frameshift.continuity import classify_assertions  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
FIXTURE_IDS = [f"FS-{n:03d}" for n in range(30, 37)]


def _build_oracle() -> None:
    proc = subprocess.run(
        ["npm", "run", "build:oracle"],
        cwd=str(ROOT / "web"),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print("oracle-crosscheck: oracle build failed", file=sys.stderr)
        print(proc.stdout, file=sys.stderr)
        print(proc.stderr, file=sys.stderr)
        raise SystemExit(3)


def _run_oracle_all() -> dict:
    cli = ROOT / "web" / "oracle" / "dist" / "cli.js"
    proc = subprocess.run(
        ["node", str(cli), "--all", str(ROOT / "tests" / "fixtures")],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print("oracle-crosscheck: oracle run failed", file=sys.stderr)
        print(proc.stdout, file=sys.stderr)
        print(proc.stderr, file=sys.stderr)
        raise SystemExit(3)
    return json.loads(proc.stdout)


def main() -> int:
    _build_oracle()
    oracle = _run_oracle_all()
    passed = 0
    failed = 0
    for fixture_id in FIXTURE_IDS:
        doc = json.loads((ROOT / "tests" / "fixtures" / f"{fixture_id}.json").read_text(encoding="utf-8"))
        decl = doc["declarations"]
        rate = decl["source_rate_hint"]
        mode = decl["timecode_mode_hint"]
        endpoint = decl["interval_convention_hint"]
        hypothesis_id = f"{rate}|{mode}|{endpoint}"
        expected = doc["expected"]["continuity_findings"]
        oracle_findings = oracle["fixtures"][fixture_id]["continuity_findings"]
        python_findings = [
            f.to_dict()
            for f in classify_assertions(
                doc["continuity_assertions"], hypothesis_id, rate, mode
            )
        ]
        assertion = doc["continuity_assertions"][0]
        label = (
            f"{fixture_id}: {assertion['from_timecode']} -> "
            f"{assertion['to_timecode']} expected "
            f"{assertion['expected_picture_frame_step']}"
        )
        errors = []
        if python_findings != oracle_findings:
            errors.append(
                f"python != oracle: {python_findings!r} vs {oracle_findings!r}"
            )
        if python_findings != expected:
            errors.append(
                f"python != frozen expected: {python_findings!r} vs {expected!r}"
            )
        if oracle_findings != expected:
            errors.append(
                f"oracle != frozen expected: {oracle_findings!r} vs {expected!r}"
            )
        if errors:
            failed += 1
            print(f"{label} FAIL")
            for err in errors:
                print(f"  - {err}")
        else:
            passed += 1
            finding = python_findings[0]
            print(
                f"{label} PASS "
                f"[{finding['classification']}, actual "
                f"{finding['actual_picture_frame_step']}, missing "
                f"{finding['missing_picture_frames']}, label_skip "
                f"{finding['label_skip_labels']}] "
                f"(python==oracle==expected)"
            )
    print(f"oracle-crosscheck: {passed}/{passed + failed} continuity fixtures pass")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
