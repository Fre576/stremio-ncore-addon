"""Image-only releases for the mediauser server. Use deploy-guarded.sh for installation."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import urllib.request

NAME = "stremio-ncore-addon"
BASE = "192.0.2.10"
OWNER = Path("/home/mediauser")
SETUP = OWNER / "stremio-ncore-setup"
STATE = Path.home() / ".local/state/stremio-releases"
TAG = re.compile(r"stremio-ncore-addon:[A-Za-z0-9_][\w.-]{0,126}", re.ASCII)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)


def probe(base, version):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(base + "/manifest.json", timeout=4) as response:
        obj = json.loads(response.read(262144))
    require(obj["id"] == "detarkende.ncore" and obj["version"] == version
            and len(obj["catalogs"]) >= 5, "Hibás verzió vagy katalógus")


class Docker:
    def __init__(self, root=SETUP):
        self.root = root
        self.override = root / "compose.limiter.yaml"

    def run(self, *args):
        return subprocess.run(args, cwd=self.root, timeout=90, check=True,
                              capture_output=True, text=True).stdout.strip()

    def docker(self, *args):
        return self.run("/usr/bin/docker", *args)

    def image(self, tag):
        require(TAG.fullmatch(tag), "Ismeretlen képcímke")
        return self.docker("image", "inspect", "-f", "{{.Id}}", tag)

    def current(self):
        return self.docker("inspect", "-f", "{{.Image}}", NAME)

    def configured(self):
        return self.docker("compose", "config", "--images")

    def idle(self):
        js = """const r=await fetch('http://127.0.0.1:8080/playback-limiter',
        {signal:AbortSignal.timeout(3000)});if(!r.ok)throw Error();
        const s=(await r.json()).sessions;if(!Array.isArray(s))throw Error();
        console.log(s.length)"""
        return self.docker("exec", NAME, "node", "--input-type=module", "-e", js) == "0"

    def check(self, version):
        probe("http://" + BASE + ":3000", version)
        probe("https://192-0-2-10.local-ip.medicmobile.org:3443", version)
        self.idle()  # a valid limiter response is enough after startup

    def prepare(self):
        self.run("systemctl", "--user", "--machine=mediauser@.host", "start", "stremio-backup.service")
        state = json.loads((OWNER / ".local/state/stremio-recovery/status.json").read_text())
        require(0 <= time.time() - state["time"] < 180 and state["up"] and not state["blocked"]
                and state["net"] == state["disk"] == "ok", "A felügyelet nem jelez kész állapotot")

    def start(self):
        self.docker("compose", "up", "-d", "--no-deps", "--no-build",
                    "--pull", "never", NAME)


def wait_ready(server, image, version, attempts):
    consecutive = 0
    for attempt in range(attempts):
        try:
            require(server.current() == image, "Hibás kép")
            server.check(version)
            consecutive += 1
            if consecutive == 2:
                return
        except (RuntimeError, ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
            consecutive = 0
        if attempt + 1 < attempts:
            time.sleep(2)
    raise RuntimeError("Indulási ellenőrzés sikertelen")


def deploy(server, folder, version, tag, new_version, expected_id, attempts=25):
    old = server.configured()
    old_id = server.image(old)
    require(server.current() == old_id and server.image(tag) == expected_id
            and old_id != expected_id and old != tag, "Nem egyező vagy változatlan kép")
    require(version != new_version, "Azonos verzió")
    server.check(version)
    require(server.idle(), "Lejátszás folyamatban")
    server.prepare()
    original = server.override.read_bytes()
    pattern = rb"(?m)^([ \t]+image:[ \t]+)" + re.escape(old.encode()) + rb"([ \t]*\r?)$"
    changed, count = re.subn(pattern, lambda m: m[1]+tag.encode()+m[2], original)
    require(count == 1, "Nem egyértelmű Compose fájl")
    folder.mkdir(mode=0o700)
    write(folder / "previous.yaml", original)

    def record(status):
        write(folder / "result.json", json.dumps(dict(status=status, old=old,
              previous_id=old_id, previous_version=version, candidate=tag,
              candidate_id=expected_id, version=new_version)).encode())
        return status

    record("PREPARED")
    require(server.idle() and server.override.read_bytes() == original, "Közben változott az állapot")
    switched = False
    try:
        write(server.override, changed)
        require(server.configured() == tag and server.image(tag) == expected_id,
                "Hibás új konfiguráció")
        require(server.idle(), "Közben lejátszás indult")
        record("SWITCHING")
        switched = True
        server.start()
        wait_ready(server, expected_id, new_version, attempts)
        return record("READY")
    except BaseException:
        try:
            require(server.override.read_bytes() in (changed, original), "Külső módosítás")
            write(server.override, original)
            if not switched:
                return record("CANCELLED")
            require(server.configured() == old and server.image(old) == old_id,
                    "A korábbi kép eltér")
            server.start()
            wait_ready(server, old_id, version, attempts)
        except BaseException:
            record("RECOVERY_FAILED")
            raise
        return record("ROLLED_BACK")


def main():
    import fcntl
    import signal
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--compatible-data", action="store_true")
    parser.add_argument("--old-version")
    parser.add_argument("--version")
    parser.add_argument("--image")
    parser.add_argument("--id")
    args = parser.parse_args()
    server = Docker()
    if not args.apply:
        print(server.run("docker", "compose", "config", "--images"))
        return
    require(os.geteuid() == 0 and STATE.is_relative_to("/root"), "Rendszerszolgáltatás szükséges")
    require(args.compatible_data and args.old_version and args.version and args.image
            and re.fullmatch("sha256:[0-9a-f]{64}", args.id or ""), "Hiányos kiadási adatok")
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        status = deploy(server, STATE / str(time.time_ns()), args.old_version,
                        args.image, args.version, args.id)
        print(status)
        raise SystemExit(0 if status == "READY" else 2)


if __name__ == "__main__":
    main()
