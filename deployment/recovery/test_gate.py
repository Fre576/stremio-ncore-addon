import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import disk_gate as gate
import recovery as r


class Gate(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.stamp = Path(folder)/"stamp"
        self.enterContext(patch.object(gate, "STAMP", self.stamp))
        self.enterContext(patch.object(gate.os.path, "ismount", return_value=False))
        self.dev = self.enterContext(patch.object(gate, "identify", return_value=("/dev/test", 17)))
        self.command = self.enterContext(patch.object(gate.subprocess, "run", return_value=Mock(returncode=1)))

    def test_check(self):
        gate.check()
        self.assertEqual(self.command.call_args.args[0], ["/usr/sbin/fsck.exfat","-n","/dev/test"])
        self.assertEqual(self.stamp.read_text().split()[0],"17")

    def test_busy(self):
        self.command.return_value.returncode = 0
        with self.assertRaises(RuntimeError):
            gate.check()
        self.assertEqual(self.command.call_count,1)

    def test_unplug(self):
        self.dev.side_effect = [("/dev/test",17),("/dev/test",18)]
        with self.assertRaises(RuntimeError):
            gate.check()
        self.assertFalse(self.stamp.exists())

    def test_corrupt(self):
        self.stamp.touch()
        self.command.side_effect = [Mock(returncode=1),subprocess.CalledProcessError(1,"fsck")]
        with self.assertRaises(subprocess.CalledProcessError):
            gate.check()
        self.assertFalse(self.stamp.exists())

    def test_resume(self):
        prev = dict(armed=True,up=True)
        obs = dict(disk="missing",daemon="inactive",net="ok",up=False,fault=True)
        prev,_ = r.decide(prev,obs,2000)
        self.assertTrue(prev["blocked"])
        obs.update(disk="ok",checked=2030,fault=False)
        prev,action = r.decide(prev,obs,2045)
        self.assertNotIn(action,r.ACTIONS)
        self.assertFalse(prev["blocked"])
        prev,action = r.decide(prev,obs,2090)
        self.assertEqual(action,"docker")

    def test_new_fault(self):
        obs = dict(disk="ok",daemon="inactive",net="ok",up=False,fault=True,checked=2010)
        prev,_ = r.decide(dict(up=True,armed=True),obs,2050)
        obs["fault"]=False
        prev,action = r.decide(prev,obs,2100)
        self.assertTrue(prev["blocked"])
        self.assertNotIn(action,r.ACTIONS)

    def test_dirty_message(self):
        warning="exFAT-fs (sda2): Volume was not properly unmounted. Some data may be corrupt. Please run fsck."
        with patch.object(r,"run",return_value=warning):
            self.assertTrue(r.errors_since(2000))
            self.assertFalse(r.errors_since(2000,True))
        with patch.object(r,"run",return_value=warning+"\nBuffer I/O error"):
            self.assertTrue(r.errors_since(2000,True))
