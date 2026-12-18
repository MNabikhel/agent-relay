"""Loopback-only, two-party agent task relay. Never executes message content."""
import argparse
import hmac
import json
import os
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

MAX_BODY = 32768
NAME = re.compile(r"[a-z][a-z0-9-]{0,31}\Z")
KEY = re.compile(r"[A-Za-z0-9_.:-]{1,96}\Z")
TIERS = {
    "off": frozenset(),
    "read": frozenset({"task_view", "history"}),
    "tasks": frozenset({"task_view", "task_write"}),
    "full": frozenset({"task_view", "task_write", "history"}),
}
ID = re.compile(r"/v1/tasks/([0-9a-f]{32})(/result)?\Z")


class ApiError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def now():
    return datetime.now(timezone.utc).isoformat()


def checked_text(value, limit=8192):
    if not isinstance(value, str) or not value.strip():
        raise ApiError(400, "nonempty text required")
    try:
        if len(value.encode("utf-8")) > limit:
            raise ApiError(400, "text too long")
    except UnicodeEncodeError:
        raise ApiError(400, "invalid Unicode") from None
    return value


class Relay:
    def __init__(self, path, peers, routes, grants=None):
        if (not isinstance(peers, dict) or len(peers) < 2
                or any(not NAME.fullmatch(n) or not isinstance(k, str)
                       or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", k)
                       for n, k in peers.items())
                or len(set(peers.values())) != len(peers)):
            raise ValueError("configure unique URL-safe tokens for two or more named peers")
        if (not isinstance(routes, list) or not routes
                or any(not isinstance(pair, list) or len(pair) != 2
                       or any(not isinstance(n, str) or n not in peers for n in pair)
                       or pair[0] == pair[1] for pair in routes)):
            raise ValueError("routes must name distinct configured peers")
        self.path, self.peers, self.routes = path, dict(peers), set(map(tuple, routes))
        grants = {} if grants is None else grants
        if (not isinstance(grants, dict)
                or any(not isinstance(key, str) or tuple(key.split(":")) not in self.routes
                       or not isinstance(tier, str) or tier not in TIERS
                       for key, tier in grants.items())):
            raise ValueError("grants must select a valid tier for an explicitly approved route")
        self.grants = {pair: TIERS[grants.get(":".join(pair), "full")] for pair in self.routes}
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tasks (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
                    sender TEXT NOT NULL, recipient TEXT NOT NULL, client_key TEXT NOT NULL,
                    text TEXT NOT NULL, created TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending', result TEXT, updated TEXT,
                    UNIQUE(sender, client_key)
                );
                CREATE INDEX IF NOT EXISTS inbox ON tasks(recipient, seq);
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def identify(self, authorization):
        if authorization and authorization.startswith("Bearer "):
            token = authorization[7:]
            if re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
                who = None
                for name, secret in self.peers.items():
                    if hmac.compare_digest(token, secret):
                        who = name
                if who:
                    return who
        raise ApiError(401, "authentication required")

    def allowed(self, sender, recipient, capability):
        return capability in self.grants.get((sender, recipient), ())

    def one(self, db, task, who):
        row = db.execute("SELECT * FROM tasks WHERE id=? AND (sender=? OR recipient=?)",
                         (task, who, who)).fetchone()
        if row is None or not self.allowed(row["sender"], row["recipient"], "task_view"):
            raise ApiError(404, "task not found")
        return row

    @staticmethod
    def public(row):
        return {key: row[key] for key in row.keys() if key != "client_key"}

    def dispatch(self, method, target, who, body=None):
        uri = urlsplit(target)
        route = uri.path
        with closing(self.connect()) as db, db:
            if method == "POST" and route == "/v1/tasks":
                if set(body) != {"recipient", "text", "key"}:
                    raise ApiError(400, "expected recipient, text, and key")
                dest, key = body["recipient"], body["key"]
                if not isinstance(dest, str) or not self.allowed(who, dest, "task_write"):
                    raise ApiError(403, "route is not allowed")
                if not isinstance(key, str) or not KEY.fullmatch(key):
                    raise ApiError(400, "invalid idempotency key")
                msg = checked_text(body["text"])
                db.execute("BEGIN IMMEDIATE")
                old = db.execute("SELECT * FROM tasks WHERE sender=? AND client_key=?",
                                 (who, key)).fetchone()
                if old:
                    if old["recipient"] != dest or old["text"] != msg:
                        raise ApiError(409, "key already used for a different request")
                    return 200, self.public(old)
                task = uuid.uuid4().hex
                db.execute("INSERT INTO tasks (id,sender,recipient,client_key,text,created)"
                           " VALUES (?,?,?,?,?,?)", (task, who, dest, key, msg, now()))
                return 201, self.public(self.one(db, task, who))

            if method == "GET" and route in ("/v1/inbox", "/v1/history"):
                history = route == "/v1/history"
                capability = "history" if history else "task_view"
                pairs = [(src, dst) for src, dst in self.grants
                         if (who == dst or (history and who == src))
                         and self.allowed(src, dst, capability)]
                if history and not pairs:
                    raise ApiError(403, "history is not allowed")
                query = parse_qs(uri.query, keep_blank_values=True, max_num_fields=4)
                val = query.get("after", ["0"])
                if set(query) - {"after"} or len(val) != 1 or not re.fullmatch(r"[0-9]{1,18}", val[0]):
                    raise ApiError(400, "invalid inbox cursor")
                after = int(val[0])
                if not pairs:
                    return 200, {"tasks": [], "next_after": after, "has_more": False}
                # Pass pairs as a bound JSON value; no access filtering after pagination.
                rows = db.execute(
                    "SELECT * FROM tasks WHERE seq>? AND EXISTS ("
                    "SELECT 1 FROM json_each(?) AS p "
                    "WHERE sender=json_extract(p.value, '$[0]') AND recipient=json_extract(p.value, '$[1]')"
                    ") ORDER BY seq LIMIT 51", (after, json.dumps(pairs))).fetchall()
                page = rows[:50]
                return 200, {"tasks": [self.public(r) for r in page],
                             "next_after": page[-1]["seq"] if page else after,
                             "has_more": len(rows) > 50}

            match = ID.fullmatch(route)
            if match and method == "GET" and not match[2]:
                return 200, self.public(self.one(db, match[1], who))
            if match and method == "POST" and match[2]:
                if set(body) != {"status", "result"} or body["status"] not in ("completed", "failed"):
                    raise ApiError(400, "expected terminal status and result")
                result = checked_text(body["result"], 16384)
                db.execute("BEGIN IMMEDIATE")
                row = self.one(db, match[1], who)
                if who != row["recipient"] or not self.allowed(row["sender"], who, "task_write"):
                    raise ApiError(403, "recipient does not have result-write permission")
                if row["status"] != "pending":
                    if row["status"] == body["status"] and row["result"] == result:
                        return 200, self.public(row)
                    raise ApiError(409, "task already has a different terminal result")
                db.execute("UPDATE tasks SET status=?, result=?, updated=? WHERE id=?",
                           (body["status"], result, now(), match[1]))
                return 200, self.public(self.one(db, match[1], who))
            raise ApiError(404, "route not found")


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self, *args):
        pass  # Do not log bearer tokens or task payloads.

    def send_json(self, status, data):
        raw = json.dumps(data, ensure_ascii=True).encode("ascii")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def handle_api(self):
        try:
            if self.path == "/health" and self.command == "GET":
                return self.send_json(200, {"ok": True})
            auth = self.headers.get_all("Authorization") or []
            who = self.server.relay.identify(auth[0] if len(auth) == 1 else None)
            body = None
            if self.command == "POST":
                lengths = self.headers.get_all("Content-Length") or []
                if (self.headers.get("Transfer-Encoding") or len(lengths) != 1
                        or not re.fullmatch(r"[0-9]{1,8}", lengths[0])):
                    raise ApiError(400, "one Content-Length required")
                size = int(lengths[0])
                if not 0 < size <= MAX_BODY:
                    raise ApiError(413, "invalid payload size")
                if self.headers.get_content_type() != "application/json":
                    raise ApiError(415, "application/json required")
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ApiError(400, "incomplete body")
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ApiError(400, "JSON object required")
            status, data = self.server.relay.dispatch(self.command, self.path, who, body)
        except ApiError as exc:
            return self.send_json(exc.status, {"error": exc.message})
        except (ValueError, RecursionError):
            return self.send_json(400, {"error": "invalid request"})
        except TimeoutError:
            return self.send_json(408, {"error": "request timed out"})
        except sqlite3.Error:
            return self.send_json(503, {"error": "storage unavailable"})
        return self.send_json(status, data)

    do_GET = handle_api
    do_POST = handle_api


def make_server(relay, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.relay = relay
    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default="relay.sqlite3")
    args = parser.parse_args()
    os.umask(0o077)
    relay = Relay(args.db, json.loads(os.environ["RELAY_PEERS"]),
                  json.loads(os.environ["RELAY_ROUTES"]),
                  json.loads(os.environ.get("RELAY_GRANTS", "{}")))
    with make_server(relay, args.port) as server:
        print(f"Relay listening on http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
