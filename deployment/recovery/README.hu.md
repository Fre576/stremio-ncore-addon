# 0.9.0 – Linux szerverfelügyelet (előzetes)

A csomag a 0.8.8-as telepítéshez készült. Az alkalmazás verzióját nem módosítja. A 72 órás mérés eredménye még nincs igazolva.

- [Mentés és SMART-figyelés](KARBANTARTAS.hu.md)
- [Ellenőrzött frissítés és visszaállítás](FRISSITES.hu.md)
- [USB-lemez ellenőrzése és visszacsatolása](USB.hu.md)
- [72 órás mérés](MERES.hu.md)

## Helyi beállítások

A forrásokban példaértékek szerepelnek. Telepítés előtt privát másolatban igazítsd a gépedhez a felhasználónevet (mediauser), a lemez helyét (/media/mediauser/MEDIA), az UUID-t (ABCD-1234), az Ethernet-interfészt (eth0), a gép és a DNS-kiszolgáló címét (192.0.2.10, 192.0.2.1), a HTTPS-gépnevet és a saját kiegészítő azonosítóját (org.example.videos). A release.py módosítása után ellenőrizd a kódot, majd a sha256sum release.py eredményével frissítsd a deploy-guarded.sh hash értékét.

A rendszerhez Python 3.11+, systemd felhasználói munkamenet, Docker Compose, NetworkManager, dig és UDisks szükséges. A felügyelet a meglévő telepítés két célzott indítási jogosultságát használja. A program ezeket nem adja meg automatikusan. Élesítés előtt futtasd ebben a könyvtárban a python3 -B -m unittest parancsot. A Windowsos lekérdezéshez használj már ellenőrzött SSH-profilt a Meres.ps1 -Server profilnev paranccsal.

A felhasználói systemd időzítő indulás után 15 másodperccel, majd a futások vége után 45 másodperccel ellenőriz. Az állapot a ~/.local/state/stremio-recovery/status.json fájlban olvasható. A napló a journalctl --user -u stremio-recovery.service paranccsal érhető el.

A döntés feltételei
- Az elvárt ABCD-1234 azonosítójú exFAT kötet írhatóan csatolt, a letöltési könyvtár megvan.
- Az Ethernet útvonala a 192.0.2.10 címet használja. A 192.0.2.1 DNS-kiszolgáló választ ad a local-ip.medicmobile.org névre.
- A felügyelet már látott működő nCore szolgáltatást és utána lemez- vagy hálózati kiesést. Két jó előfeltételű, de sikertelen manifest-próba után egy helyreállítást kezdeményez. A Docker indulása után ellenőrzött lemezen külön is elindíthatja a konténert. Két próbálkozás között legalább tíz perc telik el.
- A naplóban észlelt írási hiba vagy hibás kötet tartósan blokkolja az automatikus indítást. A tiltást az opcionális USB-ellenőrzés friss, sikeres vizsgálata feloldhatja, ha nincs újabb hiba. Enélkül kézi ellenőrzés kell. A program nem csatol lemezt, nem javít fájlokat, nem állít le szolgáltatást, nem vált Wi-Fi-re.
- A rövid, két mérés közötti kimaradás észrevétlen maradhat. A program nem tudja megkülönböztetni a karbantartást a vele egyidejű hálózati hibától. Karbantartás előtt állítsd le az időzítőt és várd meg a folyamatban lévő ellenőrzés végét.

## Üzemeltetés

A python3 -B -m unittest a szimulált teszteket futtatja. A python3 recovery.py csak megfigyel, állapotot nem ment. A bash install.sh UNIX_IDŐBÉLYEG első telepítésre készült. Az időbélyeg az adott indítás alatt ellenőrzött, tiszta állapot kezdete. A mentés a helyi SSD-n a ~/.local/state/stremio-backups alatt található, hitelesítési adatokat tartalmazhat, ne oszd meg.

A kiegészítés kikapcsolása és ellenőrzése

```sh
systemctl --user disable --now stremio-recovery.timer
systemctl --user is-active stremio-recovery.service
```

A kikapcsolás a korábbi szerverkonfigurációt érintetlenül hagyja.

## Ellenőrzés

A szabályos le- és visszacsatolási próbán a lemezvizsgálat sikerült. Az időbélyeg-kezelés javítása és a vizsgálat újraértékelése után a figyelő elindította a Dockert és az nCore-t. A fizikai USB-kihúzás és a tévés lejátszás nem volt része a próbának.
