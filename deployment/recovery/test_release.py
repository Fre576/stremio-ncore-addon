import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, HTTPServer
import release as r

OLD = r.NAME + ":resume-0.8.8"
NEW = r.NAME + ":trial-0.9.0"


class Fake:
    def __init__(self, path):
        self.override = path / "compose.limiter.yaml"
        self.original = f"services:\n  {r.NAME}:\n    image: {OLD}\n    environment:\n      KEEP: '1'\n".encode()
        self.override.write_bytes(self.original)
        self.live = OLD
        self.starts = []
        self.failure = ""
        self.calls = 0

    def idle(self):
        self.calls += 1
        return self.calls != getattr(self, "busy", 0)

    def prepare(self):
        if self.failure == "backup":
            raise RuntimeError()

    def configured(self):
        return self.override.read_text().split("image: ")[1].splitlines()[0]

    def image(self, tag):
        return "id-" + tag

    def current(self):
        return self.image(self.live)

    def start(self):
        self.live = self.configured()
        self.starts.append(self.live)
        if self.failure == "both" or (self.failure == "start" and self.live == NEW):
            raise RuntimeError()

    def check(self, version):
        if self.failure == "health" and self.live == NEW:
            raise OSError()


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = Fake(self.root)
        self.record = self.root / "job"
        p = patch.object(r.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def go(self):
        return r.deploy(self.app, self.record, "0.8.8", NEW, "0.9.0", "id-"+NEW, 3)

    def test_success(self):
        self.assertEqual(self.go(), "READY")
        self.assertEqual(self.app.starts, [NEW])
        self.assertEqual((self.record/"previous.yaml").read_bytes(), self.app.original)

    def test_wrong_image(self):
        self.app.live = NEW
        with self.assertRaises(RuntimeError):
            self.go()
        self.assertFalse(self.app.starts)

    def test_failed_start(self):
        self.app.failure = "start"
        self.assertEqual(self.go(), "ROLLED_BACK")
        self.assertEqual(self.app.starts, [NEW, OLD])
        self.assertEqual(self.app.override.read_bytes(), self.app.original)

    def test_failed_recovery(self):
        self.app.failure = "both"
        with self.assertRaises(RuntimeError):
            self.go()
        self.assertEqual(json.loads((self.record/"result.json").read_text())["status"],
                         "RECOVERY_FAILED")

    def test_busy_before(self):
        self.app.busy = 1
        with self.assertRaises(RuntimeError):
            self.go()
        self.assertFalse(self.app.starts)

    def test_busy_late(self):
        self.app.busy = 3
        self.assertEqual(self.go(), "CANCELLED")
        self.assertFalse(self.app.starts)
        self.assertEqual(self.app.override.read_bytes(), self.app.original)

    def test_backup_failed(self):
        self.app.failure = "backup"
        with self.assertRaises(RuntimeError):
            self.go()
        self.assertFalse(self.app.starts)

    def test_http_failure(self):
        app = self.app
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if app.live == NEW:
                    self.send_error(503)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(dict(id="detarkende.ncore", version="0.8.8",
                                                 catalogs=[{}]*5)).encode())

        with HTTPServer(("127.0.0.1", 0), Handler) as http:
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                app.check = lambda version: r.probe("http://127.0.0.1:%d" % http.server_port, version)
                self.assertEqual(self.go(), "ROLLED_BACK")
                self.assertEqual(app.starts, [NEW, OLD])
                app.check("0.8.8")
            finally:
                http.shutdown()
                thread.join()
