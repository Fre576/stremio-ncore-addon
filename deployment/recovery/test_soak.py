import sqlite3
import unittest
from unittest.mock import patch
import soak as s


class SoakTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.start = s.init(self.db, 1700000000)
        self.sample = (dict.fromkeys(s.TARGETS, 12), [], 43)
        self.end = self.start + s.DURATION

    def add(self, seconds, boot="a", errors=None):
        timing, _, temp = self.sample
        s.save(self.db, self.start, self.start+seconds, (timing, errors or [], temp), boot)

    def test_full_period(self):
        for i in range(0, s.DURATION, 60):
            self.add(i)
        self.assertEqual(s.report(self.db,self.start,self.end-1)["status"], "FOLYAMATBAN")
        self.add(s.DURATION)
        final = s.report(self.db,self.start,self.end)
        self.assertEqual(final["samples"], 4320)
        self.assertEqual(final["status"], "SIKERES")

    def test_gap_restart_duplicate(self):
        self.add(0)
        self.add(12)
        self.add(120, "b", ["https"])
        self.assertEqual(s.init(self.db, self.start+120), self.start)
        result = s.report(self.db,self.start,self.start+130)
        self.assertEqual((result["samples"],result["missing"],result["boots"]), (2,1,2))
        self.assertEqual(result["errors"], {"https":1})
        self.assertEqual(s.report(self.db,self.start,self.end)["status"], "ELLENŐRIZENDŐ")

    def test_no_external_redirect(self):
        self.assertIsNone(s.NoRedirect().redirect_request(None, None, 301, "", {}, "https://example.org"))

    def test_failed_manifest(self):
        with patch.object(s.urllib.request, "build_opener", side_effect=TimeoutError()):
            self.assertEqual(s.probe(s.TARGETS["ncore"]), -1)
