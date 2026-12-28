# Naturasoft Leltár

Egyszerű asztali alkalmazás terméknyilvántartás betöltéséhez és vonalkódos leltározáshoz.

## Fő funkciók

- `.xls` formátumú Excel-nyilvántartás betöltése; a fájl első munkalapján a **Megnevezés**, **Készlet** és **Termékkód** oszlop szükséges.
- Az importált és a beszkennelt termékek külön listában jelennek meg.
- Vonalkód beolvasása vagy beírása Enterrel, illetve a **Hozzáadás** gombbal. A beolvasás előtt megadható pozitív mennyiség (tizedes érték is); sikeres beolvasás után a mező visszaáll 1-re. Az ismeretlen vonalkódokat a program nem rögzíti.
- Windows alatt eltérő hang jelzi a sikeres beolvasást, a másik termék után ismét beolvasott terméket és a sikertelen beolvasást. Más rendszereken a rendszer csengője ad jelzést, ha elérhető.
- A két lista és a megjelenítési beállítások újraindítás után is megmaradnak. Új Excel-fájl betöltése lecseréli az importált listát, a beszkennelt adatokat nem.
- Szűrés a nulla készletű és a termékkód nélküli tételekre, valamint az importált és beszkennelt mennyiségek eltéréseire.
- Készletösszesítő és jelzés a negatív, hiányzó vagy érvénytelen készletértékekről.
- Rendezés a táblázatok oszlopfejléceire kattintva.
- Táblázatcellák jobb gombbal kattintva vágólapra másolhatók.
- Beszkennelt terméken jobb gombbal kattintva megkereshető a hozzá tartozó tétel az importált listában.
- A felső **Fájl** menüben megnyitható a nyilvántartás, illetve XLS-fájlba exportálható a beszkennelt leltár vagy a készletmódosítás.
- A módosítási export csak a beszkennelt termékkódokat tartalmazza; az azonos kódú sorokat összesíti. A módosítás a beszkennelt mennyiség mínusz az importált készlet, a nem szkennelt termékek változatlanok. A mennyiségek a pontosság megőrzéséhez szöveges cellákba kerülnek. Hiányzó termékkód vagy érvénytelen készlet esetén az export hibát jelez.
- A **Leltár** menüben megerősítés után törölhetők a beszkennelt tételek; az importált leltár megmarad.
- A **Telefonos nézet** menüben külön bekapcsolható helyi weboldalon a legutóbbi beolvasási kísérlet és eredménye követhető, az ismételt termékre figyelmeztető ablak pedig telefonról is OK-zható.

## Telefonos nézet

1. Csatlakoztassa a telefont és a számítógépet ugyanahhoz a megbízható hálózathoz.
2. A számítógépen válassza a **Telefonos nézet → Telefonos nézet indítása** menüpontot, majd fogadja el a figyelmeztetést.
3. Nyissa meg a telefon böngészőjében a program által megjelenített címet. A mobilra igazodó felület automatikusan frissül, a figyelmeztetést pedig a beolvasás adatai előtt mutatja. Az OK csak a beolvasáskor megjelenő ismételt termék figyelmeztetést zárja be; a többi művelet továbbra is csak a gépen érhető el.
4. A menüben a **Telefonos nézet leállítása** lehetőséggel állíthatja le. Az alkalmazás bezárásakor a szerver is leáll, újraindításkor külön kell bekapcsolni.

A felület **nem kér kódot, és a kapcsolat nem titkosított**: aki hálózatról eléri a gépet, láthatja az utolsó beolvasást és kezelheti a figyelmeztetést. Csak megbízható hálózaton használja. A szerver a 8765-ös TCP-porton figyel; a tűzfal és a hálózati beállítások határozzák meg, honnan érhető el, ezért ne tegye elérhetővé az internet felől.

Ha a telefon nem éri el a megjelenített címet, ellenőrizze, hogy mindkét eszköz ugyanazon a hálózaton van-e, és a Windows tűzfala engedélyezi-e a kapcsolatot a megbízható, privát hálózaton. Ha több címet lát, próbálja ki a megfelelő hálózati adapter címét. Ha a program nem találja meg a címet, a számítógépen az `ipconfig` paranccsal keresse meg az IPv4-címet, majd nyissa meg a `http://<IPv4-cím>:8765/` címet. Ha a port már foglalt, állítsa le az azt használó alkalmazást.

## Indítás

Telepítés:

```bash
python -m pip install -r requirments.txt
```

Indítás:

```bash
python src\main.py
```

## Windows build

A `main` ágra történő push és az arra irányuló pull request elkészíti a Windows-verziót. Minden sikeres `main` push külön kiadást hoz létre `windows-<teljes commitazonosító>` címkével; ebből a `Naturasoft-Leltar-Windows.zip` fájl tölthető le. Ugyanazon commit workflow-jának újrafuttatása az adott kiadás ZIP-fájlját frissíti. A korábbi **Legfrissebb Windows build** kiadás megmarad, de nem frissül tovább. A pull requestek buildje a GitHub Actions **Naturasoft-Leltar-Windows** artifactjaként érhető el.

A build 64 bites Windows 10 vagy újabb rendszerhez készül. A Python és a szükséges könyvtárak a csomag részei, külön telepítésük nem szükséges. A ZIP teljes tartalmát ki kell csomagolni, és az indító `Naturasoft-Leltar.exe` fájlt az `_internal` mappával együtt kell megtartani; az EXE önmagában nem elegendő. A workflow a feltöltött csomagot külön könyvtárban elindítva ellenőrzi az ablak és az adatbázis létrejöttét.

Az adatbázis és a beállítások a felhasználó `%LOCALAPPDATA%\Naturasoft-Leltar` mappájában találhatók, nem az alkalmazás mellett. Más rendszereken az alkalmazás az `XDG_DATA_HOME` könyvtárat, ennek hiányában a `~/.local/share/Naturasoft-Leltar` mappát használja.

Az első indításkor a program a korábbi `data` mappából átmásolja a meglévő adatbázist és beállításokat, ha az új helyen még nem találhatók meg. Az eredeti fájlok megmaradnak.
