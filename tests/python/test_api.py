"""T009 Python loopback API tests (PROJECT_BOOK §6.4 / §9.2 / §11).

Coverage:

- Pure routing (``frameshift.api.handle_request``): health, rates,
  validate, analyze, export (JSON + Markdown), error mapping
  (400 / 403 / 404 / 405 / 413), non-loopback Host / Origin
  rejection, body-size bound, determinism and run-hash
  recomputation against the T008 frozen contract.
- Loopback binding (``frameshift.server``): ``0.0.0.0`` and any
  non-loopback host are refused *before* a socket exists;
  a bound server reports ``127.0.0.1`` as its address.
- Live server (real socket, port 0): the five endpoints over
  HTTP, static UI serving from ``web/dist``, path-traversal
  rejection, and a hostile Host header over a raw socket.
- CLI (``python -m frameshift serve``): non-loopback host and
  bad port exit 2 without listening.

No test reads a real video file, makes an external request, or
uses a float as a truth value. All fixtures are the frozen
synthetic T003 fixtures; FS-025's ``run_hash`` is the T008
frozen value, asserted verbatim.
"""

from __future__ import annotations

import http.client
import json
import re
import socket
import threading
import unittest
from pathlib import Path

from frameshift.__main__ import main as cli_main
from frameshift.analyze import analyze, canonical_input
from frameshift.api import (
    MAX_BODY_BYTES,
    ApiError,
    handle_request,
    health,
    is_loopback_host,
    rates,
    validate,
)
from frameshift.canonical import compute_run_hash
from frameshift.server import create_server, validate_bind_host

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"
SRC_DIR = Path(__file__).resolve().parent.parent.parent / "src_py" / "frameshift"

# T008 frozen run hash for FS-025 (see evidence/handoffs/P017-T008).
FS025_RUN_HASH = (
    "sha256:bd341e0b956b2faf672220410251cef3caed299c9c91b63d8f7ca26352470d8c"
)


def load_fixture(fixture_id: str) -> dict:
    return json.loads((FIXTURES_DIR / f"{fixture_id}.json").read_text(encoding="utf-8"))


def post(path: str, doc, headers=None):
    body = doc if isinstance(doc, (bytes, str)) else json.dumps(doc).encode("utf-8")
    if isinstance(body, str):
        body = body.encode("utf-8")
    return handle_request("POST", path, body, headers or {"Host": "127.0.0.1:8765"})


class HealthRatesTests(unittest.TestCase):
    def test_health_payload(self):
        payload = health()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["project_id"], "P017")
        self.assertEqual(payload["spec_version"], "1.0.0")
        self.assertEqual(payload["api_version"], "frameshift.api/v1")
        self.assertEqual(payload["user_value_status"], "USER_VALUE_NOT_MEASURED")
        self.assertTrue(payload["offline"])
        self.assertEqual(payload["model_calls"], 0)

    def test_health_http(self):
        status, content_type, body = handle_request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertEqual(json.loads(body)["status"], "ok")

    def test_rates_five_exact_profiles(self):
        payload = rates()
        ids = [p["rate_id"] for p in payload["rates"]]
        self.assertEqual(
            ids, ["24000/1001", "24/1", "25/1", "30000/1001", "60000/1001"]
        )
        by_id = {p["rate_id"]: p for p in payload["rates"]}
        self.assertEqual(by_id["24000/1001"]["display_name"], "23.976")
        self.assertEqual(by_id["24000/1001"]["picture_rate"], "24000/1001")
        self.assertEqual(by_id["60000/1001"]["display_name"], "59.94")
        self.assertEqual(by_id["60000/1001"]["picture_rate"], "60000/1001")
        # 59.94 is the frame-pair profile: 2 pictures per label, never 60.
        self.assertEqual(by_id["60000/1001"]["pictures_per_label"], 2)
        self.assertEqual(by_id["60000/1001"]["nominal_label_rate"], 30)
        self.assertEqual(by_id["30000/1001"]["allowed_modes"], ["DF", "NDF"])
        self.assertEqual(by_id["24000/1001"]["allowed_modes"], ["NDF"])
        # No decimal rate strings anywhere in the payload.
        for profile in payload["rates"]:
            self.assertNotIn(".", profile["picture_rate"])
        # Seven legal (rate, mode) combinations.
        self.assertEqual(len(payload["legal_combinations"]), 7)

    def test_rates_http(self):
        status, _, body = handle_request("GET", "/api/rates")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["rates"]), 5)


class ValidateAnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.fs025 = load_fixture("FS-025")
        self.fs031 = load_fixture("FS-031")

    def test_validate_ambiguous_fixture(self):
        payload = validate(self.fs025)
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["status"], "AMBIGUOUS")
        self.assertIsNone(payload["error_code"])
        self.assertEqual(payload["hypothesis_count"], 7)
        self.assertEqual(payload["segment_count"], 1)
        self.assertEqual(payload["run_hash"], FS025_RUN_HASH)

    def test_validate_http(self):
        status, _, body = post("/api/validate", self.fs025)
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["status"], "AMBIGUOUS")

    def test_validate_malformed_is_invalid_not_exception(self):
        payload = validate({})
        self.assertFalse(payload["valid"])
        self.assertEqual(payload["status"], "INVALID_INPUT")
        self.assertIsNotNone(payload["error_code"])
        self.assertTrue(payload["run_hash"].startswith("sha256:"))

    def test_validate_over_500_segments(self):
        doc = dict(self.fs025)
        doc["segments"] = [
            {"id": f"C{i:03d}", "source_in": "00:00:00:00", "source_out": "00:00:01:00"}
            for i in range(501)
        ]
        payload = validate(doc)
        self.assertFalse(payload["valid"])
        self.assertEqual(payload["status"], "BOUNDED_INCOMPLETE")
        self.assertEqual(payload["error_code"], "SEGMENT_LIMIT_EXCEEDED")

    def test_analyze_matches_frozen_analyze(self):
        status, _, body = post("/api/analyze", self.fs025)
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload, analyze(self.fs025))
        self.assertEqual(payload["status"], "AMBIGUOUS")
        self.assertEqual(payload["run_hash"], FS025_RUN_HASH)
        # §6.3 example witness values, exact fraction strings.
        # The witness pair is in normalized hypothesis-id order,
        # so hypothesis A is "24/1|NDF|HALF_OPEN" here.
        witness = payload["shortest_witness"]
        self.assertEqual(witness["hypothesis_a"], "24/1|NDF|HALF_OPEN")
        self.assertEqual(witness["hypothesis_b"], "24000/1001|NDF|HALF_OPEN")
        self.assertEqual(witness["timeline_boundary_a"], "86400000/1001")
        self.assertEqual(witness["timeline_boundary_b"], "86400/1")
        self.assertEqual(witness["delta_target_frames"], "86400/1001")

    def test_analyze_continuity_label_skip_only(self):
        status, _, body = post("/api/analyze", self.fs031)
        self.assertEqual(status, 200)
        payload = json.loads(body)
        statuses = {f["classification"] for f in payload["continuity_findings"]}
        self.assertIn("LABEL_SKIP_ONLY", statuses)

    def test_analyze_all_frozen_fixtures_match_direct_analyze(self):
        # Every frozen fixture through HTTP must equal the direct
        # analyze() result — the API adds no logic of its own.
        for path in sorted(FIXTURES_DIR.glob("FS-*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            status, _, body = post("/api/analyze", doc)
            self.assertEqual(status, 200, path.name)
            self.assertEqual(json.loads(body), analyze(doc), path.name)

    def test_analyze_malformed_doc_returns_invalid_input_http_200(self):
        status, _, body = post("/api/analyze", {"schema": "wrong"})
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["status"], "INVALID_INPUT")

    def test_analyze_non_dict_json_returns_invalid_input(self):
        status, _, body = post("/api/analyze", b"[1, 2, 3]")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "INVALID_INPUT")

    def test_analyze_float_in_body_maps_to_invalid_input(self):
        # A float step must never be silently converted or crash.
        doc = dict(self.fs031)
        doc["continuity_assertions"] = [
            {
                "id": "A001",
                "from_timecode": "00:00:59;29",
                "to_timecode": "00:01:00;02",
                "expected_picture_frame_step": 1.5,
            }
        ]
        status, _, body = post("/api/analyze", doc)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "INVALID_INPUT")

    def test_analyze_deterministic_bytes_and_recomputable_hash(self):
        _, _, body1 = post("/api/analyze", self.fs025)
        _, _, body2 = post("/api/analyze", self.fs025)
        self.assertEqual(body1, body2)
        payload = json.loads(body1)
        result = dict(payload)
        run_hash = result.pop("run_hash")
        self.assertEqual(
            compute_run_hash(canonical_input(self.fs025), result), run_hash
        )


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.fs025 = load_fixture("FS-025")

    def test_export_json_matches_analyze(self):
        status, content_type, body = post(
            "/api/export", {"document": self.fs025, "format": "json"}
        )
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertEqual(json.loads(body), analyze(self.fs025))

    def test_export_bare_document_defaults_to_json(self):
        status, content_type, body = post("/api/export", self.fs025)
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertEqual(json.loads(body)["run_hash"], FS025_RUN_HASH)

    def test_export_markdown_contains_witness_and_hash(self):
        status, content_type, body = post(
            "/api/export", {"document": self.fs025, "format": "markdown"}
        )
        self.assertEqual(status, 200)
        self.assertIn("text/markdown", content_type)
        text = body.decode("utf-8")
        self.assertIn("AMBIGUOUS", text)
        self.assertIn("86400/1", text)
        self.assertIn("86400000/1001", text)
        self.assertIn("86400/1001", text)
        self.assertIn(FS025_RUN_HASH, text)
        self.assertIn("USER_VALUE_NOT_MEASURED", text)

    def test_export_markdown_continuity_uses_classification(self):
        fs031 = load_fixture("FS-031")
        _, _, body = post("/api/export", {"document": fs031, "format": "markdown"})
        text = body.decode("utf-8")
        self.assertIn("LABEL_SKIP_ONLY", text)
        self.assertIn("A001", text)

    def test_export_markdown_deterministic(self):
        _, _, body1 = post("/api/export", {"document": self.fs025, "format": "markdown"})
        _, _, body2 = post("/api/export", {"document": self.fs025, "format": "markdown"})
        self.assertEqual(body1, body2)

    def test_export_markdown_via_query_param(self):
        status, content_type, body = handle_request(
            "POST",
            "/api/export?format=markdown",
            json.dumps(self.fs025).encode("utf-8"),
            {"Host": "127.0.0.1:8765"},
        )
        self.assertEqual(status, 200)
        self.assertIn("text/markdown", content_type)
        self.assertIn("AMBIGUOUS", body.decode("utf-8"))

    def test_export_unknown_format_400(self):
        status, _, body = post(
            "/api/export", {"document": self.fs025, "format": "pdf"}
        )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "INVALID_EXPORT_FORMAT")

    def test_export_non_string_format_400(self):
        status, _, body = post(
            "/api/export", {"document": self.fs025, "format": 3}
        )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "INVALID_EXPORT_FORMAT")


