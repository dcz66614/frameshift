"""Local loopback HTTP API (PROJECT_BOOK §6.4 / §8 / §11).

Owner: T009 (requires S0 PASS + T008 frozen analysis interface).

Endpoints (all same-origin, loopback only — the socket binding is
enforced in :mod:`frameshift.server`, the Host/Origin check here is
a second layer):

- ``GET  /api/health``   — run status and versions (no input).
- ``GET  /api/rates``    — the five exact frame-rate profiles and
  the seven legal (rate, mode) combinations.
- ``POST /api/validate`` — schema / constraint check of one parsed
  ``frameshift.edit-list/v1`` document. Returns ``valid`` plus
  the analysis ``status`` / ``error_code`` it would produce.
- ``POST /api/analyze``  — hypothesis enumeration, frame mapping
  and shortest drift witness for one edit list.
- ``POST /api/export``   — JSON or Markdown report for one edit
  list (``{"document": <edit-list>, "format": "json"|"markdown"|"scenario"}``;
  a bare edit-list document is also accepted and defaults to JSON).
  ``"json"`` is the canonical analysis result, ``"markdown"`` is
  the deterministic witness report, ``"scenario"`` is the original
  scenario document as deterministic JSON (see
  :mod:`frameshift.io`).

Design rules (frozen by the spec):

- This module does no I/O, no sockets and no model calls. It is
  pure request handling over bytes, so it is unit-testable without
  starting a server; :mod:`frameshift.server` only owns the
  socket, the loopback bind and static files.
- Analysis is delegated wholesale to
  :func:`frameshift.analyze.analyze` — never re-implemented,
  never re-sorted, never rounded. The ``run_hash`` returned by
  ``/api/analyze`` is exactly the hash ``analyze()`` computed;
  no request time, client information or HTTP state is mixed
  into the analysed document, so the same input hashes the same
  on every request.
- No ``float`` carries a truth value anywhere: exact times are
  already normalized ``"numerator/denominator"`` strings in the
  analysis result, and this module never calls ``float`` /
  ``round`` on a time value. A JSON body that contains a float
  is parsed by the stdlib parser and handed to ``analyze()``,
  which maps it to ``INVALID_INPUT`` — it is never silently
  converted to an integer or a fraction.
- The request body is never written to a log. Only the method,
  path, status code and response size are logged (by the server
  layer); the input document itself stays in memory for the
  duration of one request.
- Body size is bounded (``MAX_BODY_BYTES``); anything larger is
  rejected with 413 before parsing, so a huge upload cannot
  exhaust memory. The analysis itself still enforces its own
  500-segment bound (``BOUNDED_INCOMPLETE``).
"""

from __future__ import annotations

import json

from .analyze import analyze, canonical_input
from .canonical import (
    ANALYSIS_SCHEMA,
    CANONICAL_VERSION,
    EDIT_LIST_SCHEMA,
    USER_VALUE_STATUS,
    canonical_json,
    compute_run_hash,
)
from .io import export_scenario_json, render_markdown_report
from .rates import all_profiles, legal_combinations

__all__ = [
    "API_VERSION",
    "MAX_BODY_BYTES",
    "ApiError",
    "health",
    "rates",
    "validate",
    "analyze_edit_list",
    "export_report",
    "handle_request",
    "is_loopback_host",
]

# Version of this API contract. Bump only if an endpoint's shape
# changes; it is reported by /api/health, never hashed.
API_VERSION = "frameshift.api/v1"

# Largest accepted request body (1 MiB). A 500-segment edit list
# is orders of magnitude smaller; anything larger is a client
# error, not an analysis input.
MAX_BODY_BYTES = 1_000_000

# Statuses for which /api/validate reports the document valid:
# the analysis ran to completion inside the model. Every other
# status (INVALID_INPUT, NO_VALID_HYPOTHESIS, BOUNDED_INCOMPLETE)
# is a document the analysis could not complete.
_VALID_STATUSES = frozenset({"AMBIGUOUS", "UNAMBIGUOUS_WITHIN_MODEL"})


class ApiError(Exception):
    """A transport-level API failure (HTTP status + error code).

    This is *not* an analysis failure: a document that analyses
    to ``INVALID_INPUT`` still gets HTTP 200 with the analysis
    dict as its body. ``ApiError`` is only for requests that
    cannot be routed or parsed at all (bad JSON, wrong method,
    unknown path, oversized body, non-loopback Host/Origin).
    """

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message

    def to_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message}}


def is_loopback_host(host: str) -> bool:
    """True iff ``host`` is a loopback address (no port attached).

    Accepts ``127.0.0.1`` and the whole ``127/8`` loopback range,
    ``::1``, and the name ``localhost`` (case-insensitive, with an
    optional trailing dot). Anything else — ``0.0.0.0``, a LAN
    address, a public address, a DNS name — is not loopback.
    """
    if not isinstance(host, str):
        return False
    cleaned = host.strip().lower()
    if cleaned in ("localhost", "localhost."):
        return True
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    # IPv6 loopback.
    if cleaned == "::1":
        return True
    parts = cleaned.split(".")
    if len(parts) == 4 and parts[0] == "127":
        try:
            octets = [int(part) for part in parts]
        except ValueError:
            return False
        return all(0 <= octet <= 255 for octet in octets)
    return False


