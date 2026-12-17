# A 0.9.0 stabilitási mérése

A laptopon a stremio-soak-090.timer minden perc elején egyszer futtatja a mérést. A tárolási hely a mediauser felhasználó ~/.local/state/stremio-soak-090 könyvtára. Az első mintától számított 72 óra végén a program elkészíti a summary.json összesítést, majd letiltja saját időzítőjét. A többi szolgáltatáshoz nem nyúl. A Windows-gép kikapcsolható.

A Windows-gépről a Meres.ps1 olvassa ki a szerver utolsó összesítését. A Linux gépen a python3 ~/.local/share/stremio-soak-090/soak.py ad friss kimutatást. A samples.db mérési napló az SSD-n marad. A fájl nem tartalmaz filmcímeket vagy hozzáférési kulcsokat.

## Értékelés

A siker feltétele 4320 külön percben hibamentes mintavétel és egyetlen rendszerindítás. A failed a hibás minták száma, a missing a kihagyott perceké. Egyetlen mintában több hiba is előfordulhat. Az errors hibakódonként összesít. A max_ms a leglassabb sikeres manifestválasz ideje ezredmásodpercben. A -1 azt jelzi, hogy még nem volt sikeres válasz.

A program az nCore HTTP és HTTPS manifestjét, a saját kiegészítő manifestjét, a vezetékes útvonalat, a Wi-Fi kikapcsolt állapotát és a háttérszolgáltatásokat ellenőrzi. Az előző felügyeleti, mentési és SMART-jelentésből a hibákat és az adatok frissességét is figyeli. A lekérdezések a szerverről indulnak. A tévés hálózati út, a lejátszás, a tekerés és a több kliens terhelése külön vizsgálatot igényel.

## Elkülönített hibapróbák

A python -B -m unittest test_faults test_soak a próbákat ideiglenes fájlokkal, helyi HTTP-kiszolgálóval és szimulált rendszerparancsokkal végzi. Az indítási kéréseket rögzíti, nem indít valódi Dockert. A 4320 időlépéses próba az összesítő logikáját ellenőrzi. A szimuláció során nem történt fizikai lemezleválasztás vagy éles hálózati kiesés.

A korábbi felügyelet másolata a laptopon a ~/.local/share/stremio-soak-090/recovery.previous fájlban marad. A mérés szükség esetén a systemctl --user disable --now stremio-soak-090.timer paranccsal állítható le. Korai leállításkor az eredmény nem tekinthető teljesnek.
