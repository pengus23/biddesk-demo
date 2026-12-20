"""Local demonstration of a decision workflow. Python 3.10+, standard library only."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

STATIC = Path(__file__).parent
CRITERIA = (
    {"key": "fit", "label": "Project fit", "weight": 40},
    {"key": "capacity", "label": "Team availability", "weight": 35},
    {"key": "clarity", "label": "Scope clarity", "weight": 25},
)
POLICY = {"criteria": CRITERIA, "review_at": 50, "bid_at": 70, "capacity_floor": 1}
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
MAX_BODY = 8192


class ValidationError(ValueError):
    pass


def assess(ratings: dict[str, int]) -> tuple[int, str]:
    """Return a score out of 100 and an illustrative recommendation."""
    weighted = sum(ratings[c["key"]] * c["weight"] for c in CRITERIA)
    score = (weighted + 2) // 4
    if ratings["capacity"] < POLICY["capacity_floor"] or score < POLICY["review_at"]:
        return score, "no-bid"
    return score, "bid" if score >= POLICY["bid_at"] else "review"


def validate(payload: object) -> tuple[str, dict[str, int], str]:
    if not isinstance(payload, dict) or set(payload) - {"opportunity", "ratings", "notes"}:
        raise ValidationError("Send an opportunity, three ratings, and optional notes.")
    name, ratings, notes = payload.get("opportunity"), payload.get("ratings"), payload.get("notes", "")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValidationError("Enter an opportunity name between 1 and 80 characters.")
    if not isinstance(notes, str) or len(notes.strip()) > 500:
        raise ValidationError("Keep optional notes to 500 characters or fewer.")
    if not isinstance(ratings, dict) or set(ratings) != {c["key"] for c in CRITERIA}:
        raise ValidationError("Enter a rating for each of the three criteria.")
    if any(type(value) is not int or not 0 <= value <= 4 for value in ratings.values()):
        raise ValidationError("Each rating must be a whole number from 0 to 4.")
    return name.strip(), ratings, notes.strip()


class Store:
    def __init__(self, path: Path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS assessments (
                    id INTEGER PRIMARY KEY,
                    opportunity TEXT NOT NULL,
                    ratings TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
                    recommendation TEXT NOT NULL CHECK (recommendation IN ('bid', 'review', 'no-bid')),
                    created_at TEXT NOT NULL
                )
            """)

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def record(row: sqlite3.Row) -> dict:
        result = dict(row)
        result["ratings"] = json.loads(result["ratings"])
        return result

    def append(self, body: object) -> dict:
        name, ratings, notes = validate(body)
        score, recommendation = assess(ratings)
        created = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(self.connect()) as db, db:
            cursor = db.execute(
                "INSERT INTO assessments (opportunity, ratings, notes, score, recommendation, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (name, json.dumps(ratings), notes, score, recommendation, created),
            )
            return self.record(db.execute("SELECT * FROM assessments WHERE id = ?", (cursor.lastrowid,)).fetchone())

    def recent(self) -> list[dict]:
        with closing(self.connect()) as db:
            return [self.record(row) for row in db.execute("SELECT * FROM assessments ORDER BY id DESC LIMIT 50")]

    def retrieve(self, item_id: int) -> dict | None:
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM assessments WHERE id = ?", (item_id,)).fetchone()
            return self.record(row) if row else None


def create_server(db_path: Path, port: int = 8000) -> ThreadingHTTPServer:
    store = Store(db_path)

    class Handler(BaseHTTPRequestHandler):
        def allowed_host(self) -> bool:
            host = self.headers.get("Host", "").lower()
            port = self.server.server_port
            ok = host in {f"localhost:{port}", f"127.0.0.1:{port}"}
            if not ok:
                self.send_json(400, {"error": "Use the local address printed at startup."})
            return ok

        def send_bytes(self, status: int, content: bytes, content_type: str, headers: dict | None = None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                "default-src 'self'; style-src 'self'; script-src 'self'; "
                "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(content)

        def send_json(self, status: int, value: object, headers: dict | None = None):
            self.send_bytes(status, json.dumps(value).encode("utf-8"),
                            "application/json; charset=utf-8", headers)

        def do_GET(self):
            if not self.allowed_host():
                return
            path = urlsplit(self.path).path
            if path in ASSETS:
                name, kind = ASSETS[path]
                self.send_bytes(200, (STATIC / name).read_bytes(), kind)
            elif path == "/api/policy":
                self.send_json(200, POLICY)
            elif path == "/api/assessments":
                self.send_json(200, {"items": store.recent()})
            elif match := re.fullmatch(r"/api/assessments/([1-9][0-9]{0,17})", path):
                item = store.retrieve(int(match.group(1)))
                self.send_json(200, item) if item else self.send_json(404, {"error": "Assessment not found."})
            else:
                self.send_json(404, {"error": "Route not found."})

        def do_POST(self):
            if not self.allowed_host():
                return
            if urlsplit(self.path).path != "/api/assessments":
                self.send_json(404, {"error": "Route not found."})
                return
            if self.headers.get_content_type() != "application/json":
                self.send_json(415, {"error": "Send application/json."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if not 0 < length <= MAX_BODY:
                status = 413 if length > MAX_BODY else 400
                self.send_json(status, {"error": "Send a JSON body of 1 to 8192 bytes."})
                return
            try:
                body = json.loads(self.rfile.read(length))
            except (UnicodeError, ValueError, RecursionError):
                self.send_json(400, {"error": "The request body is not valid JSON."})
                return
            try:
                record = store.append(body)
            except ValidationError as error:
                self.send_json(422, {"error": str(error)})
                return
            self.send_json(201, record, {"Location": f"/api/assessments/{record['id']}"})

        def log_message(self, *_):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("assessments.db"), help="Local SQLite file")
    parser.add_argument("--port", type=int, default=8000)
    options = parser.parse_args()
    with create_server(options.db, options.port) as server:
        print(f"BidDesk is running at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
