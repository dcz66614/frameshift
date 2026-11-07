"""Stdlib http.server loopback static + API server (PROJECT_BOOK §9.2 / §11).

Owner: T009 (requires S0 PASS + T008).

- Python standard library only; zero third-party Python
  dependencies at runtime.
- Binds **loopback only**. :func:`validate_bind_host` rejects
  ``0.0.0.0``, any LAN / public address and any DNS name *before*
  a socket is created, and :func:`create_server` re-checks the
  resolved bind address after binding. The server never listens
  on a non-loopback interface, even if a caller passes one.
- Serves the frozen API from :mod:`frameshift.api` (same-origin
  ``/api/*``) and the built static UI (``web/dist`` by default)
  for every other path. No external request is ever made: no
  telemetry, no remote fonts, no CDN, no third-party scripts.
- Static files are resolved strictly inside the static root
  (``..`` traversal, absolute paths and symlinks escaping the
  root are rejected with 404). No directory listing is offered.
- The request body is never logged. ``log_message`` records only
  the method, path, status code and response size.
"""

from __future__ import annotations

import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .api import MAX_BODY_BYTES, handle_request, is_loopback_host

__all__ = [
    "DEFAULT_PORT",
    "FrameShiftRequestHandler",
    "create_server",
    "default_static_dir",
    "run_server",
    "validate_bind_host",
]

# Default port from PROJECT_BOOK §9.2.
DEFAULT_PORT = 8765


def default_static_dir() -> Path:
    """The built UI directory (``<repo>/web/dist``)."""
    return Path(__file__).resolve().parent.parent.parent / "web" / "dist"


def validate_bind_host(host: str) -> str:
    """Return ``host`` iff it is a loopback bind address.

    Raises :class:`ValueError` for anything else — ``0.0.0.0``,
    ``::``, a LAN address, a public address, a DNS name, an
    empty string. The check happens before any socket exists,
    so a rejected host can never end up listening.
    """
    if not isinstance(host, str) or not host.strip():
        raise ValueError("serve host must be a loopback address, got empty host")
    cleaned = host.strip()
    if not is_loopback_host(cleaned):
        raise ValueError(
            f"refusing to bind non-loopback host {cleaned!r}: "
            f"FrameShift serves 127.0.0.1 only"
        )
    return cleaned


def _is_within(root: Path, candidate: Path) -> bool:
    """True iff ``candidate`` resolves inside ``root``."""
    try:
        candidate.relative_to(root)
    except ValueError:
        return False
    return True