def _host_from_header(value: str | None) -> str | None:
    """Strip an optional ``:port`` from a Host header value."""
    if value is None:
        return None
    host = value.strip()
    if host.startswith("["):
        # "[::1]:8765" or "[::1]".
        end = host.find("]")
        if end == -1:
            return host
        return host[: end + 1]
    if ":" in host:
        host = host.rsplit(":", 1)[0]
    return host


def _check_loopback_headers(headers: dict | None) -> None:
    """Reject a non-loopback Host / Origin (PROJECT_BOOK §11).

    ``headers`` keys are matched case-insensitively. A missing
    Host (HTTP/1.0 without one) or a missing Origin is allowed —
    the socket is already loopback-only, so this is a second
    layer, not the only one. A present but non-loopback value is
    rejected with 403.
    """
    if not headers:
        return
    lowered = {str(key).lower(): value for key, value in headers.items()}
    host = _host_from_header(lowered.get("host"))
    if host is not None and not is_loopback_host(host):
        raise ApiError(403, "FORBIDDEN_HOST", f"non-loopback Host rejected: {host!r}")
    origin = lowered.get("origin")
    if origin:
        # Origin is "<scheme>://<host>[:port][/...]".
        rest = origin.split("://", 1)[-1].split("/", 1)[0]
        if rest and not is_loopback_host(_host_from_header(rest)):
            raise ApiError(
                403, "FORBIDDEN_ORIGIN", f"non-loopback Origin rejected: {origin!r}"
            )


def health() -> dict:
    """``GET /api/health`` payload: status and frozen versions."""
    return {
        "status": "ok",
        "project_id": "P017",
        "spec_version": "1.0.0",
        "api_version": API_VERSION,
        "canonical_version": CANONICAL_VERSION,
        "analysis_schema": ANALYSIS_SCHEMA,
        "edit_list_schema": EDIT_LIST_SCHEMA,
        "user_value_status": USER_VALUE_STATUS,
        "offline": True,
        "model_calls": 0,
    }


def rates() -> dict:
    """``GET /api/rates`` payload: the five exact profiles.

    Every rate is reported with its exact ``"num/den"`` picture
    rate string — never a decimal — plus the nominal label rate,
    pictures per label, drop count and legal modes, in
    PROJECT_BOOK §4.1 order. The seven legal (rate, mode) pairs
    are listed separately, sorted by rate id then mode.
    """
    profiles = []
    for profile in all_profiles():
        profiles.append(
            {
                "rate_id": profile.rate_id,
                "display_name": profile.display_name,
                "picture_rate": (
                    f"{profile.picture_rate_num}/{profile.picture_rate_den}"
                ),
                "nominal_label_rate": profile.nominal_label_rate,
                "pictures_per_label": profile.pictures_per_label,
                "drop_count": profile.drop_count,
                "allowed_modes": sorted(profile.allowed_modes),
            }
        )
    return {
        "rates": profiles,
        "legal_combinations": [
            {"rate": rate, "mode": mode} for rate, mode in legal_combinations()
        ],
        "user_value_status": USER_VALUE_STATUS,
    }


def validate(doc) -> dict:
    """``POST /api/validate`` payload for one parsed edit list.

    Runs the frozen analysis and reports whether the document is
    a well-formed, analysable edit list. ``valid`` is True only
    when the analysis completes inside the model (``AMBIGUOUS``
    or ``UNAMBIGUOUS_WITHIN_MODEL``); a document the analysis
    rejects (``INVALID_INPUT``, ``NO_VALID_HYPOTHESIS``,
    ``BOUNDED_INCOMPLETE``) is reported invalid with the same
    ``error_code`` the analysis produced — the caller gets the
    reason, not a silent rewrite.
    """
    result = analyze(doc)
    return {
        "schema": ANALYSIS_SCHEMA,
        "scenario_id": result["scenario_id"],
        "valid": result["status"] in _VALID_STATUSES,
        "status": result["status"],
        "error_code": result["error_code"],
        "hypothesis_count": result["hypothesis_count"],
        "segment_count": result["segment_count"],
        "warnings": list(result["warnings"]),
        "user_value_status": USER_VALUE_STATUS,
        "run_hash": result["run_hash"],
    }


def analyze_edit_list(doc) -> dict:
    """``POST /api/analyze`` payload: the frozen analysis result."""
    return analyze(doc)


