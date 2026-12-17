"""Hungarian status summary. Read-only and independent of the media drive."""
import json
from pathlib import Path
import time

ROOT = Path.home() / ".local/state"


def summary(root=ROOT, now=None):
    now = time.time() if now is None else now
    lines = []
    for name, file, limit in (
        ("Kiszolgáló", "stremio-recovery/status.json", 180),
        ("Lemez", "stremio-maintenance/smart.json", 1200),
        ("Mentés", "stremio-maintenance/backup.json", 93600),
    ):
        try:
            data = json.loads((root / file).read_text(encoding="utf8"))
            age = int(now - data["time"])
            if not 0 <= age <= limit:
                lines.append(f"{name} – elavult mérés, ellenőrizd az időzítőt.")
                continue
            if "error" in data:
                lines.append(f"{name} – ellenőrzés sikertelen ({data['error']}).")
                continue
            if name == "Kiszolgáló":
                states = {"route": "hiányzó Ethernet-útvonal", "dns": "DNS-hiba",
                          "unreachable": "nincs hálózat", "missing": "hiányzó lemez",
                          "unmounted": "leválasztott lemez", "unsafe": "nem biztonságos kötet",
                          "ok": "rendben"}
                action = {"docker": "Docker-indítás kérése", "addon": "konténerindítás kérése"}
                result = action.get(data["result"], data["result"])
                lines.append(f"{name} – {result}. Hálózat {states[data['net']]}, "
                             f"csatolás {states[data['disk']]}.")
                if data["blocked"]:
                    lines.append("Automatikus indítás tiltva. Kézi lemezellenőrzés szükséges.")
            elif name == "Lemez":
                if not 0 <= age + data["age_seconds"] <= 3600:
                    lines.append("Lemez – nincs friss SMART-adat.")
                    continue
                lines.append(f"{name} – {data['result']}, {data['temp_c']} °C, "
                             f"{data['bad_sectors']} hibás szektor, {data['hours']} üzemóra.")
            else:
                lines.append(f"{name} – {data['result']}, {data['files']} fájl. "
                             f"Utolsó próba {age // 60} perce.")
        except (ValueError, KeyError, TypeError, OSError):
            lines.append(f"{name} – nincs értékelhető állapotadat.")
    return lines


if __name__ == "__main__":
    print(*summary(), sep="\n")
