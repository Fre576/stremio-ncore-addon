#!/bin/bash
# First installation only. No replacement of existing installations.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
app=$HOME/.local/share/stremio-recovery
state=$HOME/.local/state/stremio-recovery
units=$HOME/.config/systemd/user
setup=$HOME/stremio-ncore-setup
test ! -e "$app" && test ! -e "$state" || exit 2
for ext in service timer; do test ! -e "$units/stremio-recovery.$ext"; done
python3 -B -m unittest
systemd-analyze --user verify stremio-recovery.service stremio-recovery.timer
backup=$HOME/.local/state/stremio-backups/$(date +%Y%m%d-%H%M%S)
mkdir -p "$backup" "$units"
(cd "$setup"; tar -cf "$backup/config.tar" .env compose*.yaml ncore.env; tar -df "$backup/config.tar")
echo "Backup: $backup"
# The timestamp must be supplied after verifying the offline check and remount.
python3 -B - "$1" <<'PY'
import sys, time
from pathlib import Path
import recovery as r
start = int(sys.argv[1])
now = time.time()
if not now - float(Path('/proc/uptime').read_text().split()[0]) < start < now:
    raise SystemExit('Invalid checkpoint')
obs = r.inspect({'time': start}, now)
obs.pop('checked', None)
if obs != dict(disk='ok',net='ok',daemon='active',up=True,fault=False):
    raise SystemExit(str(obs))
r.save(dict(time=start,boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()))
PY
mkdir "$app"
install -m 600 recovery.py "$app/"
install -m 600 stremio-recovery.{service,timer} "$units/"
systemctl --user daemon-reload
systemctl --user start stremio-recovery.service
cat "$state/status.json"
systemctl --user enable --now stremio-recovery.timer
systemctl --user is-active stremio-recovery.timer