class RoutingErrorTests(unittest.TestCase):
    def test_unknown_path_404(self):
        status, _, body = handle_request("GET", "/nope")
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body)["error"]["code"], "NOT_FOUND")

    def test_wrong_method_405(self):
        status, _, body = handle_request("GET", "/api/analyze")
        self.assertEqual(status, 405)
        self.assertEqual(json.loads(body)["error"]["code"], "METHOD_NOT_ALLOWED")
        status, _, body = handle_request(
            "POST", "/api/health", b"", {"Host": "127.0.0.1"}
        )
        self.assertEqual(status, 405)

    def test_invalid_json_400(self):
        status, _, body = post("/api/analyze", b"{not json")
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "INVALID_JSON")

    def test_nan_constant_400(self):
        status, _, body = post("/api/analyze", b'{"x": NaN}')
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "INVALID_JSON")

    def test_non_utf8_body_400(self):
        status, _, body = handle_request(
            "POST", "/api/analyze", b"\xff\xfe{}", {"Host": "127.0.0.1"}
        )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "INVALID_JSON")

    def test_oversized_body_413(self):
        big = b" " * (MAX_BODY_BYTES + 1)
        status, _, body = handle_request(
            "POST", "/api/analyze", big, {"Host": "127.0.0.1"}
        )
        self.assertEqual(status, 413)
        self.assertEqual(json.loads(body)["error"]["code"], "BODY_TOO_LARGE")

    def test_query_string_ignored_for_health(self):
        status, _, body = handle_request("GET", "/api/health?x=1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "ok")


class LoopbackHeaderTests(unittest.TestCase):
    def test_loopback_hosts_accepted(self):
        for host in ("127.0.0.1", "127.0.0.2", "127.1.2.3", "localhost", "LOCALHOST", "::1", "[::1]"):
            self.assertTrue(is_loopback_host(host), host)

    def test_non_loopback_hosts_rejected(self):
        for host in (
            "0.0.0.0",
            "192.168.1.1",
            "10.0.0.5",
            "8.8.8.8",
            "example.com",
            "frameshift.local",
            "",
            "127.0.0.1.evil.com",
            "256.0.0.1",
        ):
            self.assertFalse(is_loopback_host(host), host)

    def test_non_loopback_host_header_403(self):
        status, _, body = handle_request(
            "GET", "/api/health", b"", {"Host": "example.com"}
        )
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body)["error"]["code"], "FORBIDDEN_HOST")

    def test_non_loopback_origin_403(self):
        status, _, body = handle_request(
            "GET",
            "/api/health",
            b"",
            {"Host": "127.0.0.1:8765", "Origin": "http://evil.example"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body)["error"]["code"], "FORBIDDEN_ORIGIN")

    def test_loopback_origin_accepted(self):
        status, _, _ = handle_request(
            "GET",
            "/api/health",
            b"",
            {"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"},
        )
        self.assertEqual(status, 200)

    def test_host_with_port_accepted(self):
        status, _, _ = handle_request(
            "GET", "/api/health", b"", {"Host": "127.0.0.1:8765"}
        )
        self.assertEqual(status, 200)


