"""T006 Oracle cross-check: Python hypotheses vs live TS BigInt Oracle.

For each frozen fixture FS-017/018/019/025/026/027/038 this script:

1. builds the frozen T003 Oracle (``npm run build:oracle``, offline
   local tsc — the Oracle itself is NOT modified);
2. runs the Oracle over the whole fixture set
   (``node web/oracle/dist/cli.js --all tests/fixtures``);
3. recomputes the enumeration with the Python core only
   (``frameshift.hypotheses.enumerate_hypotheses`` — the
   declarations and segments are read from the fixture, but the
   enumeration is computed, never copied from the fixture's
   ``expected`` block);
4. asserts, per fixture, Python == Oracle == frozen expected on
   status, hypothesis_count, hypothesis ids (in order), warnings
   and error_code.

Note on status: the Oracle's status is the *analysis* status
(candidates compared by computed results), while Python's
``EnumerationResult.status`` is the candidate-count status. For
these seven fixtures the two coincide — FS-025/026/027 enumerate
several candidates whose results differ, FS-038 enumerates
exactly one, and FS-017/018/019 enumerate none — so the equality
asserted here is exact for these fixtures, not a general identity
(see ``hypotheses.py`` module docstring; the general comparison
belongs to T007).

Exit 0 only when all 7 fixtures pass on all three sides.

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 evidence/handoffs/P017-T006/oracle-crosscheck.py
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src_py"))

from frameshift.hypotheses import enumerate_hypotheses  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
FIXTURE_IDS = ["FS-017", "FS-018", "FS-019", "FS-025", "FS-026", "FS-027", "FS-038"]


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
        [str(x) for x in ("node", cli, "--all", str(ROOT / "tests" / "fixtures"))],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print("oracle-crosscheck: oracle run failed", file=sys.stderr)
        print(proc.stdout, file=sys.stderr)
        print(proc.stderr, file=sys.stderr)
        raise SystemExit(3)
    return json.loads(proc.stdout)["fixtures"]


def _check_fixture(fixture_id: str, oracle: dict) -> bool:
    path = ROOT / "tests" / "fixtures" / f"{fixture_id}.json"
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    expected = doc["expected"]
    oracle_analysis = oracle[fixture_id]
    result = enumerate_hypotheses(doc["declarations"], doc["segments"])
    python = {
        "status": result.status,
        "hypothesis_count": result.count,
        "hypothesis_ids": list(result.hypothesis_ids),
        "warnings": list(result.warnings),
        "error_code": result.error_code,
    }
    oracle_side = {
        "status": oracle_analysis["status"],
        "hypothesis_count": oracle_analysis["hypothesis_count"],
        "hypothesis_ids": [h["id"] for h in oracle_analysis["valid_hypotheses"]],
        "warnings": list(oracle_analysis["warnings"]),
        "error_code": oracle_analysis["error_code"],
    }
    frozen = {
        "status": expected["status"],
        "hypothesis_count": expected["hypothesis_count"],
        "hypothesis_ids": list(expected["hypothesis_ids"]),
        "warnings": list(expected["warnings"]),
        "error_code": expected["error_code"],
    }
    ok = python == oracle_side == frozen
    tag = "PASS" if ok else "FAIL"
    print(
        f"{fixture_id}: {tag} "
        f"status={python['status']} count={python['hypothesis_count']} "
        f"ids={python['hypothesis_ids']} warnings={python['warnings']} "
        f"error={python['error_code']}"
    )
    if not ok:
        print(f"  python: {python}")
        print(f"  oracle: {oracle_side}")
        print(f"  frozen: {frozen}")
    return ok


def main() -> int:
    _build_oracle()
    oracle = _run_oracle_all()
    results = [_check_fixture(fid, oracle) for fid in FIXTURE_IDS]
    passed = sum(results)
    print(
        f"oracle-crosscheck: {passed}/{len(FIXTURE_IDS)} "
        f"hypothesis fixtures pass"
    )
    return 0 if passed == len(FIXTURE_IDS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