def export_report(doc, export_format: str = "json") -> tuple[str, str]:
    """``POST /api/export``: ``(content_type, body_text)``.

    ``export_format`` is ``"json"`` (canonical analysis JSON),
    ``"markdown"`` (the deterministic witness report rendered by
    :func:`frameshift.io.render_markdown_report`) or ``"scenario"``
    (the original scenario document as deterministic JSON, via
    :func:`frameshift.io.export_scenario_json`). Anything else
    raises :class:`ApiError` 400 — the format is never guessed.
    The JSON form is the canonical serialization of the analysis
    result, so its bytes are reproducible from the input alone;
    the scenario form re-imports to the same ``run_hash``.
    """
    if export_format not in ("json", "markdown", "scenario"):
        raise ApiError(
            400,
            "INVALID_EXPORT_FORMAT",
            f"unsupported export format {export_format!r}; "
            f"expected 'json', 'markdown' or 'scenario'",
        )
    if export_format == "scenario":
        return ("application/json; charset=utf-8", export_scenario_json(doc))
    result = analyze(doc)
    if export_format == "json":
        return ("application/json; charset=utf-8", canonical_json(result))
    return ("text/markdown; charset=utf-8", render_markdown_report(result))


def _parse_json_body(body: bytes):
    """Parse a request body as JSON, rejecting non-JSON constants.

    ``parse_constant`` rejects ``NaN`` / ``Infinity`` /
    ``-Infinity`` (not JSON); a float elsewhere in the body is
    left as a float for ``analyze()`` to map to ``INVALID_INPUT``.
    """
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ApiError(400, "INVALID_JSON", "request body is not valid UTF-8") from exc

    def _reject_constant(name: str):
        raise ValueError(f"invalid JSON constant {name}")

    try:
        return json.loads(text, parse_constant=_reject_constant)
    except (ValueError, json.JSONDecodeError) as exc:
        raise ApiError(400, "INVALID_JSON", f"request body is not valid JSON: {exc}") from exc


def _export_document(body_doc):
    """Split an /api/export body into (document, format).

    Accepts ``{"document": <edit-list>, "format": ...}`` and, for
    convenience, a bare edit-list document (format defaults to
    ``"json"``). A ``"format"`` key on a bare edit list is
    treated as the requested format only when the body is not
    itself an edit list — edit lists never carry a ``format``
    field, so there is no ambiguity.
    """
    if isinstance(body_doc, dict) and "document" in body_doc:
        export_format = body_doc.get("format", "json")
        if not isinstance(export_format, str):
            raise ApiError(
                400, "INVALID_EXPORT_FORMAT", "export 'format' must be a string"
            )
        return body_doc["document"], export_format
    return body_doc, "json"


def handle_request(method: str, path: str, body: bytes = b"", headers: dict | None = None):
    """Route one HTTP request; return ``(status, content_type, body)``.

    Pure function over ``(method, path, body, headers)`` — no
    sockets, no files, no clocks. ``path`` may carry a query
    string (ignored for routing, except that ``/api/export`` also
    accepts ``?format=markdown``). ``body`` is raw bytes.
    ``headers`` keys are case-insensitive. Raises nothing for
    analysable documents: analysis failures are 200 responses
    whose body carries the ``INVALID_INPUT`` status.
    """
    clean_path, _, query = path.partition("?")
    query_params = {}
    for pair in query.split("&") if query else []:
        if "=" in pair:
            key, value = pair.split("=", 1)
            query_params[key] = value
    try:
        _check_loopback_headers(headers)
        if clean_path == "/api/health":
            if method != "GET":
                raise ApiError(405, "METHOD_NOT_ALLOWED", "GET only for /api/health")
            return 200, "application/json; charset=utf-8", canonical_json(health()).encode("utf-8")
        if clean_path == "/api/rates":
            if method != "GET":
                raise ApiError(405, "METHOD_NOT_ALLOWED", "GET only for /api/rates")
            return 200, "application/json; charset=utf-8", canonical_json(rates()).encode("utf-8")
        if clean_path in ("/api/validate", "/api/analyze", "/api/export"):
            if method != "POST":
                raise ApiError(405, "METHOD_NOT_ALLOWED", f"POST only for {clean_path}")
            if len(body) > MAX_BODY_BYTES:
                raise ApiError(
                    413, "BODY_TOO_LARGE", f"request body exceeds {MAX_BODY_BYTES} bytes"
                )
            doc = _parse_json_body(body)
            if clean_path == "/api/validate":
                payload = validate(doc)
                return 200, "application/json; charset=utf-8", canonical_json(payload).encode("utf-8")
            if clean_path == "/api/analyze":
                payload = analyze_edit_list(doc)
                return 200, "application/json; charset=utf-8", canonical_json(payload).encode("utf-8")
            document, export_format = _export_document(doc)
            if "format" in query_params:
                export_format = query_params["format"]
            content_type, text = export_report(document, export_format)
            return 200, content_type, text.encode("utf-8")
    except ApiError as exc:
        return exc.status, "application/json; charset=utf-8", canonical_json(exc.to_dict()).encode("utf-8")
    return 404, "application/json; charset=utf-8", canonical_json(
        ApiError(404, "NOT_FOUND", f"unknown path {clean_path!r}").to_dict()
    ).encode("utf-8")
