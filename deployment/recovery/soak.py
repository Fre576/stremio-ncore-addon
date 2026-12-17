"""72-hour, passive, local-only availability check. No video or account requests."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time
import urllib.request
from datetime import datetime
from contextlib import closing

STATE = Path.home() / ".local/state"
ROOT = STATE / "stremio-soak-090"
DURATION = 72 * 3600
TIMER = "stremio-soak-090.timer"
NIC = "eth0"
NCORE = "detarkende.ncore"
TARGETS = {
    "ncore": ("http://192.0.2.10:3000", NCORE),
    "https": ("https://192-0-2-10.local-ip.medicmobile.org:3443", NCORE),
    "sajat": ("http://192.0.2.10:7000", "org.example.videos"),
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def probe(target):
    url, expected = target
    start = time.monotonic()
    try:
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with client.open(url + "/manifest.json", timeout=5) as reply:
            data = json.loads(reply.read(262144))
        if (reply.status != 200 or data.get("id") != expected or
                not isinstance(data.get("catalogs"), list) or
                len(data["catalogs"]) < (5 if expected == NCORE else 1)):
            return -1
        return round((time.monotonic() - start) * 1000)
    except Exception:
        return -1


def command(*args):
    return subprocess.check_output(args, text=True, timeout=4, stderr=subprocess.DEVNULL)


def read_state(name, limit, now):
    doc = json.loads((STATE / (name + ".json")).read_text())
    if not 0 <= time.time() - doc["time"] <= limit or "error" in doc:
        raise ValueError(name)
    return doc


def collect(now):
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        timings = dict(zip(TARGETS, pool.map(probe, TARGETS.values())))
    errors.extend(k for k, v in timings.items() if v < 0)
    temperature = None
    try:
        health = read_state("stremio-recovery/status", 180, now)
        if health["blocked"] or health["fault"] or health["disk"] != "ok":
            errors.append("disk")
        if health["net"] != "ok":
            errors.append("dns_route")
        if not health["up"] or health["daemon"] != "active":
            errors.append("daemon")
    except Exception:
        errors.append("recovery_status")
    try:
        smart = read_state("stremio-maintenance/smart", 1200, now)
        if smart["result"] != "Rendben" or now - smart["time"] + smart["age_seconds"] > 3600:
            errors.append("smart")
        temperature = float(smart["temp_c"])
    except Exception:
        errors.append("smart_status")
    try:
        read_state("stremio-maintenance/backup", 93600, now)
    except Exception:
        errors.append("backup")
    try:
        routes = command("ip", "-4", "route", "show", "default").splitlines()
        if (not routes or not all("dev " + NIC + " " in line+" " for line in routes)
                or Path("/sys/class/net", NIC, "carrier").read_text().strip() != "1"
                or command("nmcli", "radio", "wifi").strip() != "disabled"):
            errors.append("ethernet")
    except Exception:
        errors.append("network_status")
    try:
        command("systemctl", "is-active", "docker.service").strip()
        for service in ("stremio-monitor", "stremio-control"):
            command("systemctl", "is-active", service)
    except Exception:
        errors.append("services")
    return timings, errors, temperature


def init(db, now):
    db.execute("CREATE TABLE IF NOT EXISTS job (id INTEGER PRIMARY KEY, start INTEGER)")
    db.execute("INSERT OR IGNORE INTO job VALUES(1,?)", (now,))
    db.execute("CREATE TABLE IF NOT EXISTS sample (slot INTEGER PRIMARY KEY, ts INTEGER,"
               " timings TEXT, errors TEXT, temp REAL, boot TEXT)")
    db.commit()
    return db.execute("SELECT start FROM job WHERE id=1").fetchone()[0]


def save(db, start, now, sample, boot):
    timings, errors, temp = sample
    if 0 <= now-start < DURATION:
        db.execute("INSERT OR IGNORE INTO sample VALUES(?,?,?,?,?,?)",
                   ((now-start)//60, now, json.dumps(timings), json.dumps(errors), temp, boot))
        db.commit()


def report(db, start, now):
    rows = db.execute("SELECT ts,timings,errors,temp,boot FROM sample ORDER BY slot").fetchall()
    complete = now >= start + DURATION
    expected = min(DURATION//60, max(0, (now-start)//60 + 1))
    failed = sum(bool(json.loads(row[2])) for row in rows)
    codes = {}
    for row in rows:
        for code in json.loads(row[2]):
            codes[code] = codes.get(code, 0) + 1
    boots = len({row[4] for row in rows})
    status = "FOLYAMATBAN"
    if complete:
        status = "SIKERES" if len(rows) == expected and not failed and boots == 1 else "ELLENŐRIZENDŐ"
    stamp = lambda t: datetime.fromtimestamp(t).astimezone().isoformat()
    return dict(status=status, start=stamp(start), end=stamp(start+DURATION),
                last=stamp(rows[-1][0]) if rows else None, samples=len(rows),
                failed=failed, missing=max(0, expected-len(rows)), errors=codes,
                boots=boots, max_temp_c=max((row[3] for row in rows if row[3] is not None), default=None),
                max_ms={k:max((json.loads(row[1])[k] for row in rows), default=None) for k in TARGETS})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tick", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = ROOT / "samples.db"
    if not args.tick and not path.exists():
        raise SystemExit("Nincs mérés")
    with closing(sqlite3.connect(path)) as db:
        now = int(time.time())
        start = init(db, now)
        if args.tick and now < start+DURATION:
            boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
            save(db, start, now, collect(now), boot)
        summary = report(db, start, now)
    text = json.dumps(summary, ensure_ascii=False)
    print(text, flush=True)
    if args.tick:
        tmp = ROOT / "summary.tmp"
        tmp.write_text(text + "\n")
        tmp.replace(ROOT / "summary.json")
        if now >= start+DURATION:
            command("systemctl", "--user", "disable", "--now", TIMER)


if __name__ == "__main__":
    main()