class FrameShiftRequestHandler(BaseHTTPRequestHandler):
    """One request: ``/api/*`` via :mod:`frameshift.api`, else static."""

    # Set by :func:`create_server` (a resolved Path or None when
    # the built UI directory does not exist — API still works).
    static_dir: Path | None = None

    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003 - stdlib name
        # Log method / path / status only — never the request
        # body, never the analysed document.
        sys.stderr.write(f"frameshift serve: {self.address_string()} {fmt % args}\n")
        sys.stderr.flush()

    # -- helpers -------------------------------------------------

    def _headers_dict(self) -> dict:
        return {key: value for key, value in self.headers.items()}

    def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _handle_api(self) -> None:
        from .api import ApiError, canonical_json

        # FIX-T013 (R-08a): a non-numeric (or negative) Content-Length
        # used to raise ValueError out of int() and kill this handler
        # thread. Validate first and answer 400 instead; the server
        # stays alive and later requests are unaffected.
        raw_length = self.headers.get("Content-Length")
        try:
            length = int(raw_length) if raw_length is not None else 0
        except (TypeError, ValueError):
            payload = ApiError(
                400,
                "INVALID_CONTENT_LENGTH",
                "Content-Length header is not a valid integer",
            ).to_dict()
            self._send_bytes(
                400,
                "application/json; charset=utf-8",
                canonical_json(payload).encode("utf-8"),
            )
            return
        if length < 0:
            payload = ApiError(
                400,
                "INVALID_CONTENT_LENGTH",
                "Content-Length header must not be negative",
            ).to_dict()
            self._send_bytes(
                400,
                "application/json; charset=utf-8",
                canonical_json(payload).encode("utf-8"),
            )
            return
        if length > MAX_BODY_BYTES:
            # Answer 413 without reading the oversized body.
            payload = ApiError(
                413, "BODY_TOO_LARGE", f"request body exceeds {MAX_BODY_BYTES} bytes"
            ).to_dict()
            self._send_bytes(
                413,
                "application/json; charset=utf-8",
                canonical_json(payload).encode("utf-8"),
            )
            return
        raw = self.rfile.read(length) if length > 0 else b""
        status, content_type, body = handle_request(
            self.command, self.path, raw, self._headers_dict()
        )
        self._send_bytes(status, content_type, body)

    def _serve_static(self) -> None:
        from .api import canonical_json

        if self.static_dir is None:
            payload = {
                "error": {
                    "code": "STATIC_NOT_BUILT",
                    "message": "built UI directory not found; run the web build first",
                }
            }
            self._send_bytes(
                404,
                "application/json; charset=utf-8",
                canonical_json(payload).encode("utf-8"),
            )
            return
        clean_path = self.path.split("?", 1)[0].split("#", 1)[0]
        rel = clean_path.lstrip("/")
        if rel == "":
            rel = "index.html"
        root = self.static_dir.resolve()
        candidate = (root / rel).resolve()
        if not _is_within(root, candidate) or not candidate.is_file():
            payload = {
                "error": {"code": "NOT_FOUND", "message": f"unknown path {clean_path!r}"}
            }
            self._send_bytes(
                404,
                "application/json; charset=utf-8",
                canonical_json(payload).encode("utf-8"),
            )
            return
        content_type, _ = mimetypes.guess_type(str(candidate))
        if content_type is None:
            content_type = "application/octet-stream"
        if content_type.startswith("text/") or content_type in (
            "application/javascript",
            "application/json",
        ):
            content_type += "; charset=utf-8"
        self._send_bytes(200, content_type, candidate.read_bytes())

    # -- verbs ---------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 - stdlib name
        if self.path.split("?", 1)[0].startswith("/api/"):
            self._handle_api()
        else:
            self._serve_static()

    def do_HEAD(self) -> None:  # noqa: N802 - stdlib name
        if self.path.split("?", 1)[0].startswith("/api/"):
            self._handle_api()
        else:
            self._serve_static()

    def do_POST(self) -> None:  # noqa: N802 - stdlib name
        if self.path.split("?", 1)[0].startswith("/api/"):
            self._handle_api()
        else:
            from .api import ApiError, canonical_json

            payload = ApiError(
                404, "NOT_FOUND", f"unknown path {self.path.split('?', 1)[0]!r}"
            ).to_dict()
            self._send_bytes(
                404,
                "application/json; charset=utf-8",
                canonical_json(payload).encode("utf-8"),
            )

    def do_PUT(self) -> None:  # noqa: N802 - stdlib name
        self.do_POST()

    def do_DELETE(self) -> None:  # noqa: N802 - stdlib name
        self.do_POST()

    def do_PATCH(self) -> None:  # noqa: N802 - stdlib name
        self.do_POST()


def create_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT, static_dir=None):
    """Create (but do not start) the loopback server.

    ``host`` must be loopback (checked before binding);
    ``port`` 0 means "pick a free loopback port" (used by tests).
    ``static_dir`` defaults to the built UI (``web/dist``); pass
    ``False`` to disable static serving, or a directory path to
    serve a different root. Raises :class:`ValueError` for a
    non-loopback host or an out-of-range port.
    """
    validate_bind_host(host)
    if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
        raise ValueError(f"port must be an integer in 0..65535, got {port!r}")
    if static_dir is False:
        static_root = None
    elif static_dir is None:
        resolved_static = default_static_dir()
        static_root = resolved_static if resolved_static.is_dir() else None
    else:
        static_root = Path(static_dir)
        static_root = static_root if static_root.is_dir() else None
    handler = type(
        "BoundFrameShiftRequestHandler",
        (FrameShiftRequestHandler,),
        {"static_dir": static_root},
    )
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    # Second layer: the socket we actually got must be loopback.
    bound_host = server.server_address[0]
    if not is_loopback_host(bound_host):
        server.server_close()
        raise ValueError(
            f"refusing to serve on non-loopback bind address {bound_host!r}"
        )
    return server


def run_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT, static_dir=None):
    """Create the loopback server and serve until interrupted."""
    server = create_server(host, port, static_dir)
    bound_host, bound_port = server.server_address[:2]
    print(
        f"frameshift serve: listening on http://{bound_host}:{bound_port} "
        f"(loopback only; no external requests)",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("frameshift serve: stopped", flush=True)
    finally:
        server.server_close()
    return 0
