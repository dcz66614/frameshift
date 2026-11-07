#!/usr/bin/env python3
"""T011 independent export recomputation (evidence, not a product test).

For every frozen fixture (FS-001..FS-040) this script — using only the
public frameshift.io / frameshift.analyze surface plus raw ``hashlib``
and ``json`` — checks that every exported field is recomputable:

1. scenario export round trip: export -> re-import -> re-analyse ->
   run_hash identical to analysing the fixture directly;
2. analysis export: the exported JSON parses back to the analysis,
   and its run_hash is rebuilt by hand (hash document assembled here
   with plain json.dumps, SHA-256 with hashlib — compute_run_hash is
   NOT called), and the two agree;
3. Markdown export: every field of the fresh analysis is present in
   the report text — scenario id, status, run_hash,
   USER_VALUE_NOT_MEASURED, every hypothesis id, every segment's exact
   duration / cumulative boundary / picture-frame count, the shortest
   witness fields (when a witness exists), every continuity
   classification — and the "## 最短漂移见证" section is always
   present, even when there is no witness;
4. round-trip verification: verify_round_trip() on the two exported
   texts returns verified=True.

Usage:
    PYTHONPATH=src_py python3 evidence/handoffs/P017-T011/recompute-exports.py
Exit code 0 only when all 40 fixtures pass all four checks.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "src_py"))

from frameshift.analyze import analyze, canonical_input  # noqa: E402
from frameshift.canonical import CANONICAL_VERSION  # noqa: E402
from frameshift.io import (  # noqa: E402
    export_analysis_json,
    export_analysis_markdown,
    export_scenario_json,
    load_analysis,
    load_edit_list,
    verify_round_trip,
)

FIXTURES_DIR = ROOT / "tests" / "fixtures"


def hand_recomputed_hash(scenario_doc, analysis):
    """Rebuild run_hash with raw hashlib + plain json.dumps only."""
    result = {k: v for k, v in analysis.items() if k != "run_hash"}
    document = {
        "algorithm_version": CANONICAL_VERSION,
        "input": canonical_input(scenario_doc),
        "result": result,
    }
    text = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_fixture(path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    analysis = analyze(doc)
    problems = []

    # 1. Scenario round trip.
    scenario_text = export_scenario_json(doc)
    reimported = load_edit_list(scenario_text)
    if analyze(reimported)["run_hash"] != analysis["run_hash"]:
        problems.append("scenario round-trip hash differs")

    # 2. Analysis export + hand recomputation.
    analysis_text = export_analysis_json(doc)
    exported = load_analysis(analysis_text)
    if exported != analysis:
        problems.append("exported analysis JSON != analyze() result")
    if hand_recomputed_hash(doc, exported) != analysis["run_hash"]:
        problems.append("hand-recomputed hash differs")

    # 3. Markdown contains every field of the fresh analysis.
    report = export_analysis_markdown(doc)
    needles = [
        analysis["scenario_id"],
        analysis["status"],
        analysis["run_hash"],
        "USER_VALUE_NOT_MEASURED",
        "## 最短漂移见证",
    ]
    for hyp in analysis["valid_hypotheses"]:
        needles.append(hyp["id"])
    for hyp_result in analysis["results"].values():
        for segment in hyp_result["segments"]:
            needles.append(segment["duration_seconds"])
            needles.append(segment["cumulative_target_boundary"])
            needles.append(str(segment["picture_frames"]))
        needles.append(hyp_result["final_target_boundary"])
        needles.append(hyp_result["total_duration_seconds"])
    witness = analysis["shortest_witness"]
    if witness is not None:
        needles.extend(
            [
                witness["timeline_boundary_a"],
                witness["timeline_boundary_b"],
                witness["delta_target_frames"],
                witness["segment_id"],
            ]
        )
        if witness["first_different_picture_frame"] is not None:
            needles.append(str(witness["first_different_picture_frame"]))
    for finding in analysis["continuity_findings"]:
        needles.append(finding["classification"])
        needles.append(finding["id"])
    for needle in needles:
        if needle and needle not in report:
            problems.append(f"markdown missing field: {needle!r}")

    # 4. Round-trip verification on the exported texts.
    detail = verify_round_trip(scenario_text, analysis_text)
    if not detail["verified"]:
        problems.append(f"verify_round_trip failed: {detail}")

    return problems


def main():
    failures = 0
    for fixture_file in sorted(FIXTURES_DIR.glob("FS-*.json")):
        problems = check_fixture(fixture_file)
        if problems:
            failures += 1
            print(f"{fixture_file.stem} FAIL: {'; '.join(problems)}")
        else:
            print(f"{fixture_file.stem} PASS")
    total = len(list(FIXTURES_DIR.glob("FS-*.json")))
    print(
        f"recompute-exports: {total - failures}/{total} fixtures pass "
        f"(scenario round-trip + hand hash recomputation + markdown fields "
        f"+ verify_round_trip)"
    )
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
