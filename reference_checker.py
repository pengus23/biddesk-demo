"""Reference Checker: local-only fictional document catalog and scan history."""
import argparse
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from difflib import get_close_matches
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
MAX_BODY = 16000
MAX_TEXT = 6000
CATALOG = [
    {"id": "OPS-101", "title": "Workshop opening checklist", "state": "current", "aliases": ["OPEN"]},
    {"id": "OPS-204", "title": "Equipment handover", "state": "current", "aliases": ["HANDOVER"]},
    {"id": "OPS-240", "title": "End-of-shift handover", "state": "current", "aliases": ["HANDOVER"]},
    {"id": "SAF-210", "title": "Visitor safety briefing", "state": "current", "aliases": ["VISITOR"]},
    {"id": "SAF-100", "title": "Old visitor induction", "state": "retired", "replacement": "SAF-210"},
    {"id": "QMS-320", "title": "Document review schedule", "state": "current", "aliases": ["REVIEW"]},
]
BY_ID = {row["id"]: row for row in CATALOG}
ALIASES = {}
for doc in CATALOG:
    for alias in doc.get("aliases", []):
        ALIASES.setdefault(alias, []).append(doc)
PATTERN = re.compile(r"\[\[([A-Za-z0-9-]{2,32})\]\]")
SAMPLE = (
    "Before opening the workshop, follow [[OPS-101]].\n"
    "Ask visitors to read [[SAF-100]]. Use [[HANDOVER]] at the end of a shift.\n"
    "Log the review under [[QMS-321]]. Repeat [[OPS-101]] when training a new lead."
)

def scan(text):
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
        raise ValueError("Enter 1–6000 characters of fictional text.")
    counts = {}
    for item in PATTERN.finditer(text):
        token = item.group(1).upper()
        row = counts.setdefault(token, {"reference": token, "occurrences": 0})
        row["occurrences"] += 1
    if len(counts) > 80:
        raise ValueError("Use at most 80 distinct references per scan.")
    findings = []
    summary = dict.fromkeys(("resolved", "retired", "ambiguous", "missing"), 0)
    current = [row["id"] for row in CATALOG if row["state"] == "current"]
    for token, row in counts.items():
        if token in BY_ID:
            exact = BY_ID[token]
            kind = "resolved" if exact["state"] == "current" else "retired"
            targets = [exact] if kind == "resolved" else [BY_ID[exact["replacement"]]]
        elif token in ALIASES:
            targets = ALIASES[token]
            kind = "resolved" if len(targets) == 1 else "ambiguous"
        else:
            kind = "missing"
            targets = [BY_ID[key] for key in get_close_matches(token, current, n=2, cutoff=.73)]
        summary[kind] += 1
        findings.append({**row, "status": kind, "candidates": [
            {"id": doc["id"], "title": doc["title"]} for doc in targets
        ]})
    return {"summary": summary, "findings": findings}

def connect(db_path):
    con = sqlite3.connect(db_path, timeout=4)
    con.row_factory = sqlite3.Row
    return con

def create_server(db_path, port=8000):
    with closing(connect(db_path)) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY, label TEXT NOT NULL, created_at TEXT NOT NULL,
            result TEXT NOT NULL
        )""")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def send_bytes(self, status, payload, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)

        def send_json(self, status, payload):
            self.send_bytes(status, json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            route = self.path.split("?", 1)[0]
            assets = {
                "/": ("reference-checker.html", "text/html; charset=utf-8"),
                "/reference-checker.js": ("reference-checker.js", "text/javascript; charset=utf-8"),
                "/reference-checker.css": ("reference-checker.css", "text/css; charset=utf-8"),
            }
            if route in assets:
                filename, kind = assets[route]
                self.send_bytes(200, (BASE / filename).read_bytes(), kind)
            elif route == "/api/catalog":
                self.send_json(200, {"documents": CATALOG, "sample": SAMPLE})
            elif route == "/api/scans":
                with closing(connect(db_path)) as con:
                    records = con.execute("SELECT id,label,created_at,result FROM scans ORDER BY id DESC LIMIT 20").fetchall()
                self.send_json(200, {"items": [
                    {"id": r["id"], "label": r["label"], "created_at": r["created_at"],
                     "summary": json.loads(r["result"])["summary"]} for r in records
                ]})
            elif re.fullmatch(r"/api/scans/[1-9][0-9]{0,17}", route):
                with closing(connect(db_path)) as con:
                    r = con.execute("SELECT * FROM scans WHERE id = ?", (int(route.rsplit("/", 1)[1]),)).fetchone()
                if r is None:
                    self.send_json(404, {"error": "Scan not found."})
                else:
                    self.send_json(200, {"id": r["id"], "label": r["label"], "created_at": r["created_at"], **json.loads(r["result"])})
            else:
                self.send_json(404, {"error": "Not found."})

        do_HEAD = do_GET

        def do_POST(self):
            if self.path != "/api/scans":
                self.send_json(404, {"error": "Not found."})
                return
            if self.headers.get_content_type() != "application/json":
                self.send_json(415, {"error": "Send JSON."})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                size = 0
            if not 0 < size <= MAX_BODY:
                self.send_json(413, {"error": "The request must be between 1 and 16000 bytes."})
                return
            try:
                body = json.loads(self.rfile.read(size).decode("utf-8"))
            except (ValueError, UnicodeError, RecursionError):
                self.send_json(400, {"error": "Could not read the JSON."})
                return
            if not isinstance(body, dict) or not isinstance(body.get("label", ""), str):
                self.send_json(422, {"error": "Enter a label and fictional document text."})
                return
            label = body.get("label", "").strip() or "Untitled sample"
            try:
                if len(label) > 80 or any(ord(ch) < 32 for ch in label):
                    raise ValueError("Use a single-line label up to 80 characters.")
                result = scan(body.get("text"))
            except ValueError as exc:
                self.send_json(422, {"error": str(exc)})
                return
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            with closing(connect(db_path)) as con, con:
                cur = con.execute("INSERT INTO scans (label,created_at,result) VALUES (?,?,?)",
                                  (label, stamp, json.dumps(result, ensure_ascii=False)))
                scan_id = cur.lastrowid
            self.send_json(201, {"id": scan_id, "label": label, "created_at": stamp, **result})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--db", type=Path, default=BASE / "scans.sqlite3")
    args = p.parse_args()
    with create_server(args.db, args.port) as server:
        print(f"Reference Checker: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
