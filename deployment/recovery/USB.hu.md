# Külső HDD visszacsatlakoztatása

A 99-stremio-disk.rules a megadott partíció megjelenésekor a meglévő fstab csatolási egységet kéri a systemd-től. A 90-stremio-check.conf kötelező előfeltételként kapcsolja hozzá a stremio-disk-check.service szolgáltatást. A csatolás előtt a disk_gate.py ellenőrzi a kötet UUID-jét, a partíció azonosítóját, a lemez WWN-jét és az exFAT típust. A géphez tartozó azonosítókat ne publikáld.

Csak leválasztott köteten fut az fsck.exfat -n. Sikeres vizsgálat után a /run/stremio-disk-checked fájlba kerül a lemez aktuális kernelazonosítója és az időpont. Új csatlakozáskor a korábbi igazolás érvénytelen. A kizárólag olvasó próba nem törli a szabálytalan lecsatolás jelzését. A sikeresen ellenőrzött csatoláskor ezt az egy ismert üzenetet a felügyelet elfogadja. További I/O hiba esetén tiltja a saját indítási kísérletét.

A felhasználói időzítő két jó ellenőrzés után próbálja indítani a Dockert vagy a konténert, ha a korábbi működés és a kiesés igazolt. Előzetesen leállított szolgáltatást nem szándékozik indítani. Karbantartás előtt állítsd le az időzítőt. A lemezt mindig szabályosan válaszd le, az ellenőrzés az elveszett írásokat nem állítja helyre.

A telepítés után vizsgálható a systemctl status stremio-disk-check.service és a journalctl -u stremio-disk-check.service -b napló. A felügyeleti állapotot a ~/.local/state/stremio-recovery/status.json mutatja.

## Telepítés meglévő felügyelet mellé

A példák egyetlen, az fstab fájlban UUID alapján beállított exFAT partícióra vonatkoznak. Az exfatprogs és az udev szükséges. Privát másolatban állítsd be a tényleges WWN, PARTUUID, UUID és csatolási útvonal értékeket a Python-fájlokban, az udev-szabályban és mindkét systemd-fájlban. Az egységneveket a systemd-escape --path --suffix=mount és --suffix=device kapcsolóival képezd. A Docker indulása függjön a megfelelő csatolástól.

Mentés után frissítsd a felhasználó ~/.local/share/stremio-recovery/recovery.py fájlját. Az alábbi példa első telepítésre készült, a testreszabott, ellenőrzött fájlok könyvtárából. A példabeli mount egység nevét a célkönyvtárban is cseréld ki.

    python3 -B -m unittest
    udevadm verify 99-stremio-disk.rules
    sudo install -Dm644 disk_gate.py /usr/local/lib/stremio-disk-gate/check.py
    sudo install -m644 stremio-disk-check.service /etc/systemd/system/
    sudo install -Dm644 90-stremio-check.conf /etc/systemd/system/media-mediauser-MEDIA.mount.d/90-stremio-check.conf
    sudo install -m644 99-stremio-disk.rules /etc/udev/rules.d/
    sudo systemctl daemon-reload
    sudo systemd-analyze verify stremio-disk-check.service media-mediauser-MEDIA.mount
    sudo udevadm control --reload-rules

A szabály a következő eszközmegjelenéskor lép működésbe. A már csatolt lemezen nem indul vizsgálat. Visszaállításhoz karbantartási időben távolítsd el a fenti négy telepített fájlt, töltsd újra a systemd és az udev beállításait, majd állítsd vissza a felügyelet mentett változatát.
