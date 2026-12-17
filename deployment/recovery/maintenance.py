"""Local backups and read-only SMART monitoring for the mediauser server."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time

HOME = Path.home()
SETUP = HOME / "stremio-ncore-setup"
STATE = HOME / ".local/state/stremio-maintenance"
BACKUPS = HOME / ".local/state/stremio-backups/daily"
DB = "ncore/data/config/sna.db"
ADDON = ".local/share/sajat-stremio-addon/"
UNITS = ".config/systemd/user/"
FIXED = ("ncore/.env", "ncore/ncore.env", "ncore/compose.yaml",
         *(ADDON + name for name in ("index.js", "videos.js", "package.json", "package-lock.json")),
         UNITS + "sajat-stremio-addon.service", UNITS + "stremio-recovery.service",
         UNITS + "stremio-recovery.timer", ".local/share/stremio-recovery/recovery.py")


def report(name, data):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    data["time"] = int(time.time())
    text = json.dumps(data, ensure_ascii=False, sort_keys=True)
    tmp = STATE / (name + ".tmp")
    tmp.write_text(text + "\n", encoding="utf8")
    tmp.replace(STATE / (name + ".json"))
    print(text)


def regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Hiányzó vagy hivatkozott fájl")
    return path


def digest(path):
    return hashlib.sha256(regular(path).read_bytes()).hexdigest()


def readonly(path):
    return sqlite3.connect(regular(path).resolve().as_uri() + "?mode=ro", uri=True)


def check_db(path):
    with closing(readonly(path)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Sérült adatbázis")
        if not db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]:
            raise ValueError("Üres adatbázis")


def verify(folder):
    if folder.is_symlink():
        raise ValueError("Érvénytelen mentési útvonal")
    manifest = json.loads(regular(folder / "sha256.json").read_text())
    if not isinstance(manifest, dict) or not set((*FIXED, DB)) <= manifest.keys():
        raise ValueError("Hiányos mentés")
    for name, expected in manifest.items():
        if name not in (*FIXED, DB) and not re.fullmatch(r"ncore/compose\.[\w.-]+\.yaml", name):
            raise ValueError("Ismeretlen fájlnév")
        path = folder / name
        if not path.resolve().is_relative_to(folder.resolve()) or digest(path) != expected:
            raise ValueError("Hibás ellenőrzőösszeg")
    check_db(folder / DB)
    return manifest


def restore(folder, target):
    manifest = verify(folder)
    target.mkdir(mode=0o700, parents=False, exist_ok=False)
    for name in (*manifest, "sha256.json"):
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(folder / name, dest)
        dest.chmod(0o600)
    if verify(target) != manifest:
        raise ValueError("Hibás visszaállítás")


def snapshot():
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    if shutil.disk_usage(BACKUPS).free < 1024**3:
        raise RuntimeError("Kevés szabad hely")
    files = {name: HOME / name if not name.startswith("ncore/") else SETUP / name[6:]
             for name in FIXED}
    for path in SETUP.glob("compose.*.yaml"):
        files["ncore/" + path.name] = path
    env = regular(SETUP / ".env").read_text().splitlines()
    active = next(line.split("=", 1)[1] for line in env if line.startswith("COMPOSE_FILE="))
    if any("ncore/" + name not in files for name in active.split(":")):
        raise ValueError("Hiányzó Compose fájl")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with tempfile.TemporaryDirectory(dir=BACKUPS) as work:
        root = Path(work) / "snapshot"
        for name, src in files.items():
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(regular(src), dest)
            dest.chmod(0o600)
        (root / DB).parent.mkdir(parents=True)
        with closing(readonly(SETUP / "data/config/sna.db")) as source:
            with closing(sqlite3.connect(root / DB)) as destdb:
                source.backup(destdb)
        (root / DB).chmod(0o600)
        manifest = {n: digest(root / n) for n in (*files, DB)}
        if any(digest(src) != manifest[n] for n, src in files.items()):
            raise RuntimeError("Mentés közben módosult a konfiguráció")
        (root / "sha256.json").write_text(json.dumps(manifest, sort_keys=True))
        restore(root, Path(work) / "trial")
        previous = sorted(BACKUPS.glob("20*T*Z"))
        if previous:
            try:
                if verify(previous[-1]) == manifest:
                    return previous[-1]
            except (ValueError, OSError, sqlite3.Error):
                pass
        root.rename(BACKUPS / stamp)
    return BACKUPS / stamp


def udisks(*args):
    return subprocess.run(["udisksctl", "info", *args], env=dict(os.environ, LC_ALL="C"),
                          text=True, capture_output=True, timeout=10, check=True).stdout


def smart(text, now):
    fields = dict(re.findall(r"^\s*(Smart\w+):\s+(\S+)", text, re.M))
    if fields.get("SmartEnabled") != "true" or fields.get("SmartFailing") not in ("true", "false"):
        raise ValueError("Nincs SMART adat")
    age = int(now) - int(fields["SmartUpdated"])
    temp = float(fields["SmartTemperature"]) - 273.15
    bad = int(fields["SmartNumBadSectors"])
    failing = int(fields["SmartNumAttributesFailing"])
    if not 0 <= age <= 3600 or not -20 <= temp <= 100 or min(bad, failing) < 0:
        raise ValueError("Elavult vagy hiányos SMART adat")
    alert = fields["SmartFailing"] == "true" or bad > 0 or failing > 0 or temp >= 55
    return dict(result="Figyelmeztetés" if alert else "Rendben", temp_c=round(temp, 1),
                bad_sectors=bad, failing_attributes=failing, age_seconds=age,
                drive_failing=fields["SmartFailing"] == "true",
                hours=int(fields["SmartPowerOnSeconds"]) // 3600)


def monitor():
    dev = Path("/dev/disk/by-uuid/ABCD-1234").resolve(strict=True)
    drive = re.search(r"Drive:\s+'/org/freedesktop/UDisks2/(drives/[\w]+)'",
                      udisks("-b", str(dev)))
    if not drive:
        raise ValueError("Nincs meghajtó")
    return smart(udisks("-p", drive.group(1)), time.time())


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["backup", "smart", "restore"])
    parser.add_argument("paths", nargs="*", type=Path)
    args = parser.parse_args()
    if args.task == "restore":
        if len(args.paths) != 2:
            parser.error("restore MENTÉS ÚJ_KÖNYVTÁR")
        restore(*args.paths)
        print("Visszaállítás ellenőrizve")
        return
    try:
        if args.task == "backup":
            path = snapshot()
            data = dict(result="Visszaállítás ellenőrizve", snapshot=path.name,
                        files=len(verify(path)))
        else:
            data = monitor()
    except Exception as exc:
        report(args.task, dict(result="Sikertelen ellenőrzés", error=type(exc).__name__))
        raise SystemExit(1)
    report(args.task, data)


if __name__ == "__main__":
    main()
