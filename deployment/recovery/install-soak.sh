#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
app=$HOME/.local/share/stremio-soak-090
units=$HOME/.config/systemd/user
live=$HOME/.local/share/stremio-recovery/recovery.py
name=stremio-soak-090
test ! -e "$app"
test ! -e "$HOME/.local/state/$name"
test ! -e "$units/$name.service"
test ! -e "$units/$name.timer"
cmp "$live" recovery.py
python3 -B -m unittest -q
systemd-analyze --user verify "$name.service" "$name.timer"
systemctl --user start stremio-backup.service
mkdir "$app"
install -m 600 "$live" "$app/recovery.previous"
install -m 600 soak.py "$app/"
install -m 600 "$name.service" "$name.timer" "$units/"
systemctl --user daemon-reload
rollback(){
    systemctl --user disable --now "$name.timer" || true
    install -m 600 "$app/recovery.previous" "$live.tmp"
    mv -f "$live.tmp" "$live"
    systemctl --user start stremio-recovery.service
}
trap rollback ERR
install -m 600 recovery.py "$live.tmp"
mv -f "$live.tmp" "$live"
systemctl --user start stremio-recovery.service
python3 -B -c 'import time,soak; data=soak.collect(time.time()); print(data); exit(bool(data[1]))'
systemctl --user enable --now "$name.timer"
systemctl --user is-active "$name.timer" stremio-recovery.timer
trap - ERR
systemctl --user list-timers "$name.timer" --no-pager
date -Is
