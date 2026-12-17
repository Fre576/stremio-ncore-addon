import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import sqlite3
import json
import maintenance as m


class TestBackup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        setup = home / "stremio-ncore-setup"
        patches = patch.multiple(m, HOME=home, SETUP=setup, BACKUPS=home/"backups")
        patches.start()
        self.addCleanup(patches.stop)
        for name in m.FIXED:
            path = setup/name[6:] if name.startswith("ncore/") else home/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("test")
        (setup/".env").write_text("COMPOSE_FILE=compose.yaml:compose.extra.yaml")
        (setup/"compose.extra.yaml").write_text("one")
        db = setup / "data/config/sna.db"
        db.parent.mkdir(parents=True)
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE sample (n INTEGER)")
        con.close()

    def test_roundtrip(self):
        path = m.snapshot()
        target = m.HOME / "restore"
        m.restore(path, target)
        self.assertEqual(m.verify(path), m.verify(target))
        self.assertEqual(path, m.snapshot())
        (m.SETUP/"compose.extra.yaml").write_text("two")
        self.assertNotEqual(path, m.snapshot())

    def test_refuse_overwrite(self):
        with self.assertRaises(FileExistsError):
            m.restore(m.snapshot(), m.SETUP)

    def test_corruption(self):
        path = m.snapshot()
        (path/"ncore/.env").write_text("bad")
        with self.assertRaises(ValueError):
            m.verify(path)
        self.assertNotEqual(path, m.snapshot())

    def test_missing(self):
        (m.SETUP/"compose.extra.yaml").unlink()
        with self.assertRaises(ValueError):
            m.snapshot()

    def test_invalid_database(self):
        (m.SETUP/"data/config/sna.db").write_text("not sqlite")
        with self.assertRaises(sqlite3.DatabaseError):
            m.snapshot()
        self.assertEqual([], list(m.BACKUPS.iterdir()))

    def test_traversal(self):
        path = m.snapshot()
        f = path/"sha256.json"
        data = json.loads(f.read_text())
        data["../outside"] = "unused"
        f.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            m.restore(path, m.HOME/"trial")


class TestSmart(unittest.TestCase):
    text = """SmartEnabled: true
SmartFailing: false
SmartUpdated: 10000
SmartNumBadSectors: 0
SmartNumAttributesFailing: 0
SmartPowerOnSeconds: 3600
SmartTemperature: 317.15"""

    def test_normal(self):
        self.assertEqual(m.smart(self.text, 10100)["temp_c"], 44)

    def test_alert(self):
        for text in [self.text.replace("317.15", "335"), self.text.replace("false", "true"),
                     self.text.replace("Sectors: 0", "Sectors: 1")]:
            self.assertEqual(m.smart(text, 10001)["result"], "Figyelmeztetés")

    def test_stale(self):
        with self.assertRaises(ValueError):
            m.smart(self.text, 15000)
