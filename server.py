"""Localhost HTTP server: serve the dashboard + scan data, and handle delete/config."""

from __future__ import annotations

import json
import sys
import threading
import time
import urllib.parse
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import providers
import progress
import safety
from scan import ScanItem


class Handler(BaseHTTPRequestHandler):
    items: list[ScanItem] = []
    files: list = []
    llm: dict = {}
    meta: dict = {}
    token: str = ""
    dashboard_path: str = ""
    last_activity: float = 0.0
    rescan_fn = None

    def _mark(self) -> None:
        type(self).last_activity = time.time()

    def _send_json(self, code: int, obj) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, code: int, text: str) -> None:
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def _data_payload(self) -> dict:
        return {
            "items": [asdict(i) for i in self.items],
            "files": self.files,
            "llm": self.llm,
            "meta": self.meta,
        }

    def do_GET(self):
        self._mark()
        path = urllib.parse.urlparse(self.path).path
        if path == "/":
            try:
                text = Path(self.dashboard_path).read_text()
                self._send_html(200, text)
            except OSError:
                self._send_json(500, {"error": "dashboard not found"})
        elif path == "/data":
            self._send_json(200, self._data_payload())
        elif path == "/config":
            self._send_json(200, providers.config_summary())
        elif path == "/progress":
            self._send_json(200, progress.get())
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        self._mark()
        path = urllib.parse.urlparse(self.path).path
        body = self._read_json()
        if path == "/delete":
            self._handle_delete(body)
        elif path == "/config":
            self._handle_config(body)
        elif path == "/quit":
            self._handle_quit(body)
        elif path == "/rescan":
            self._handle_rescan(body)
        else:
            self._send_json(404, {"error": "not found"})

    def _handle_delete(self, body: dict) -> None:
        if body.get("token") != self.token:
            self._send_json(403, {"error": "bad token"})
            return
        mode = body.get("mode", "trash")
        paths = body.get("paths", [])
        accepted, rejected = safety.validate_selection(paths, self.items)
        results = [{"path": p, **safety.delete_path(p, mode)} for p in accepted]
        self._send_json(200, {"results": results, "rejected": rejected})

    def _handle_config(self, body: dict) -> None:
        if body.get("token") != self.token:
            self._send_json(403, {"error": "bad token"})
            return
        provider_name = body.get("provider")
        secret_keys = (
            "api_key",
            "client_id",
            "client_secret",
            "model",
            "folder_id",
            "api_type",
            "base_url",
            "extra_headers",
        )
        secrets = {k: v for k, v in body.items() if k in secret_keys and v}
        try:
            providers.save_config(provider_name, secrets)
        except Exception as e:
            print(f"[mac-cleaner] save config error: {e}", file=sys.stderr)
            self._send_json(500, {"error": "could not save config"})
            return
        self._send_json(200, providers.config_summary())

    def _handle_quit(self, body: dict) -> None:
        if body.get("token") != self.token:
            self._send_json(403, {"error": "bad token"})
            return
        QUIT_FLAG.set()
        self._send_json(200, {"ok": True})

    def _handle_rescan(self, body: dict) -> None:
        if body.get("token") != self.token:
            self._send_json(403, {"error": "bad token"})
            return
        if not type(self).rescan_fn:
            self._send_json(501, {"error": "rescan not available"})
            return
        try:
            data = type(self).rescan_fn()
        except Exception as e:
            print(f"[mac-cleaner] rescan error: {e}", file=sys.stderr)
            self._send_json(500, {"error": "rescan failed"})
            return
        type(self).items = data.get("items", [])
        type(self).files = data.get("files", [])
        type(self).llm = data.get("llm", {})
        type(self).meta = data.get("meta", {})
        self._send_json(200, self._data_payload())

    def log_message(self, format, *args):
        pass  # silence per-request logging


def create_server(data: dict, port: int, token: str) -> ThreadingHTTPServer:
    Handler.items = data.get("items", [])
    Handler.files = data.get("files", [])
    Handler.llm = data.get("llm", {})
    Handler.meta = data.get("meta", {})
    Handler.token = token
    Handler.dashboard_path = str(Path(__file__).parent / "dashboard.html")
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


IDLE_SECONDS = 30 * 60  # shut down after 30 minutes without a request

QUIT_FLAG = threading.Event()


def create_server(data: dict, port: int, token: str, rescan_fn=None) -> ThreadingHTTPServer:
    Handler.items = data.get("items", [])
    Handler.files = data.get("files", [])
    Handler.llm = data.get("llm", {})
    Handler.meta = data.get("meta", {})
    Handler.token = token
    Handler.rescan_fn = rescan_fn
    Handler.dashboard_path = str(Path(__file__).parent / "dashboard.html")
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def run(data: dict, port: int, token: str, rescan_fn=None) -> None:
    QUIT_FLAG.clear()
    server = create_server(data, port, token, rescan_fn=rescan_fn)
    Handler.last_activity = time.time()
    serve_thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True
    )
    serve_thread.start()
    try:
        while True:
            time.sleep(1)
            if QUIT_FLAG.is_set() or (time.time() - Handler.last_activity > IDLE_SECONDS):
                break
    finally:
        server.shutdown()
        server.server_close()
