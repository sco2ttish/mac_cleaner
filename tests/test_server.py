import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import providers
import safety
from scan import ScanItem
from server import QUIT_FLAG, create_server


class ServerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._orig_home = safety.HOME
        self._orig_trash = safety.TRASH
        self._orig_cfg = providers.CONFIG_PATH
        safety.HOME = self.tmp.resolve()
        safety.TRASH = self.tmp / ".Trash"
        providers.CONFIG_PATH = self.tmp / "config.json"
        self.server = None
        self.thread = None
        QUIT_FLAG.clear()

    def tearDown(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        safety.HOME = self._orig_home
        safety.TRASH = self._orig_trash
        providers.CONFIG_PATH = self._orig_cfg
        self._tmp.cleanup()

    def _start(self, data, token="tok", rescan_fn=None):
        self.server = create_server(data, 0, token, rescan_fn=rescan_fn)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        return f"http://127.0.0.1:{self.port}"

    def _post(self, url, body):
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            body = json.loads(e.read().decode())
            e.close()
            return e.code, body

    def _get(self, url):
        with urllib.request.urlopen(url) as resp:
            return resp.status, json.loads(resp.read().decode())

    def test_serves_dashboard(self):
        base = self._start({"items": [], "files": [], "llm": {}, "meta": {}})
        with urllib.request.urlopen(base + "/") as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode()
        self.assertIn("<title>Mac Storage Scan</title>", html)

    def test_quit_endpoint_sets_flag(self):
        base = self._start({"items": [], "files": [], "llm": {}, "meta": {}})
        status, _ = self._post(base + "/quit", {"token": "tok"})
        self.assertEqual(status, 200)
        self.assertTrue(QUIT_FLAG.is_set())

    def test_quit_rejects_bad_token(self):
        base = self._start({"items": [], "files": [], "llm": {}, "meta": {}})
        status, _ = self._post(base + "/quit", {"token": "wrong"})
        self.assertEqual(status, 403)

    def test_rescan_endpoint_updates_data(self):
        def rescan_fn():
            return {
                "items": [],
                "files": [{"name": "new.bin", "path": "/x", "bytes": 5, "tag": "T"}],
                "llm": {},
                "meta": {"provider": "custom"},
            }

        base = self._start(
            {"items": [], "files": [], "llm": {}, "meta": {}}, rescan_fn=rescan_fn
        )
        status, data = self._post(base + "/rescan", {"token": "tok"})
        self.assertEqual(status, 200)
        self.assertEqual(data["files"][0]["name"], "new.bin")
        self.assertEqual(data["meta"]["provider"], "custom")

    def test_delete_endpoint_rejects_bad_token(self):
        base = self._start({"items": [], "files": [], "llm": {}, "meta": {}})
        status, _ = self._post(base + "/delete", {"token": "wrong", "mode": "trash", "paths": []})
        self.assertEqual(status, 403)

    def test_delete_endpoint_deletes_fixture_to_trash(self):
        f = self.tmp / "cache.bin"
        f.write_bytes(b"x")
        items = [ScanItem(path=str(f), bytes=1, kind="cache")]
        base = self._start({"items": items, "files": [], "llm": {}, "meta": {}})
        status, body = self._post(base + "/delete", {"token": "tok", "mode": "trash", "paths": [str(f)]})
        self.assertEqual(status, 200)
        self.assertEqual(body["results"][0]["status"], "ok")
        self.assertTrue((safety.TRASH / "cache.bin").exists())

    def test_config_roundtrip(self):
        base = self._start({"items": [], "files": [], "llm": {}, "meta": {}})
        status, _ = self._post(base + "/config", {"token": "tok", "provider": "openai", "api_key": "sk-secret"})
        self.assertEqual(status, 200)
        status, summary = self._get(base + "/config")
        self.assertEqual(status, 200)
        self.assertEqual(summary["provider"], "openai")
        self.assertTrue(summary["configured"])
        self.assertNotIn("sk-secret", json.dumps(summary))


if __name__ == "__main__":
    unittest.main()
