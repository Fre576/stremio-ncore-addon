"""Run the real recovery entry point against isolated simulated OS boundaries."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
import recovery as r


class Faults(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(contextlib.ExitStack())
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.mount = root / "mnt"
        (self.mount / "stremio-ncore/downloads").mkdir(parents=True)
        self.device = root / "disk"
        self.device.touch()
        self.status = root / "status.json"
        self.up = True
        self.actions = []
        self.daemon = "active"
        self.net = "ok"
        self.kernel = ""
        self.opts = "rw"
        self.mounted = True
        self.uuid = r.UUID
        self.boot = root/"boot"
        self.boot.write_text("test")
        self.uptime = root/"uptime"
        self.uptime.write_text("100.0 0")
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(handler):
                handler.send_response(200 if self.up else 503)
                handler.end_headers()
                handler.wfile.write(b'{"id":"detarkende.ncore"}')

        server = stack.enter_context(HTTPServer(("127.0.0.1", 0), Handler))
        thread = Thread(target=server.serve_forever, kwargs=dict(poll_interval=0.01), daemon=True)
        thread.start()
        stack.callback(thread.join)
        stack.callback(server.shutdown)
        opener = r.urllib.request.build_opener(r.urllib.request.ProxyHandler({}))
        class Local:
            def open(inner, url, timeout):
                return opener.open(f"http://127.0.0.1:{server.server_port}/manifest.json", timeout=timeout)

        def fake_path(name, *args):
            return {"/dev/disk/by-uuid":self.device, "/proc/uptime":self.uptime,
                    "/proc/sys/kernel/random/boot_id":self.boot}[name]
        stack.enter_context(patch.multiple(r, ROOT=self.mount, STATE=self.status,
                                           Path=fake_path, run=self.run_cmd))
        stack.enter_context(patch.object(Path, "is_mount", lambda path:self.mounted))
        stack.enter_context(patch.object(r.os.path, "samefile", lambda a,b: a == "/dev/test"))
        stack.enter_context(patch.object(r.urllib.request, "build_opener", return_value=Local()))
        stack.enter_context(patch("sys.argv", ["recovery.py", "--apply"]))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.tick()
        self.assertTrue(self.state["armed"])

    def run_cmd(self, *args, **kwargs):
        if args[0] == "sudo":
            self.actions.append(args[2:])
            self.daemon = "active"
            self.up = not (getattr(self, "manual_stop", False) and args[2:] == tuple(r.ACTIONS["docker"]))
            return ""
        if args[0] == "ip" and self.net == "lost":
            raise RuntimeError("no route")
        return {"findmnt":f"{self.uuid} exfat {self.opts} /dev/test",
                "ip":f"dev {r.NIC} src {r.HOST}" if self.net != "wifi" else "dev wlo1",
                "dig":"" if self.net == "dns" else "192.0.2.1",
                "systemctl":self.daemon, "journalctl":self.kernel}[args[0]]

    def tick(self, times=1):
        for _ in range(times):
            r.main()
            self.state = json.loads(self.status.read_text())

    def test_checked_disk_stopped_addon(self):
        self.manual_stop = True
        self.daemon = "inactive"
        self.up = False
        self.kernel = "exFAT-fs (sda2): Volume was not properly unmounted. Some data may be corrupt. Please run fsck."
        with patch.object(r, "checkpoint", return_value=self.state["time"] - 1), patch.object(r.time, "sleep"):
            self.tick()
            self.kernel = ""
            self.tick(2)
        self.assertEqual(self.actions, [tuple(r.ACTIONS[k]) for k in ("docker", "addon")])
        self.assertTrue(self.state["up"])

    def test_journal_precision(self):
        with patch.object(r, "run", return_value="") as journal:
            r.errors_since(1797518012.89911)
            self.assertIn("--since=@1797518012.899110", journal.call_args.args)

    def test_disconnect_and_mount(self):
        self.device.unlink()
        self.daemon = "inactive"
        self.up = False
        self.tick()
        self.assertEqual(self.state["disk"], "missing")
        self.device.touch()
        self.mounted = False
        self.tick(2)
        self.assertEqual(self.state["disk"], "unmounted")
        self.mounted = True
        self.tick()
        self.assertFalse(self.actions)
        self.tick(3)
        self.assertEqual(self.actions, [tuple(r.ACTIONS["docker"])])
        self.assertTrue(self.state["up"])

    def test_io_error_across_reboot(self):
        self.kernel = "Buffer I/O error on dev sda2, lost async page write"
        self.up = False
        self.device.unlink()
        self.tick()
        self.device.touch()
        self.boot.write_text("second")
        self.kernel = ""
        self.tick(3)
        self.assertTrue(self.state["blocked"])
        self.assertFalse(self.actions)

    def test_foreign_volume(self):
        self.uuid = "0000-0000"
        self.up = False
        self.tick(3)
        self.assertTrue(self.state["blocked"])
        self.assertFalse(self.actions)

    def test_readonly(self):
        self.opts = "ro"
        self.up = False
        self.tick(3)
        self.assertTrue(self.state["blocked"])
        self.assertFalse(self.actions)

    def test_network_sequence(self):
        self.up = False
        for net, reason in [("lost","unreachable"), ("wifi","route"), ("dns","dns")]:
            self.net = net
            self.tick(2)
            self.assertEqual(self.state["net"], reason)
            self.assertFalse(self.actions)
        self.net = "ok"
        self.tick(4)
        self.assertEqual(self.actions, [tuple(r.ACTIONS["addon"])])
        self.assertTrue(self.state["up"])

    def test_stopped_before_disconnect(self):
        self.up = False
        self.tick()
        self.mounted = False
        self.tick()
        self.mounted = True
        self.tick(3)
        self.assertFalse(self.actions)
