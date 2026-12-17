# Felügyelt képcsere

A release.py a mediauser felhasználó által indított, helyben már felépített nCore-képek cseréjéhez készült. A régi telepítőkkel és a kézi Docker-parancsokkal végzett frissítéseket nem figyeli. Az éles verziót a paraméter nélkül indított program a Compose-beállításból olvassa ki.

## Használat

A frissítéshez külön, előzetesen tesztelt képcímke, a helyi kép teljes sha256 azonosítója és a manifestben szereplő két verzió kell. A korábbi képcímkét ne használd fel újra. A program kizárólag akkor használható, ha mindkét kiadás képes ugyanazokat az adatokat olvasni és írni. Visszafordíthatatlan séma- vagy adatváltozás esetén külön migrációs terv szükséges.

A ~/.local/share/stremio-release-090 könyvtárban a python3 -B -m unittest parancs futtatja a gyors próbákat. A kiadási parancs mintája a helyőrzők cseréjével

```sh
cd ~/.local/share/stremio-release-090
bash deploy-guarded.sh --compatible-data OLD_VERSION NEW_VERSION NEW_TAG NEW_IMAGE_ID
journalctl -u stremio-guarded-release -n 20
```

Az egyszeri systemd-feladat a termináltól független. Az indítás még nem igazolja a frissítés sikerét. A frissítő a felhasználói mentési programot hívja, majd a compose.limiter.yaml képsorát cseréli. A többi fájlt a projekt .env fájlja határozza meg, a DNS-felülírással együtt. Az első kiadási ellenőrzés és a képcsere előtt is vizsgálja az aktív lejátszásokat. A váltás idején rövid kiesés lehet.

## Napló

A /root/.local/state/stremio-releases könyvtárban minden váltás saját previous.yaml és result.json fájlt kap.

- READY esetén az új kép és a kiszolgáló ellenőrzése sikerült.
- CANCELLED esetén a frissítő visszatette a konfigurációt a szolgáltatás cseréje előtt.
- ROLLED_BACK esetén az új kiadás megbukott, a korábbi kép ismét működik.
- RECOVERY_FAILED esetén kézi ellenőrzés kell. Ne töröld a korábbi képet és a mentést.
- PREPARED vagy SWITCHING állapotban maradt, megszakadt műveletnél ellenőrizd az aktuális konténer képazonosítóját és a Compose-fájlt az eltárolt értékekhez képest.

A siker feltétele két egymást követő megfelelő képazonosító, HTTP és HTTPS manifest, legalább öt katalógus és elérhető lejátszásvezérlő. A teszt nem kér videót. Az alkalmazás adatbázisát nem írja felül a mentésből. A folyamat kényszerleállítása vagy áramkimaradás után nincs automatikus folytatás.

## Elkülönített Docker-próba

A docker_trial.py meglévő 0.8.8 és 0.8.7 képeket használ külön Compose-projektben. A teszt az alkalmazás helyett helyi HTTP-próbakiszolgálót indít, külső hálózat, publikált portok és éles kötetek nélkül. A szándékos 503 válasz tesztadat, nem az előző kiadás hibája. A teszt a végén ellenőrzi az eredeti kép és a konfiguráció visszatérését és az éles konténer azonosítóját.
