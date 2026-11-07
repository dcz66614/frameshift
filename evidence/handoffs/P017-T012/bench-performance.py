"""T012 performance benchmark (PROJECT_BOOK §10.1 targets, not results).

Measures, with ``time.perf_counter`` only (no network, no wall-clock
truth in any output):

- A: all 40 frozen fixtures, one ``analyze()`` each — per-fixture
  timings, P50 / P95 / max (target: 40-fixture P95 <= 250 ms).
- B: a 500-segment, fully-UNKNOWN document (14 hypotheses, the
  §3.3 upper bound) — 21 timed ``analyze()`` runs, P50 / P95 / max
  (target: 500-segment P95 <= 2 s).

Writes:
- ``evidence/performance/performance.csv`` (one row per timed run)
- ``evidence/performance/performance.md`` (summary + targets)

Run: ``PYTHONPATH=src_py python3 evidence/handoffs/P017-T012/bench-performance.py``
Exit code 0 iff both P95 targets are met; the CSV/MD are written
either way so a miss is recorded, not hidden.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "src_py"))

from frameshift.analyze import analyze  # noqa: E402

FIXTURES_DIR = ROOT / "tests" / "fixtures"
OUT_DIR = ROOT / "evidence" / "performance"


def percentile(values, pct):
    ordered = sorted(values)
    if not ordered:
        return float("nan")
    rank = (pct / 100) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return ordered[low] * (1 - frac) + ordered[high] * frac


def timed(fn):
    start = time.perf_counter()
    result = fn()
    return result, (time.perf_counter() - start) * 1000.0


def main():
    rows = []  # (case, run, ms, detail)

    # Case A: 40 fixtures, one analyze() each.
    fixture_ms = []
    for path in sorted(FIXTURES_DIR.glob("FS-*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        _, ms = timed(lambda d=doc: analyze(d))
        fixture_ms.append(ms)
        rows.append(("fixtures_40", path.stem, ms, "analyze() once"))
    a_p50 = percentile(fixture_ms, 50)
    a_p95 = percentile(fixture_ms, 95)
    a_max = max(fixture_ms)

    # Case B: 500 segments x 14 hypotheses (fully UNKNOWN), 21 runs.
    segments = [
        {"id": f"C{i + 1:03d}", "source_in": "00:00:00:00",
         "source_out": "00:00:01:00"}
        for i in range(500)
    ]
    stress = {
        "schema": "frameshift.edit-list/v1",
        "id": "PERF-500x14",
        "source_kind": "AI_GENERATED",
        "declarations": {
            "source_rate_hint": "UNKNOWN",
            "timecode_mode_hint": "UNKNOWN",
            "interval_convention_hint": "UNKNOWN",
            "target_timeline_rate": "24000/1001",
        },
        "segments": segments,
        "continuity_assertions": [],
    }
    # Warm-up (not timed) so the first-run import/JIT noise is excluded.
    warm = analyze(stress)
    assert warm["status"] == "AMBIGUOUS" and warm["hypothesis_count"] == 14
    stress_ms = []
    for run in range(1, 22):
        _, ms = timed(lambda: analyze(stress))
        stress_ms.append(ms)
        rows.append(("stress_500seg_14hyp", f"run{run:02d}", ms,
                     "analyze() 500 segments, 14 hypotheses"))
    b_p50 = percentile(stress_ms, 50)
    b_p95 = percentile(stress_ms, 95)
    b_max = max(stress_ms)
    b_mean = statistics.fmean(stress_ms)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT_DIR / "performance.csv", "w", encoding="utf-8") as fh:
        fh.write("case,run,ms,detail\n")
        for case, run, ms, detail in rows:
            fh.write(f"{case},{run},{ms:.3f},{detail}\n")

    a_ok = a_p95 <= 250.0
    b_ok = b_p95 <= 2000.0
    summary = (
        "# P017-T012 performance evidence\n\n"
        "Targets are PROJECT_BOOK §10.1 (goals, not pre-claimed results):\n"
        "40 fixtures P95 <= 250 ms; 500-segment upper-bound P95 <= 2 s.\n"
        "Measured with `time.perf_counter()` around `frameshift.analyze()`\n"
        "in-process (this VM, CPython, no network, no model calls).\n\n"
        "## A — 40 frozen fixtures, one analyze() each\n\n"
        f"- runs: {len(fixture_ms)}\n"
        f"- P50: {a_p50:.3f} ms\n"
        f"- P95: {a_p95:.3f} ms (target <= 250 ms: {'PASS' if a_ok else 'FAIL'})\n"
        f"- max: {a_max:.3f} ms\n\n"
        "## B — 500 segments x 14 hypotheses (fully UNKNOWN), 21 runs\n\n"
        "- warm-up run excluded from timings\n"
        f"- runs: {len(stress_ms)}\n"
        f"- mean: {b_mean:.3f} ms\n"
        f"- P50: {b_p50:.3f} ms\n"
        f"- P95: {b_p95:.3f} ms (target <= 2000 ms: {'PASS' if b_ok else 'FAIL'})\n"
        f"- max: {b_max:.3f} ms\n\n"
        "## Verdict\n\n"
        f"- fixtures P95: {'PASS' if a_ok else 'FAIL'}\n"
        f"- stress P95: {'PASS' if b_ok else 'FAIL'}\n"
    )
    (OUT_DIR / "performance.md").write_text(summary, encoding="utf-8")
    print(summary)
    return 0 if (a_ok and b_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
