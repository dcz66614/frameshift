"""FrameShift (P017) CLI entry point — T003 harness.

Subcommands implemented by T003 (IMPLEMENTATION_PLAN §9 / T003 card):

  python -m frameshift verify-fixtures --oracle web/oracle
      Build the TypeScript BigInt Oracle, run it (via node) over all 40
      frozen fixtures in tests/fixtures, compare each Oracle analysis
      against the fixture's frozen hand-computed expectation, AND
      independently recompute the same values with the Python core
      (T002 public API, black-box calls only) and compare those too.
      Exit 0 only when all 40 fixtures pass on both sides.

  python -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100
      Run the Oracle over the whole fixture set 100 times and compare the
      SHA-256 of the canonical Oracle output. Exit 0 only when all 100
      hashes are identical.

  python -m frameshift serve --host 127.0.0.1 --port 8765
      T009: loopback-only local API + built static UI. Any
      non-loopback --host (e.g. 0.0.0.0) is refused (exit 2).

Any other subcommand still reports NOT_IMPLEMENTED and exits 2,
as the T001 skeleton did.
"""

import hashlib
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


def _frac_str(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def _build_oracle(oracle_dir: Path) -> None:
    """Compile web/oracle/*.ts to web/oracle/dist/ (offline, local tsc)."""
    web_dir = oracle_dir.parent
    proc = subprocess.run(
        ["npm", "run", "build:oracle"],
        cwd=str(web_dir),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print("frameshift: oracle build failed", file=sys.stderr)
        print(proc.stdout, file=sys.stderr)
        print(proc.stderr, file=sys.stderr)
        raise SystemExit(3)


def _run_oracle_all(oracle_dir: Path, fixture_dir: Path) -> dict:
    cli = oracle_dir / "dist" / "cli.js"
    proc = subprocess.run(
        ["node", str(cli), "--all", str(fixture_dir)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print("frameshift: oracle run failed", file=sys.stderr)
        print(proc.stdout, file=sys.stderr)
        print(proc.stderr, file=sys.stderr)
        raise SystemExit(3)
    return json.loads(proc.stdout)


def _compare_fixture(fixture_id: str, doc: dict, oracle: dict) -> list:
    """Oracle analysis vs the frozen hand-computed expectation. Returns errors."""
    expected = doc["expected"]
    errors = []
    analysis = oracle["fixtures"][fixture_id]
    for field in ("status", "error_code", "hypothesis_count"):
        if analysis.get(field) != expected.get(field):
            errors.append(f"oracle {field}: {analysis.get(field)!r} != expected {expected.get(field)!r}")
    got_ids = [h["id"] for h in analysis.get("valid_hypotheses", [])]
    if got_ids != expected.get("hypothesis_ids"):
        errors.append(f"oracle hypothesis_ids: {got_ids!r} != expected {expected.get('hypothesis_ids')!r}")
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
        errors.append(f"oracle warnings: {analysis.get('warnings')!r} != expected {expected.get('warnings')!r}")
    return errors


def _python_blackbox(fixture_id: str, doc: dict) -> list:
    """Recompute the fixture's numbers with the Python core (black box) and
    compare them with the same frozen expectation. Never reads T002 source;
    only calls its public functions (see rates/timecode signatures)."""
    from frameshift import rates as rates_mod
    from frameshift import timecode as tc

    expected = doc["expected"]
    decl = doc["declarations"]
    target = decl["target_timeline_rate"]
    errors = []
    results = expected.get("results") or {}
    if results:
        for hyp_id, hyp_result in results.items():
            rate, mode, _endpoint = hyp_id.split("|")
            for seg_doc, seg_exp in zip(doc["segments"], hyp_result["segments"]):
                try:
                    in_idx = tc.label_to_picture_frame_index(seg_doc["source_in"], rate, mode)
                    out_idx = tc.label_to_picture_frame_index(seg_doc["source_out"], rate, mode)
                except Exception as exc:  # noqa: BLE001 - report, don't crash
                    errors.append(f"python {hyp_id} {seg_doc['id']}: {type(exc).__name__}: {exc}")
                    continue
                if in_idx != seg_exp["source_in_picture_frame"]:
                    errors.append(
                        f"python {hyp_id} {seg_doc['id']} in: {in_idx} != expected {seg_exp['source_in_picture_frame']}"
                    )
                if out_idx != seg_exp["source_out_picture_frame"]:
                    errors.append(
                        f"python {hyp_id} {seg_doc['id']} out: {out_idx} != expected {seg_exp['source_out_picture_frame']}"
                    )
                frames = seg_exp["picture_frames"]
                if _frac_str(tc.duration_seconds(frames, rate)) != seg_exp["duration_seconds"]:
                    errors.append(f"python {hyp_id} {seg_doc['id']} duration mismatch")
                cum = Fraction(0)
                for s2, s2_exp in zip(doc["segments"], hyp_result["segments"]):
                    cum += tc.target_frame_coordinate(s2_exp["picture_frames"], rate, target)
                    if s2["id"] == seg_doc["id"]:
                        break
                if _frac_str(cum) != seg_exp["cumulative_target_boundary"]:
                    errors.append(
                        f"python {hyp_id} {seg_doc['id']} cumulative: {_frac_str(cum)} "
                        f"!= expected {seg_exp['cumulative_target_boundary']}"
                    )
        # Totals.
        for hyp_id, hyp_result in results.items():
            rate, _mode, _ep = hyp_id.split("|")
            total = hyp_result["total_picture_frames"]
            if _frac_str(tc.duration_seconds(total, rate)) != hyp_result["total_duration_seconds"]:
                errors.append(f"python {hyp_id} total duration mismatch")
            if _frac_str(tc.target_frame_coordinate(total, rate, target)) != hyp_result["final_target_boundary"]:
                errors.append(f"python {hyp_id} final boundary mismatch")
    # Error-code fixtures: the Python core must raise the matching signal.
    code = expected.get("error_code")
    if code == "INVALID_DF_LABEL":
        seg = doc["segments"][0]
        rate = decl["source_rate_hint"]
        try:
            tc.label_to_picture_frame_index(seg["source_in"], rate, "DF")
            errors.append("python: DF-skipped label was NOT rejected")
        except tc.InvalidTimecodeError:
            pass
    elif code == "UNSUPPORTED_59_94_FULL_FRAME_PROFILE":
        seg = doc["segments"][0]
        try:
            tc.label_to_picture_frame_index(seg["source_in"], "60000/1001", "NDF")
            errors.append("python: 59.94 full-frame label was NOT rejected")
        except tc.Unsupported59_94FullFrameProfileError:
            pass
    elif code == "DECLARATION_CONFLICT":
        rate = decl["source_rate_hint"]
        try:
            rates_mod.get_profile_for_mode(rate, "DF")
            errors.append("python: illegal DF combination was NOT rejected")
        except rates_mod.InvalidCombinationError:
            pass
    elif code == "INVALID_INTERVAL":
        rate = decl["source_rate_hint"]
        mode = decl["timecode_mode_hint"]
        seg = doc["segments"][0]
        in_idx = tc.label_to_picture_frame_index(seg["source_in"], rate, mode)
        out_idx = tc.label_to_picture_frame_index(seg["source_out"], rate, mode)
        if not (out_idx <= in_idx):
            errors.append(f"python: interval {in_idx}->{out_idx} is not invalid as expected")
    elif code == "SEGMENT_LIMIT_EXCEEDED":
        if len(doc["segments"]) <= 500:
            errors.append("python: fixture does not actually exceed 500 segments")
    return errors


def _cmd_verify_fixtures(args: list) -> int:
    oracle_dir = Path("web/oracle")
    fixture_dir = Path("tests/fixtures")
    i = 0
    while i < len(args):
        if args[i] == "--oracle" and i + 1 < len(args):
            oracle_dir = Path(args[i + 1])
            i += 2
        elif args[i] == "--fixture-set" and i + 1 < len(args):
            fixture_dir = Path(args[i + 1])
            i += 2
        else:
            print(f"frameshift verify-fixtures: unknown argument {args[i]!r}", file=sys.stderr)
            return 2
    _build_oracle(oracle_dir)
    oracle = _run_oracle_all(oracle_dir, fixture_dir)
    files = sorted(fixture_dir.glob("FS-*.json"))
    passed = 0
    failed = 0
    for path in files:
        fixture_id = path.stem
        doc = json.loads(path.read_text(encoding="utf-8"))
        errors = _compare_fixture(fixture_id, doc, oracle)
        errors += _python_blackbox(fixture_id, doc)
        if errors:
            failed += 1
            print(f"{fixture_id} FAIL")
            for err in errors:
                print(f"  - {err}")
        else:
            passed += 1
            print(f"{fixture_id} PASS (oracle==expected, python==expected)")
    print(f"verify-fixtures: {passed}/{passed + failed} fixtures pass")
    return 0 if failed == 0 and passed == 40 else 1


def _cmd_repeat_hash(args: list) -> int:
    fixture_dir = Path("tests/fixtures")
    runs = 100
    oracle_dir = Path("web/oracle")
    i = 0
    while i < len(args):
        if args[i] == "--fixture-set" and i + 1 < len(args):
            fixture_dir = Path(args[i + 1])
            i += 2
        elif args[i] == "--runs" and i + 1 < len(args):
            runs = int(args[i + 1])
            i += 2
        elif args[i] == "--oracle" and i + 1 < len(args):
            oracle_dir = Path(args[i + 1])
            i += 2
        else:
            print(f"frameshift repeat-hash: unknown argument {args[i]!r}", file=sys.stderr)
            return 2
    _build_oracle(oracle_dir)
    hashes = []
    for _ in range(runs):
        oracle = _run_oracle_all(oracle_dir, fixture_dir)
        canonical = json.dumps(oracle, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        hashes.append(hashlib.sha256(canonical.encode("utf-8")).hexdigest())
    distinct = sorted(set(hashes))
    print(f"repeat-hash: {runs} runs, {len(distinct)} distinct SHA-256")
    print(f"repeat-hash: sha256={distinct[0]}")
    if len(distinct) > 1:
        print(f"repeat-hash: {len(hashes) - hashes.count(distinct[0])} mismatches")
    else:
        print(f"repeat-hash: {runs}/{runs} identical")
    return 0 if len(distinct) == 1 else 1


def _cmd_serve(args: list) -> int:
    """``python -m frameshift serve [--host 127.0.0.1] [--port 8765]``.

    T009: loopback-only local API + static UI. ``--host`` must be
    a loopback address — ``0.0.0.0`` or any non-loopback host is
    refused with exit 2 before any socket is created.
    """
    from frameshift.server import DEFAULT_PORT, run_server, validate_bind_host

    host = "127.0.0.1"
    port = DEFAULT_PORT
    static_dir = None
    i = 0
    while i < len(args):
        if args[i] == "--host" and i + 1 < len(args):
            host = args[i + 1]
            i += 2
        elif args[i] == "--port" and i + 1 < len(args):
            try:
                port = int(args[i + 1])
            except ValueError:
                print(f"frameshift serve: invalid port {args[i + 1]!r}", file=sys.stderr)
                return 2
            i += 2
        elif args[i] == "--static-dir" and i + 1 < len(args):
            static_dir = args[i + 1]
            i += 2
        else:
            print(f"frameshift serve: unknown argument {args[i]!r}", file=sys.stderr)
            return 2
    try:
        validate_bind_host(host)
    except ValueError as exc:
        print(f"frameshift serve: {exc}", file=sys.stderr)
        return 2
    if not 1 <= port <= 65535:
        print(f"frameshift serve: port must be 1..65535, got {port}", file=sys.stderr)
        return 2
    return run_server(host, port, static_dir)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("frameshift: NOT_IMPLEMENTED — skeleton only (T001). "
              "Usage: python -m frameshift verify-fixtures | repeat-hash | serve",
              file=sys.stderr)
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "verify-fixtures":
        return _cmd_verify_fixtures(rest)
    if cmd == "repeat-hash":
        return _cmd_repeat_hash(rest)
    if cmd == "serve":
        return _cmd_serve(rest)
    print(
        f"frameshift: unknown subcommand {cmd!r}. "
        "Usage: python -m frameshift verify-fixtures | repeat-hash | serve",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
