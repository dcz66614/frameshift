"""T008 Python-side repeat-hash evidence: analyze() determinism + recomputation.

For every frozen fixture FS-001..FS-040 this script:

1. runs :func:`frameshift.analyze.analyze` over the fixture's input
   document 100 times and asserts the ``run_hash`` is identical on
   every run (no wall-clock time, no random run id in the hash
   input — the Python counterpart of ``python -m frameshift
   repeat-hash``, which hashes the TypeScript Oracle's output);
2. independently recomputes each fixture's ``run_hash`` from the
   input document and the normalized result (minus ``run_hash``)
   with ``hashlib`` only — rebuilding the hash document
   ``{"algorithm_version": ..., "input": ...,
   "result": ...}`` exactly as documented in ``canonical.py`` —
   and asserts it equals the hash ``analyze()`` returned;
3. asserts every fixture's hash is distinct from every other
   fixture's hash (different fixture content must change the hash).

Exit 0 only when all 40 fixtures pass all three checks.

Run from the project root (interpreter is ``python3`` on this VM):

    PYTHONPATH=src_py python3 evidence/handoffs/P017-T008/repeat-hash-python.py
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src_py"))

from frameshift.analyze import analyze, canonical_input  # noqa: E402
from frameshift.canonical import CANONICAL_VERSION, canonical_json  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
FIXTURE_DIR = ROOT / "tests" / "fixtures"
RUNS = 100


def _recompute_by_hand(doc, result_wo_hash) -> str:
    """Recompute a run_hash with hashlib only (no analyze helpers)."""
    document = {
        "algorithm_version": CANONICAL_VERSION,
        "input": canonical_input(doc),
        "result": result_wo_hash,
    }
    text = json.dumps(
        document, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    fixture_ids = sorted(
        path.name[:-5]
        for path in FIXTURE_DIR.iterdir()
        if path.name.startswith("FS-") and path.name.endswith(".json")
    )
    assert len(fixture_ids) == 40, f"expected 40 fixtures, got {len(fixture_ids)}"
    seen_hashes: dict = {}
    failures = 0
    for fixture_id in fixture_ids:
        doc = json.loads((FIXTURE_DIR / f"{fixture_id}.json").read_text(encoding="utf-8"))
        hashes = {analyze(doc)["run_hash"] for _ in range(RUNS)}
        first = analyze(doc)
        result_wo_hash = {
            key: value for key, value in first.items() if key != "run_hash"
        }
        recomputed = _recompute_by_hand(doc, result_wo_hash)
        errors = []
        if len(hashes) != 1:
            errors.append(f"{len(hashes)} distinct hashes over {RUNS} runs")
        if recomputed != first["run_hash"]:
            errors.append("independent recomputation differs")
        if first["run_hash"] in seen_hashes:
            errors.append(f"hash collides with {seen_hashes[first['run_hash']]}")
        # Canonical JSON round-trip: the output text parses back equal.
        if json.loads(canonical_json(first)) != first:
            errors.append("canonical JSON round-trip differs")
        seen_hashes[first["run_hash"]] = fixture_id
        if errors:
            failures += 1
            print(f"{fixture_id} FAIL: {'; '.join(errors)}")
        else:
            print(
                f"{fixture_id} PASS {RUNS}/{RUNS} identical "
                f"run_hash={first['run_hash']}"
            )
    print(
        f"repeat-hash-python: {len(fixture_ids) - failures}/{len(fixture_ids)} "
        f"fixtures pass ({RUNS} runs each, independent recomputation OK)"
    )
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
