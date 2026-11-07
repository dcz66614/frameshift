"""T007 Oracle cross-check: Python witness vs live TS BigInt Oracle.

For every frozen fixture FS-001..FS-040 this script:

1. builds the frozen T003 Oracle (``npm run build:oracle``, offline
   local tsc — the Oracle itself is NOT modified);
2. runs the Oracle over the whole fixture set
   (``node web/oracle/dist/cli.js --all tests/fixtures``);
3. recomputes the witness analysis with the Python core only
   (``frameshift.witness.analyze_witness`` — the declarations and
   segments are read from the fixture, but the status, results and
   witness are computed, never copied from the fixture's
   ``expected`` block);
4. asserts, per fixture, Python == Oracle == frozen expected on
   status, hypothesis_count, hypothesis ids (in order), error_code,
   warnings, per-hypothesis results, and the shortest witness.

The Oracle's ``valid_hypotheses`` are objects; only their ids are
compared. The Oracle's ``results``/``shortest_witness`` shapes are
identical to the Python ``to_dict()`` shapes, so those compare
directly. Fixtures whose Oracle status is INVALID_INPUT or
BOUNDED_INCOMPLETE have empty results and a null witness on both
sides; the error code is compared too.

Exit 0 only when all 40 fixtures pass on all three sides.

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 evidence/handoffs/P017-T007/oracle-crosscheck.py
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src_py"))

from frameshift.witness import analyze_witness  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
FIXTURE_DIR = ROOT / "tests" / "fixtures"

# Documented S0 error-code mapping (evidence/s0/oracle-report.md §6,
# frozen by T003 and honoured by __main__.py's black-box check):
# the Oracle reports a skipped DF label as INVALID_DF_LABEL, while
# the frozen T002 Python core raises InvalidTimecodeError (code
# INVALID_TIMECODE) for the same condition. The witness propagates
# the frozen T002 code verbatim and must not remap it; only this
# cross-check translates the code for the error_code comparison.
# The mapping applies to the error_code field only, and only in
# this direction (INVALID_DF_LABEL on the Oracle/frozen side).
ERROR_CODE_EQUIVALENTS = {"INVALID_DF_LABEL": {"INVALID_TIMECODE"}}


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
        ["node", str(cli), "--all", str(FIXTURE_DIR)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print("oracle-crosscheck: oracle run failed", file=sys.stderr)
        print(proc.stdout, file=sys.stderr)
        print(proc.stderr, file=sys.stderr)
        raise SystemExit(3)
    return json.loads(proc.stdout)


def _codes_match(python_code, other_code) -> bool:
    """Error-code equality under the S0 mapping (see above)."""
    return python_code == other_code or python_code in (
        ERROR_CODE_EQUIVALENTS.get(other_code) or set()
    )


def main() -> int:
    _build_oracle()
    oracle = _run_oracle_all()["fixtures"]
    fixture_ids = sorted(
        path.name[:-5]
        for path in FIXTURE_DIR.iterdir()
        if path.name.startswith("FS-") and path.name.endswith(".json")
    )
    failures = 0
    for fixture_id in fixture_ids:
        doc = json.loads((FIXTURE_DIR / f"{fixture_id}.json").read_text())
        expected = doc["expected"]
        analysis = analyze_witness(doc["declarations"], doc["segments"])
        oracle_analysis = oracle[fixture_id]
        errors = []
        python = {
            "status": analysis.status,
            "hypothesis_count": analysis.hypothesis_count,
            "hypothesis_ids": list(analysis.valid_hypothesis_ids),
            "error_code": analysis.error_code,
            "warnings": list(analysis.warnings),
            "results": {
                hyp_id: result.to_dict()
                for hyp_id, result in analysis.results.items()
            },
            "shortest_witness": (
                analysis.shortest_witness.to_dict()
                if analysis.shortest_witness is not None
                else None
            ),
        }
        oracle_side = {
            "status": oracle_analysis["status"],
            "hypothesis_count": oracle_analysis["hypothesis_count"],
            "hypothesis_ids": [
                h["id"] for h in oracle_analysis["valid_hypotheses"]
            ],
            "error_code": oracle_analysis["error_code"],
            "warnings": oracle_analysis["warnings"],
            "results": oracle_analysis["results"],
            "shortest_witness": oracle_analysis["shortest_witness"],
        }
        frozen = {
            "status": expected["status"],
            "hypothesis_count": expected["hypothesis_count"],
            "hypothesis_ids": expected["hypothesis_ids"],
            "error_code": expected["error_code"],
            "warnings": expected["warnings"],
            "results": expected["results"],
            "shortest_witness": expected["shortest_witness"],
        }
        for field in frozen:
            if field == "error_code":
                # See ERROR_CODE_EQUIVALENTS above (S0 mapping).
                if not _codes_match(python[field], oracle_side[field]):
                    errors.append(
                        f"python {field}: {python[field]!r} != "
                        f"oracle {oracle_side[field]!r}"
                    )
                if not _codes_match(python[field], frozen[field]):
                    errors.append(
                        f"python {field}: {python[field]!r} != "
                        f"frozen {frozen[field]!r}"
                    )
                continue
            if python[field] != oracle_side[field]:
                errors.append(
                    f"python {field}: {python[field]!r} != "
                    f"oracle {oracle_side[field]!r}"
                )
            if python[field] != frozen[field]:
                errors.append(
                    f"python {field}: {python[field]!r} != "
                    f"frozen {frozen[field]!r}"
                )
        if errors:
            failures += 1
            print(f"{fixture_id}: FAIL")
            for error in errors:
                print(f"  {error}")
        else:
            print(
                f"{fixture_id}: PASS status={python['status']} "
                f"count={python['hypothesis_count']} "
                f"witness={json.dumps(python['shortest_witness'])}"
            )
    total = len(fixture_ids)
    print(f"oracle-crosscheck: {total - failures}/{total} witness fixtures pass")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
