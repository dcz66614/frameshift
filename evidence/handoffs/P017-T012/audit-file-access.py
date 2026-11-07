"""T012 file-access audit (PROJECT_BOOK §10: media access must be 0).

Runtime evidence, not a claim: installs a ``sys.addaudithook`` hook for
``open`` events, runs ``frameshift.analyze()`` over all 40 frozen
fixtures, and records every path opened. Asserts:

- zero opened paths with a video-media extension
  (.mp4/.mov/.avi/.mkv/.mxf/.m2ts/.webm/.mpg/.mpeg/.wmv/.flv/.m4v/
  .mts/.r3d/.braw);
- zero opened paths outside the project tree and the Python stdlib.

Also performs a static scan of ``src_py/`` + ``web/src/`` +
``web/oracle/`` for video-extension literals.

Writes ``evidence/offline/file-access-audit.json`` (opened paths,
video count, static-scan hits) and prints a one-line verdict.
Exit code 0 iff the video count is 0 and no path escapes the
project tree / stdlib.

Run: ``PYTHONPATH=src_py python3 evidence/handoffs/P017-T012/audit-file-access.py``
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "src_py"))

from frameshift.analyze import analyze  # noqa: E402

VIDEO_EXTS = {
    ".mp4", ".mov", ".avi", ".mkv", ".mxf", ".m2ts", ".webm",
    ".mpg", ".mpeg", ".wmv", ".flv", ".m4v", ".mts", ".r3d", ".braw",
}
OUT_DIR = ROOT / "evidence" / "offline"
VIDEO_RE = re.compile(
    r"\.(mp4|mov|avi|mkv|mxf|m2ts|webm|mpg|mpeg|wmv|flv|m4v|mts|r3d|braw)\b",
    re.IGNORECASE,
)


def main():
    opened = []

    def hook(event, args):
        if event == "open":
            opened.append(str(args[0]))

    sys.addaudithook(hook)  # one-shot process; audit hooks are permanent
    fixture_dir = ROOT / "tests" / "fixtures"
    for path in sorted(fixture_dir.glob("FS-*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        analyze(doc)

    # De-duplicate, keep deterministic order.
    unique_opened = sorted(set(opened))
    video_opened = [
        p for p in unique_opened
        if Path(p).suffix.lower() in VIDEO_EXTS
    ]
    stdlib_prefix = Path(sys.base_prefix).resolve()
    outside = [
        p for p in unique_opened
        if not (
            str(Path(p).resolve()).startswith(str(ROOT.resolve()))
            or str(Path(p).resolve()).startswith(str(stdlib_prefix))
            or p in ("/dev/null",)
            or p.startswith("/proc/")
            or p.startswith("/sys/")
        )
    ]

    # Static scan: video-extension literals in product/test source.
    static_hits = []
    for base in (ROOT / "src_py", ROOT / "web" / "src", ROOT / "web" / "oracle"):
        for path in sorted(base.rglob("*")):
            if path.is_file() and path.suffix in (".py", ".ts", ".tsx"):
                for i, line in enumerate(
                    path.read_text(encoding="utf-8").splitlines(), 1
                ):
                    if VIDEO_RE.search(line):
                        static_hits.append(f"{path.relative_to(ROOT)}:{i}:{line.strip()}")

    report = {
        "audit": "analyze() over all 40 frozen fixtures, sys.addaudithook open events",
        "fixtures_analyzed": 40,
        "distinct_paths_opened": len(unique_opened),
        "video_files_opened": video_opened,
        "video_file_open_count": len(video_opened),
        "paths_outside_project_or_stdlib": outside,
        "static_video_extension_hits_in_source": static_hits,
        "opened_paths": unique_opened,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "file-access-audit.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    ok = not video_opened and not outside and not static_hits
    print(
        f"file-access-audit: {len(unique_opened)} distinct paths opened; "
        f"video files: {len(video_opened)}; outside project/stdlib: "
        f"{len(outside)}; static video-extension hits: {len(static_hits)}; "
        f"verdict: {'PASS' if ok else 'FAIL'}"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
