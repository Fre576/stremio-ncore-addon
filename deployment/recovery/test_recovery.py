import unittest
from unittest.mock import patch
import recovery as r


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.now = 2000
        self.state = {}
        self.step(up=True)

    def step(self, **kw):
        self.now += 30
        obs = dict(disk="ok", net="ok", daemon="active", up=False, fault=False)
        obs.update(kw)
        self.state, result = r.decide(self.state, obs, self.now)
        return result

    def test_disk_back(self):
        self.step(disk="missing", daemon="inactive")
        self.assertNotIn(self.step(daemon="inactive"), r.ACTIONS)
        self.assertEqual(self.step(daemon="inactive"), "docker")
        self.now += 700
        self.assertNotIn(self.step(daemon="inactive"), r.ACTIONS)

    def test_dns(self):
        self.step(net="dns")
        self.step()
        self.assertEqual(self.step(), "addon")

    def test_bad_disk(self):
        for disk in ("missing","unmounted","unsafe"):
            for _ in range(3):
                self.assertNotIn(self.step(disk=disk), r.ACTIONS)

    def test_io_error_latched(self):
        self.step(disk="missing", fault=True)
        for _ in range(4):
            self.assertNotIn(self.step(), r.ACTIONS)
        self.assertTrue(self.state["blocked"])

    def test_manual_stop(self):
        for _ in range(4):
            self.assertNotIn(self.step(daemon="inactive"), r.ACTIONS)

    def test_returns_alone(self):
        self.step(net="route")
        self.step(up=True)
        self.assertFalse(self.state["pending"])
        self.assertNotIn(self.step(), r.ACTIONS)

    def test_cooldown(self):
        self.step(net="dns")
        self.step()
        self.step()
        self.step(up=True)
        self.step(net="route")
        self.step()
        self.assertNotIn(self.step(), r.ACTIONS)

    def test_flapping(self):
        self.step(net="route")
        for _ in range(8):
            self.assertNotIn(self.step(), r.ACTIONS)
            self.step(net="route")

    def test_dns_timeout(self):
        with patch.object(r, "run", side_effect=["dev "+r.NIC+" src "+r.HOST, ";; timed out"]):
            self.assertEqual(r.network(), "dns")

    def test_kernel(self):
        for line in ["Buffer I/O error on dev sda2", "exFAT-fs (sda2): Volume was not properly unmounted"]:
            with patch.object(r, "run", return_value=line):
                self.assertTrue(r.errors_since(1))


if __name__ == "__main__":
    unittest.main()
