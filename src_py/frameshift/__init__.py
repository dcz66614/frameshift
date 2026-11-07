"""FrameShift (P017) — frame-level time semantics and drift forensics lab.

The package implements the full S0 + S1 pipeline (PROJECT_BOOK §9.3):
exact timecode / rate core (T002), interval endpoints (T004),
continuity classification (T005), hypothesis enumeration (T006),
shortest-witness search (T007), canonicalisation + analysis (T008),
HTTP API + server (T009) and Markdown/JSON export (T011).
"""

__version__ = "0.1.0-t001"
SPEC_VERSION = "1.0.0"
PROJECT_ID = "P017"

# Frozen by the spec (PROJECT_BOOK §0.1 / IMPLEMENTATION_PLAN §0.2):
# user value has NOT been measured; keep this value in every output.
USER_VALUE_STATUS = "USER_VALUE_NOT_MEASURED"
