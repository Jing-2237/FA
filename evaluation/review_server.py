"""Loopback-only review UI. Never starts generation or contacts a model."""

import argparse
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

import rubric
from common import SUITE, read, write
from prepare import sha

STATE = SUITE / "review-state.json"
FINAL = Path("reviewed.json")
LOCK = Lock()


def revision():
    return sha(STATE.read_bytes()) if STATE.exists() else "new"


def check_draft(data):
    base = rubric.draft()
    if data["signature"] != base["signature"] or data.get("reviewed") is not False:
        raise ValueError("Invalid draft")
    for v, src in zip(data["items"], base["items"], strict=True):
        for key in ("prompt", "id", "explanation", "note"):
            if src[key] != v[key]:
                raise ValueError("Original question changed")
        for key in ("core", "secondary", "exclude"):
            if not isinstance(v[key], list) or not all(
                isinstance(s, str) for s in v[key]
            ):
                raise ValueError("Invalid list")
        if not all(isinstance(v[k], bool) for k in ("photo", "checked", "flag")):
            raise ValueError("Invalid status")
        if not isinstance(v["memo"], str) or (v["flag"] and v["checked"]):
            raise ValueError("Invalid note or status")


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, payload, kind="application/json"):
        raw = (json.dumps(payload) if kind == "application/json" else payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        with LOCK:
            self.page()

    def page(self):
        if self.headers.get("Host") != self.server.host or self.path not in (
            "/",
            "/review.html",
        ):
            return self.reply(404, {})
        state = (
            read(FINAL) if FINAL.exists() else read(STATE) if STATE.exists() else None
        )
        page = rubric.render(
            {
                "state": state,
                "final": FINAL.exists(),
                "rev": revision(),
                "token": self.server.token,
            }
        )
        self.reply(200, page, "text/html")

    def do_POST(self):
        self.connection.settimeout(10)
        with LOCK:
            self.commit()

    def commit(self):
        if (
            self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.headers.get("X-Review-Token") != self.server.token
            or self.path not in ("/draft", "/submit")
        ):
            return self.reply(403, {})
        if (
            FINAL.exists()
            or rubric.APPROVED.exists()
            or self.headers.get("If-Match") != revision()
        ):
            return self.reply(409, {})
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n < 2_000_000:
                raise ValueError("Too large")
            data = json.loads(self.rfile.read(n))
            if self.path == "/draft":
                check_draft(data)
                write(STATE, data)
            else:
                rubric.check_review(data)
                reviewed = dict(data, reviewed=False)
                check_draft(reviewed)
                if not STATE.exists() or read(STATE)["items"] != reviewed["items"]:
                    return self.reply(409, {})
                write(FINAL, data)
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.reply(400, {})
        self.reply(200, {"rev": revision()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18761)
    args = parser.parse_args()
    if rubric.APPROVED.exists():
        raise SystemExit("Rubric already frozen")
    if FINAL.exists():
        rubric.check_review(read(FINAL))
    elif STATE.exists():
        check_draft(read(STATE))
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as http:
        http.host = "127.0.0.1:" + str(http.server_port)
        http.token = secrets.token_urlsafe(32)
        print("http://" + http.host + "/", flush=True)
        http.serve_forever()
