import json
import tempfile
from pathlib import Path
import unittest
from status import summary


class StatusTests(unittest.TestCase):
    def test_missing(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(3, sum("nincs" in x for x in summary(Path(d))))

    def test_stale_and_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"stremio-recovery").mkdir()
            (root/"stremio-maintenance").mkdir()
            (root/"stremio-recovery/status.json").write_text(json.dumps(dict(
                time=9999, result="addon", net="dns", disk="ok", blocked=True)))
            (root/"stremio-maintenance/smart.json").write_text(json.dumps(dict(
                time=9500, age_seconds=3200)))
            text = " ".join(summary(root, 10000))
            for expected in ["DNS-hiba", "tiltva", "nincs friss SMART"]:
                self.assertIn(expected, text)
