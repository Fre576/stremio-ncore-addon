"""0.9.0 pilot for the mediauser laptop. No secrets, no stops, no filesystem repair."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time
import urllib.request

ROOT = Path("/media/mediauser/MEDIA")
UUID = "ABCD-1234"
HOST = "192.0.2.10"
NIC = "eth0"
STATE = Path.home() / ".local/state/stremio-recovery/status.json"
ACTIONS = {
    "docker": ["/usr/bin/systemctl", "start", "docker.service"],
    "addon": ["/usr/bin/docker", "start", "stremio-ncore-addon"],
}


def run(*args, timeout=6):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                            env=dict(os.environ, LC_ALL="C"))
    if result.returncode:
        raise RuntimeError(args[0])
    return result.stdout.strip()


def storage():
    if not Path("/dev/disk/by-uuid", UUID).exists():
        return "missing"
    if not ROOT.is_mount():
        return "unmounted"
    fields = run("findmnt", "-rn", "-M", str(ROOT), "-o", "UUID,FSTYPE,OPTIONS,SOURCE").split()
    if len(fields) != 4 or fields[:2] != [UUID, "exfat"] or "rw" not in fields[2].split(","):
        return "unsafe"
    if not os.path.samefile(fields[3], "/dev/disk/by-uuid/" + UUID):
        return "unsafe"
    if not (ROOT / "stremio-ncore/downloads").is_dir():
        return "unsafe"
    return "ok"


def network():
    routes = run("ip", "-4", "route", "get", "192.0.2.1").split()
    if not all(token in routes for token in [NIC, HOST]):
        return "route"
    if not re.search(r"(?m)^\d+\.\d+\.\d+\.\d+$", run("dig", "+short", "+tries=1", "+time=2", "@192.0.2.1",
               "local-ip.medicmobile.org", "A")):
        return "dns"
    return "ok"


def healthy():
    try:
        req = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with req.open("http://" + HOST + ":3000/manifest.json", timeout=4) as resp:
            return json.loads(resp.read(262144)).get("id") == "detarkende.ncore"
    except (OSError, ValueError, AttributeError):
        return False


def errors_since(start, checked=False):
    logs = run("journalctl", "-k", "-b", "--since=@" + f"{start:.6f}",
               "--no-pager", "-o", "cat")
    if checked:
        # A read-only check leaves the exFAT dirty flag set on this USB disk.
        logs = "\n".join(line for line in logs.splitlines() if not re.fullmatch(
            r"exFAT-fs \(sd[a-z]+[0-9]+\): Volume was not properly unmounted\. "
            r"Some data may be corrupt\. Please run fsck\.", line))
    return bool(re.search(r"I/O error|lost async page write|medium error|"
                          r"exFAT-fs.*(?:not properly unmounted|corrupt|error)", logs, re.I))


def checkpoint():
    try:
        stamp = Path("/run/stremio-disk-checked")
        stat = stamp.stat()
        if stat.st_uid or stat.st_mode & 0o022 or stamp.is_symlink():
            return None
        seq, when = stamp.read_text().split()
        dev = Path("/dev/disk/by-uuid", UUID).resolve(strict=True)
        block = Path("/sys/class/block", dev.name).resolve(strict=True)
        if int(seq) == int((block.parent / "diskseq").read_text()):
            return float(when)
    except (OSError, ValueError, KeyError):
        pass
    return None


def inspect(previous, now):
    disk = storage()
    try:
        net = network()
    except (RuntimeError, subprocess.TimeoutExpired):
        net = "unreachable"
    daemon = run("systemctl", "show", "docker", "-p", "ActiveState", "--value")
    since = previous.get("time", now - float(Path("/proc/uptime").read_text().split()[0]))
    stamp = checkpoint() if disk == "ok" else None
    fresh = bool(stamp and previous.get("checked", 0) < stamp <= now)
    fault = errors_since(stamp, True) if fresh else errors_since(since)
    return dict(disk=disk, net=net, daemon=daemon, up=healthy(), fault=fault,
                checked=stamp if fresh else previous.get("checked", 0))


def decide(prev, obs, now):
    if obs.get("checked", 0) > prev.get("checked", 0) and obs["disk"] == "ok":
        prev = dict(prev, blocked=False, ready=0,
                    pending=prev.get("pending", False) or prev.get("up", False))
    s = dict(obs, time=now, ready=0, pending=prev.get("pending", False),
             tried=prev.get("tried", 0), blocked=prev.get("blocked", False) or obs["fault"])
    if obs["up"] and obs["daemon"] == "active" and obs["disk"] == "ok":
        s.update(pending=False, armed=True)
    else:
        s["armed"] = prev.get("armed", False)
    if obs["disk"] == "unsafe":
        s["blocked"] = True
    if obs["disk"] != "ok" or obs["net"] != "ok":
        if s["armed"] and (prev.get("up") or prev.get("pending")):
            s["pending"] = True
        return s, "várakozás"
    if obs["up"]:
        return s, "működik, automatikus indítás tiltva" if s["blocked"] else "működik"
    if s["blocked"]:
        return s, "lemezellenőrzés szükséges"
    if not s["pending"]:
        return s, "nincs igazolt kiesés"
    if obs["daemon"] not in ("active", "inactive", "failed"):
        return s, "átmeneti állapot"
    s["ready"] = prev.get("ready", 0) + 1
    if s["ready"] < 2 or now - s["tried"] < 600:
        return s, "kivárás"
    action = "addon" if obs["daemon"] == "active" else "docker"
    s.update(tried=now, pending=False, armed=False, ready=0)
    return s, action


def save(state):
    STATE.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False) + "\n")
    tmp.replace(STATE)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    prev = json.loads(STATE.read_text()) if STATE.exists() else {}
    if prev.get("boot") != boot:
        prev = {"blocked": prev.get("blocked", False), "armed": prev.get("armed", False),
                "pending": prev.get("pending", False) or prev.get("up", False)}
    now = time.time()
    state, action = decide(prev, inspect(prev, now), now)
    state.update(boot=boot, result=action)
    if args.apply:
        save(state)
        if action in ACTIONS and storage() == network() == "ok" and not healthy():
            if not errors_since(now):
                run("sudo", "-n", *ACTIONS[action], timeout=50)
                if action == "docker" and not healthy():
                    time.sleep(3)
                    if (not healthy() and storage() == network() == "ok"
                            and checkpoint() == state["checked"] and not errors_since(now)):
                        run("sudo", "-n", *ACTIONS["addon"], timeout=20)
    print(json.dumps(state, ensure_ascii=False))


if __name__ == "__main__":
    main()
