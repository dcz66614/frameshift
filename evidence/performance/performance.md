# P017-T012 performance evidence

Targets are PROJECT_BOOK §10.1 (goals, not pre-claimed results):
40 fixtures P95 <= 250 ms; 500-segment upper-bound P95 <= 2 s.
Measured with `time.perf_counter()` around `frameshift.analyze()`
in-process (this VM, CPython, no network, no model calls).

## A — 40 frozen fixtures, one analyze() each

- runs: 40
- P50: 0.158 ms
- P95: 0.474 ms (target <= 250 ms: PASS)
- max: 1.702 ms

## B — 500 segments x 14 hypotheses (fully UNKNOWN), 21 runs

- warm-up run excluded from timings
- runs: 21
- mean: 231.538 ms
- P50: 225.951 ms
- P95: 261.704 ms (target <= 2000 ms: PASS)
- max: 297.476 ms

## Verdict

- fixtures P95: PASS
- stress P95: PASS
