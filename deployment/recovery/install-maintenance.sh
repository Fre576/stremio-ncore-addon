#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
app=$HOME/.local/share/stremio-maintenance
units=$HOME/.config/systemd/user
files=(stremio-{smart,backup}.{service,timer})
test ! -e "$app"
for unit in "${files[@]}"; do test ! -e "$units/$unit"; done
python3 -B -m unittest test_maintenance
systemd-analyze --user verify "${files[@]}"
mkdir "$app"
install -m 600 maintenance.py "$app/"
install -m 600 "${files[@]}" "$units/"
systemctl --user daemon-reload
systemctl --user start stremio-backup.service stremio-smart.service
cat "$HOME"/.local/state/stremio-maintenance/{backup,smart}.json
systemctl --user enable --now stremio-{backup,smart}.timer
systemctl --user list-timers stremio-backup.timer stremio-smart.timer --no-pager
