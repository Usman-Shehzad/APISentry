import http.server
import json
import threading
import urllib.parse

import pytest


class _Handler(http.server.BaseHTTPRequestHandler):
    def _respond(self, send_body: bool = True):
        srv = self.server
        srv.log.append((self.command, self.path, self.headers.get("Authorization")))
        parts = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(parts.query)
        if parts.path == "/crash":  # 500 for a whole region of valid inputs
            n = q.get("limit", ["100"])[0]
            if srv.crash and n.lstrip("-").isdigit() and int(n) < 50:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"Traceback: secret internals")
                return
            self.send_response(200)
            self.end_headers()
            return
        if parts.path == "/shape":  # documented as {"id": integer}
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"id": "oops" if srv.bad_shape else 1}).encode())
            return
        if parts.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", f"{srv.trap_url}/followed")
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()

    do_GET = _respond

    def do_HEAD(self):
        self._respond(False)

    def do_POST(self):
        self.server.log.append((self.command, self.path, None))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


def _spec(extra_paths=None):
    ok = {"200": {"description": "ok"}}
    paths = {
        "/crash": {
            "get": {"parameters": [{"name": "limit", "in": "query", "schema": {"type": "integer", "minimum": -1000, "maximum": 1000}}], "responses": ok},
            "post": {"responses": ok},
        },
        "/shape": {"get": {"responses": {"200": {"description": "ok", "content": {"application/json": {"schema": {
            "type": "object", "required": ["id"], "properties": {"id": {"type": "integer"}}}}}}}}},
    }
    paths.update(extra_paths or {})
    return {"openapi": "3.0.0", "info": {"title": "T", "version": "1"}, "paths": paths}


@pytest.fixture()
def spec():
    return _spec()


@pytest.fixture()
def make_spec():
    return _spec


@pytest.fixture()
def target():
    """A real HTTP server on localhost (Schemathesis speaks real HTTP). Flags can be flipped mid-test."""
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.log, srv.crash, srv.bad_shape = [], True, True
    trap = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    trap.log, trap.crash, trap.bad_shape = [], False, False
    srv.trap_url = f"http://127.0.0.1:{trap.server_port}"
    for s in (srv, trap):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    srv.url = f"http://127.0.0.1:{srv.server_port}"
    srv.trap_log = trap.log
    yield srv
    for s in (srv, trap):
        s.shutdown()
        s.server_close()


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    """The production 10 requests/second limit would only slow the tests down."""
    from app.modules.fuzz import engine

    monkeypatch.setattr(engine, "RATE_LIMIT", None)
