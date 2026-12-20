import json
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from reference_checker import SAMPLE, create_server, scan


@contextmanager
def running(db):
    server = create_server(db, 0)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def request(base, path, method="GET", body=None, mime=None):
    headers = {"Content-Type": mime or "application/json"} if body is not None else {}
    req = Request(base + path, data=body, headers=headers, method=method)
    try:
        response = urlopen(req, timeout=3)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, response.read()


class ResolverTest(unittest.TestCase):
    def test_sample_exercises_four_states(self):
        r = scan(SAMPLE)
        self.assertEqual(r["summary"], dict(resolved=1, retired=1, ambiguous=1, missing=1))
        self.assertEqual(r["findings"][0]["occurrences"], 2)
        self.assertEqual(r["findings"][1]["candidates"][0]["id"], "SAF-210")
        self.assertEqual([d["id"] for d in r["findings"][2]["candidates"]], ["OPS-204", "OPS-240"])
        self.assertIn("QMS-320", [d["id"] for d in r["findings"][3]["candidates"]])

    def test_case_normalisation_and_unique_alias(self):
        r = scan("[[ops-101]] [[Ops-101]] [[visitor]]")
        self.assertEqual(r["summary"]["resolved"], 2)
        self.assertEqual(r["findings"][0]["occurrences"], 2)
        self.assertEqual(r["findings"][1]["candidates"][0]["id"], "SAF-210")

    def test_no_marker(self):
        self.assertEqual(scan("No references here.")["findings"], [])

    def test_unrelated_reference_has_no_suggestion(self):
        f = scan("[[ZZ-9999]]")["findings"][0]
        self.assertEqual((f["status"], f["candidates"]), ("missing", []))

    def test_rejects_empty_and_too_many_refs(self):
        for value in [None, " ", "x" * 6001, " ".join(f"[[XX-{i}]]" for i in range(81))]:
            with self.subTest(value_type=type(value)), self.assertRaises(ValueError):
                scan(value)


class HttpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "test.sqlite3"

    def test_routes_and_file_allowlist(self):
        with running(self.db) as base:
            for path in ["/", "/reference-checker.js", "/reference-checker.css", "/api/catalog"]:
                self.assertEqual(request(base, path)[0], 200)
            for path in ["/app.py", "/api/scans/1", "/scans.sqlite3"]:
                self.assertEqual(request(base, path)[0], 404)

    def test_scan_survives_restart_and_draft_is_not_returned(self):
        with running(self.db) as base:
            raw = json.dumps({"label":"Fictional review", "text":SAMPLE}).encode()
            status, body = request(base, "/api/scans", "POST", raw)
            self.assertEqual(status, 201)
            saved = json.loads(body)
            self.assertNotIn("text", saved)
        with running(self.db) as base:
            status, body = request(base, f"/api/scans/{saved['id']}")
            self.assertEqual((status, json.loads(body)), (200, saved))
            status, body = request(base, "/api/scans")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["items"][0]["id"], saved["id"])

    def test_bad_requests_do_not_save_rows(self):
        with running(self.db) as base:
            for raw, mime, expected in [
                (b"not-json", None, 400), (b"{}", None, 422), (b"{}", "text/plain", 415),
                (b"x" * 16001, None, 413), (b"[]", None, 422),
            ]:
                self.assertEqual(request(base, "/api/scans", "POST", raw, mime)[0], expected)
            self.assertEqual(json.loads(request(base, "/api/scans")[1])["items"], [])


if __name__ == "__main__":
    unittest.main()