class BindTests(unittest.TestCase):
    def test_validate_bind_host_rejects_non_loopback(self):
        for host in ("0.0.0.0", "0.0.0.0:8765", "192.168.1.1", "10.0.0.1", "example.com", "", "  "):
            with self.assertRaises(ValueError, msg=host):
                validate_bind_host(host)

    def test_validate_bind_host_accepts_loopback(self):
        self.assertEqual(validate_bind_host("127.0.0.1"), "127.0.0.1")
        self.assertEqual(validate_bind_host("localhost"), "localhost")

    def test_create_server_rejects_0000_before_binding(self):
        with self.assertRaises(ValueError):
            create_server("0.0.0.0", 0)
        with self.assertRaises(ValueError):
            create_server("192.168.1.1", 0)

    def test_create_server_rejects_bad_port(self):
        with self.assertRaises(ValueError):
            create_server("127.0.0.1", 70000)
        with self.assertRaises(ValueError):
            create_server("127.0.0.1", -1)

    def test_create_server_binds_loopback_only(self):
        server = create_server("127.0.0.1", 0)
        try:
            self.assertEqual(server.server_address[0], "127.0.0.1")
            self.assertGreater(server.server_address[1], 0)
        finally:
            server.server_close()

    def test_no_float_or_remote_import_in_api_server(self):
        for name in ("api.py", "server.py", "__main__.py"):
            text = (SRC_DIR / name).read_text(encoding="utf-8")
            self.assertNotIn("float(", text, name)
            self.assertNotIn("round(", text, name)
            self.assertNotIn("import requests", text, name)
            self.assertNotIn("urllib.request", text, name)
            self.assertNotIn("http.client", text, name)


class CliTests(unittest.TestCase):
    def test_serve_rejects_0000(self):
        self.assertEqual(cli_main(["serve", "--host", "0.0.0.0"]), 2)

    def test_serve_rejects_lan_host(self):
        self.assertEqual(cli_main(["serve", "--host", "192.168.1.1"]), 2)

    def test_serve_rejects_bad_port(self):
        self.assertEqual(cli_main(["serve", "--port", "notaport"]), 2)
        self.assertEqual(cli_main(["serve", "--port", "0"]), 2)
        self.assertEqual(cli_main(["serve", "--port", "70000"]), 2)

    def test_serve_rejects_unknown_arg(self):
        self.assertEqual(cli_main(["serve", "--nope"]), 2)

    def test_unknown_subcommand(self):
        self.assertEqual(cli_main(["bogus"]), 2)


class LiveServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.fs025 = load_fixture("FS-025")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _conn(self):
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)

    def test_live_health(self):
        conn = self._conn()
        conn.request("GET", "/api/health")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertEqual(json.loads(resp.read())["status"], "ok")
        conn.close()

    def test_live_rates(self):
        conn = self._conn()
        conn.request("GET", "/api/rates")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertEqual(len(json.loads(resp.read())["rates"]), 5)
        conn.close()

    def test_live_analyze_fs025(self):
        conn = self._conn()
        conn.request(
            "POST",
            "/api/analyze",
            body=json.dumps(self.fs025),
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        payload = json.loads(resp.read())
        self.assertEqual(payload["status"], "AMBIGUOUS")
        self.assertEqual(payload["run_hash"], FS025_RUN_HASH)
        conn.close()

    def test_live_validate_and_export(self):
        conn = self._conn()
        conn.request(
            "POST",
            "/api/validate",
            body=json.dumps(self.fs025),
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertTrue(json.loads(resp.read())["valid"])
        conn.close()

        conn = self._conn()
        conn.request(
            "POST",
            "/api/export",
            body=json.dumps({"document": self.fs025, "format": "markdown"}),
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertIn("text/markdown", resp.getheader("Content-Type"))
        self.assertIn("AMBIGUOUS", resp.read().decode("utf-8"))
        conn.close()

    def test_live_static_index(self):
        conn = self._conn()
        conn.request("GET", "/")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertIn("text/html", resp.getheader("Content-Type"))
        self.assertIn("FrameShift", resp.read().decode("utf-8"))
        conn.close()

    def test_live_static_asset(self):
        # NOTE (T012): generalised — no pinned content-hash filename.
        # T009 pinned the T001 skeleton hash (index-5zxx7FeA.js), T010
        # re-pinned it (index-P8cfK4rl.js), T011 re-pinned it again
        # (index-DhH0P9eq.js). Every rebuild changes the hash, so the
        # test now reads the real asset paths out of the built
        # web/dist/index.html and fetches each of them live: the live
        # server must serve every asset the built page references
        # with 200. Intent unchanged (static asset serves 200);
        # web/dist is gitignored and rebuilt from the frozen commit
        # at release time (T014).
        dist_index = (
            Path(__file__).resolve().parent.parent.parent
            / "web"
            / "dist"
            / "index.html"
        )
        self.assertTrue(
            dist_index.is_file(),
            "web/dist/index.html missing — run `npm run build` first",
        )
        html = dist_index.read_text(encoding="utf-8")
        assets = sorted(set(re.findall(r'["\'](/assets/[^"\']+)["\']', html)))
        self.assertTrue(
            assets, "no /assets/ references found in web/dist/index.html"
        )
        self.assertTrue(
            any(a.endswith(".js") for a in assets),
            f"built index.html references no .js asset: {assets}",
        )
        for asset in assets:
            conn = self._conn()
            conn.request("GET", asset)
            resp = conn.getresponse()
            body = resp.read()
            self.assertEqual(resp.status, 200, f"GET {asset}")
            self.assertTrue(len(body) > 0, f"GET {asset} returned empty body")
            conn.close()

    def test_live_static_traversal_rejected(self):
        conn = self._conn()
        conn.request("GET", "/../pyproject.toml")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 404)
        conn.close()

    def test_live_unknown_path_404(self):
        conn = self._conn()
        conn.request("GET", "/does-not-exist")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 404)
        conn.close()

    def test_live_hostile_host_header_raw_socket(self):
        # A Host header naming a non-loopback host must be refused
        # even though the socket itself is loopback.
        raw = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        try:
            raw.sendall(
                b"GET /api/health HTTP/1.1\r\n"
                b"Host: evil.example\r\n"
                b"Connection: close\r\n\r\n"
            )
            data = b""
            while True:
                chunk = raw.recv(4096)
                if not chunk:
                    break
                data += chunk
        finally:
            raw.close()
        self.assertTrue(data.startswith(b"HTTP/1.1 403"), data[:60])
        self.assertIn(b"FORBIDDEN_HOST", data)

    def test_live_oversized_body_413(self):
        conn = self._conn()
        conn.request(
            "POST",
            "/api/analyze",
            body=b" " * (MAX_BODY_BYTES + 1),
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        resp.read()
        self.assertEqual(resp.status, 413)
        conn.close()

    def test_live_non_numeric_content_length_400_and_server_survives(self):
        # FIX-T013 (R-08a): a non-numeric Content-Length used to raise
        # ValueError out of int() and kill the handler thread. It must
        # now get a 400 and the server must still answer afterwards.
        # Sent over a raw socket: http.client will not emit a
        # non-numeric Content-Length for us.
        raw = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        try:
            raw.sendall(
                b"POST /api/analyze HTTP/1.1\r\n"
                b"Host: 127.0.0.1\r\n"
                b"Content-Type: application/json\r\n"
                b"Content-Length: abc\r\n"
                b"Connection: close\r\n\r\n"
            )
            data = b""
            while True:
                chunk = raw.recv(4096)
                if not chunk:
                    break
                data += chunk
        finally:
            raw.close()
        self.assertTrue(data.startswith(b"HTTP/1.1 400"), data[:60])
        self.assertIn(b"INVALID_CONTENT_LENGTH", data)
        # The server is still alive: a normal request afterwards works.
        conn = self._conn()
        conn.request("GET", "/api/health")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertEqual(json.loads(resp.read())["status"], "ok")
        conn.close()


if __name__ == "__main__":
    unittest.main()
