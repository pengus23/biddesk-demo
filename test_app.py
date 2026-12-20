"""Unit tests and real local HTTP + SQLite integration tests."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from app import assess, create_server, validate, ValidationError


def sample(name="Riverside community hub"):
    return {"opportunity": name, "ratings": {"fit": 4, "capacity": 1, "clarity": 3},
            "notes": "Confirm staffing before committing."}


@contextmanager
def running(db_path):
    with create_server(db_path, 0) as server:
        runner = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        runner.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            runner.join()


def call(port, method, path, payload=None, type_="application/json"):
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        body = json.dumps(payload) if isinstance(payload, dict) else payload
        headers = {"Content-Type": type_} if body is not None else {}
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        content_type = response.getheader("Content-Type")
        data = json.loads(raw) if content_type.startswith("application/json") else raw.decode()
        return response.status, data, dict(response.getheaders())
    finally:
        connection.close()


class Scoring(unittest.TestCase):
    def test_three_recommendations(self):
        self.assertEqual(assess(dict(fit=4, capacity=4, clarity=4)), (100, "bid"))
        self.assertEqual(assess(sample()["ratings"]), (68, "review"))
        self.assertEqual(assess(dict(fit=1, capacity=1, clarity=1)), (25, "no-bid"))

    def test_threshold_edges(self):
        self.assertEqual(assess(dict(fit=2, capacity=2, clarity=2)), (50, "review"))
        self.assertEqual(assess(dict(fit=4, capacity=2, clarity=2)), (70, "bid"))

    def test_capacity_is_a_gate_not_just_a_weight(self):
        self.assertEqual(assess(dict(fit=4, capacity=0, clarity=4)), (65, "no-bid"))

    def test_validation_normalises_whitespace(self):
        payload = sample("  Park upgrade  ")
        payload["notes"] = " Check availability. "
        self.assertEqual(validate(payload), ("Park upgrade", payload["ratings"], "Check availability."))

    def test_only_whole_integer_ratings_and_complete_keys(self):
        for value in [True, None, "4", 2.5, -1, 5]:
            with self.subTest(value=value):
                payload = sample()
                payload["ratings"]["capacity"] = value
                with self.assertRaises(ValidationError):
                    validate(payload)
        payload = sample()
        del payload["ratings"]["clarity"]
        with self.assertRaises(ValidationError):
            validate(payload)


class HttpAndSqlite(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.db = Path(self.directory.name) / "test.db"

    def test_frontend_and_policy_are_served(self):
        with running(self.db) as port:
            status, body, headers = call(port, "GET", "/")
            self.assertEqual(status, 200)
            self.assertIn("Is this bid worth pursuing?", body)
            self.assertIn("Content-Security-Policy", headers)
            self.assertEqual(call(port, "GET", "/styles.css")[0], 200)
            self.assertEqual(call(port, "GET", "/app.js")[0], 200)
            self.assertEqual(call(port, "GET", "/api/policy")[1]["bid_at"], 70)

    def test_post_returns_server_computed_result_and_location(self):
        with running(self.db) as port:
            status, item, headers = call(port, "POST", "/api/assessments", sample())
            self.assertEqual(status, 201)
            self.assertEqual((item["score"], item["recommendation"]), (68, "review"))
            self.assertEqual(call(port, "GET", headers["Location"])[1], item)

    def test_persistence_and_order_after_new_server(self):
        with running(self.db) as port:
            for name in ["Riverside", "Library expansion"]:
                self.assertEqual(call(port, "POST", "/api/assessments", sample(name))[0], 201)
        with running(self.db) as port:
            status, out, _ = call(port, "GET", "/api/assessments")
            self.assertEqual(status, 200)
            self.assertEqual([x["opportunity"] for x in out["items"]], ["Library expansion", "Riverside"])
            self.assertEqual(call(port, "GET", "/api/assessments/1")[1]["opportunity"], "Riverside")

    def test_bad_inputs_do_not_create_rows(self):
        with running(self.db) as port:
            self.assertEqual(call(port, "POST", "/api/assessments", '{"broken":')[0], 400)
            self.assertEqual(call(port, "POST", "/api/assessments", sample("  "))[0], 422)
            self.assertEqual(call(port, "POST", "/api/assessments", sample(), "text/plain")[0], 415)
            self.assertEqual(call(port, "POST", "/api/assessments", {**sample(), "score": 100})[0], 422)
            self.assertEqual(call(port, "POST", "/api/assessments", "a" * 8193)[0], 413)
            self.assertEqual(call(port, "GET", "/api/assessments")[1], {"items": []})
            self.assertEqual(call(port, "GET", "/api/assessments/999")[0], 404)


if __name__ == "__main__":
    unittest.main()
