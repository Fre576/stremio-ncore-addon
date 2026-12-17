# A 0.9.0 karbantartási modulja

A mediauser felhasználó szolgáltatásai a laptop helyi idejét követik. A rendszeres ellenőrzéshez nincs szükség rendszergazdai jelszóra.

## Állapot és ütemezés

```sh
python3 ~/.local/share/stremio-maintenance/status.py
systemctl --user list-timers 'stremio-*'
journalctl --user -u stremio-backup -u stremio-smart -n 30
```

A SMART-ellenőrzés 15 percenként olvassa a ABCD-1234 kötethez tartozó fizikai meghajtó UDisks adatait. Egy óránál régebbi mérést nem fogad el. A program figyelmeztet, ha az eszköz hibát jelez, hibás szektor vagy hibás attribútum jelenik meg, illetve a hőmérséklet eléri az 55 °C-ot. Ez a hőmérséklet helyi figyelmeztetési küszöb. Nincs automatikus leállítás vagy külső értesítés.

## Mentés és próba

A napi ellenőrzés 03:15-kor fut, kimaradás után a következő aktiváláskor pótolja. A mentés helye a belső SSD-n a ~/.local/state/stremio-backups/daily könyvtár. A mappanév UTC szerinti. Csak megváltozott tartalom vagy sérült előző mentés esetén keletkezik új példány. Nincs automatikus törlés. 1 GiB alatti szabad hely esetén a program hibát jelez.

A mentés a Compose-fájlokra, az alkalmazások konfigurációjára, a saját kiegészítő forrására, a helyreállító szolgáltatásra és az SQLite-adatbázisra terjed ki. A videók, a letöltések, a Docker-képek és a teljes operációs rendszer kimaradnak. A fájlok titkokat tartalmazhatnak. A helyi hozzáférés korlátozott, a másolat külön nincs titkosítva. Az SSD meghibásodása ellen külön adathordozó szükséges.

Kézi ellenőrzéshez a mediauser felhasználóval futtasd az alábbiakat. A próba célkönyvtárának még nem szabad léteznie.

```sh
systemctl --user start stremio-backup.service
base="$HOME/.local/state/stremio-backups/daily"
latest=$(find "$base" -mindepth 1 -maxdepth 1 -type d -name '20*T*Z' | sort | tail -1)
python3 ~/.local/share/stremio-maintenance/maintenance.py restore "$latest" "$HOME/stremio-proba-$(date +%s)"
```

A próba SHA-256 összehasonlítást és SQLite integritásvizsgálatot végez. Az éles adatokat nem módosítja. A mentésből újraindított teljes szerver ellenőrzése külön próba.

## Első telepítés

A recovery modul után a laptopon a bash install-maintenance.sh telepíti az időzítőket. A magyar jelentéshez az install -m 600 status.py ~/.local/share/stremio-maintenance/status.py parancs tartozik. A systemctl --user disable --now stremio-smart.timer stremio-backup.timer leállítja az ütemezést, a mentések megmaradnak.
