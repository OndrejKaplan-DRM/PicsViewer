# Paměť projektu PicsViewer

Pro navázání v další sešně (AI i člověk). Nejdřív tento soubor, pak `CLAUDE.md`, pak `.std/digest.md`.

## Zadání (Ondřej, 2026-12-07)

Užitečný prohlížeč obrázků jako ACDSee / IrfanView: rychlé listování i dávkově, co nejvíc formátů, náhledy první
strany PDF / DOCX / XLSX, technické informace (typ, rozlišení, velikost v KB, formát, metadata, cesta, atributy),
oblíbené cesty, převody formátů, info o formátu, pohled do ZIP, vzhled Total Commander / WinXP, konfigurace oken
a její uložení, ořez, rozlišení, velikost, barvy, bitová hloubka, tisk, zkratky (šipky, PgUp/PgDn skok o 50 nebo
o stránku, Home/End, mezerník → zoom), méně obvyklé funkce zanořit, přenosná složka bez instalace, pro osobní
použití. Seznam funkcí, operací a use casů; převzít osvědčené nápady; pořádně otestovat; paměť sešny do repa.

Výklad sporných míst (rozhodla Kristína, lze změnit):
- „mezerník → vlastnosti ‚zoom‘“ = v prohlížeči přepnout přizpůsobit ↔ 100 %, v seznamu rychlý náhled (Quick Look).
  Vlastnosti jsou na I a Alt+Enter.
- PgUp/PgDn: v prohlížeči skok o 50 souborů (Nastavení → Prohlížení), v seznamu o stránku položek.
- Kolečko myši v prohlížeči = další/předchozí (IrfanView, FastStone), Ctrl = lupa; přepínatelné.

## Stav k 2026-12-07 (verze 1.0.0)

- Hotovo vše z `docs/FUNKCE.md` kromě sekce 8 (návrhy). Ověřeno: 45 testů pytest v Linuxu i ve Windows (ze zdrojáků),
  samotest hotového exe ve Windows (formáty, převody, bezztrátové otočení, okno, prohlížeč, úpravy, uložení nastavení,
  miniatury Windows, Koš).
- Balík pro Windows: ~176 MB rozbalený, zip ~69 MB. Největší: x265 (22 MB, zápis HEIC), OpenBLAS z numpy (20 MB),
  Qt (~35 MB), PDFium (8 MB), AVIF (8 MB). Python 3.12, PySide6 6.12.1, Pillow 13.0.
- Výkon (Linux, 2 jádra): 200 miniatur JPEG 2000×1500 za 0,97 s (Windows CI 0,75 s); další obrázek s předčítáním ~1 ms.
- Standardy: etapa S2 splněna (92/96/96 %), výjimky D3, E3 (heuristiky pro JS), I2 (GPL jen x265 v binárce).

## Stav k 2026-12-08 (verze 1.1.0)

Zadání Ondřeje (2026-12-08): jasnější Zpět/Znovu i pro změny souborů (otočení, černobílá…), modernější a o 10 % větší
ikony a písmo panelů, detekce AI, hezčí rychlý náhled (mezerník) oddělený od pozadí; balík ponechat; přidat porovnání
vedle sebe, duplicity, rychlé třídění klávesami, přiřazení přípon.
- Hotovo vše výše; 74 testů pytest (Linux), samotest rozšířen o ai_detect, icons_mdi, file_journal (Windows: obnova
  z Koše), dupes_similar, single_instance, windows_assoc a ui_tools se snímky shot_quicklook/compare/ai/history.
- Ikony: Material Design Icons jako podmnožina písma 7 kB (`tools/make_icon_font.py`), hotové obrázky 16–48 px, 18 px
  v panelu; procedurální ikony zůstaly jako záloha. QtAwesome zamítnuto: ve Windows kopíruje písma do profilu
  uživatele a zapisuje je do registru (nepřenosné) a kreslí přes Python engine.
- Písmo rozhraní 8,8 b (bylo 8). Panel nástrojů má Zpět/Znovu s rozbalovacím seznamem kroků.
- Ověřeno ve Windows Server 2025 (CI): 74 testů, samotest exe včetně obnovy z Koše, zápisu/odebrání přípon v HKCU,
  předání souboru druhým spuštěním exe (0,3 s), snímky shot_quicklook/compare/ai/history. Zip 69 MB.
- Pád ve Windows při vývoji (vyřešeno): access violation v `QLocale::uiLanguages` (WinRT) při práci QFileSystemModel.
  cdb ukázal adresu v uvolněné `Windows.Globalization.dll`: vlákno Koše (SHFileOperation) jako poslední ukončilo COM
  procesu a Windows DLL uvolnil. Oprava: `winshell.keep_com_alive()` (CoIncrementMTAUsage) při startu programu,
  samotestu i testů; Koš ve Windows vlastním SHFileOperationW ve vlákně (send2trash při importu volá WMI).

## Rozhodnutí (proč)

| Rozhodnutí | Proč | Alternativy |
|---|---|---|
| Python + PySide6 + Pillow, PyInstaller onedir | nejvíc formátů s nejmenší vlastní prací, testovatelné bez Windows | C#/WinForms (netestovatelné v sandboxu), Electron (těžký), C++ (pomalý vývoj) |
| Sestavení a ověření exe v GitHub Actions (windows-latest) | sandbox je Linux; výsledky (JSON, snímky) do větve `ci-results` čitelné přes git | ruční build u Ondřeje |
| PDF přes pypdfium2 | 4 MB a Apache/BSD; PyMuPDF 2.2 má 63 MB (ONNX) a AGPL | PyMuPDF (uměl by EPUB/XPS) |
| Office bez Office: OOXML/ODF → HTML → QTextDocument | přenosné, rychlé, čeština; věrnost jen základní | COM Office (pomalé, jen s Office), LibreOffice (není přenosné) |
| Bezztrátové otočení JPEG = přepis hodnoty Orientation na místě | 1 bajt, zachová MakerNote a vše ostatní | jpegtran (další binárka), překódování (ztráta) |
| Nastavení v INI vedle exe (`config\`), fallback `%APPDATA%\PicsViewer` když složka není zapisovatelná | přenositelnost jako TC | registr |
| Akce, klávesy, nastavení a formáty jako tabulky (`actions.py`, `settings.SCHEMA`, `formatdb.py`) | menu, F1, dialog Nastavení i dokumentace z jednoho místa | ruční menu |
| Kontexty kláves `v:` / `b:` | písmena v seznamu hledají jméno (TC), v prohlížeči jsou zkratky (IrfanView) | jen globální zkratky |
| Klasický styl Qt „Windows“ + paleta Win2000/XP + Tahoma 8 | vzhled TC/WinXP bez vlastních stylů | Fusion |
| Etapa S2 | repo, veřejný release, vývoj přes více sešn | S1 |
| Zpět ve dvou vrstvách: kroky úprav v paměti, pak deník změn souborů (`core/filejournal.py`) | Ctrl+Z vrací i uložené a souborové změny; jeden zvyk pro vše | jen paměť (uložené nejde vrátit), jen zálohy (pomalé) |
| Deník: položka „swap“ = dvě verze cesty (na disku a v záloze), „move“, „trash“; kontrola stavu před vrácením | jednotný model pro uložení, kopii, přepsání i vytvoření; vrácení i znovu jsou symetrické; cizí změna se nepřepíše bez dotazu a odloží se do zálohy | zvláštní druh pro každou operaci |
| Obnova z Koše čtením `$Recycle.Bin\<SID>\$I…` (Windows) a `Trash/info` (Linux) | čistý Python bez COM; ověřitelné v CI | IFileOperation přes COM |
| Detekce AI jen z metadat (IPTC DST, C2PA, parametry generátorů), ne z pixelů | offline, rychlé, vysvětlitelné, bez modelu stovek MB; poctivě s mezemi | klasifikátor (falešné poplachy, velikost, rychle zastará) |
| Podobné obrázky dHash 64 b + 8 pásem po 8 bitech (LSH) | práh ≤ 7 zaručeně najde kandidáty; tisíce fotek za sekundy; otisky v `thumbs.db` | pHash (pomalejší), porovnání každý s každým |
| Přípony jen HKCU + otevřít Nastavení Windows | Windows 10/11 nedovolí programu nastavit výchozí (hash UserChoice); bez práv správce | zápis UserChoice (nefunkční), HKLM (správce) |
| Jedna instance jen pro start s cestou (QLocalServer, odpověď „ok“; bez potvrzení se otevře vlastní okno) | dvojklik v Průzkumníku otevře soubor ve stejném okně; obyčejné spuštění dál otevře nové okno | vždy jedna instance |

## Jak ověřit změnu ve Windows

1. Push do `main` (změna v `src/`, `tests/`, `tools/`, `requirements*`, workflow).
2. Za ~3 min (testy) / ~6 min (build + samotest): `git clone --depth 1 -b ci-results https://github.com/OndrejKaplan-DRM/PicsViewer /tmp/cires`.
3. Číst `status.txt` (pytest_rc, selftest_rc), `pytest.log`, `selftest.json` (`summary`, `checks`, `formats`), `shot_*.png`,
   `build.log`, `size.txt`. Kroky běhu: `curl -s https://api.github.com/repos/OndrejKaplan-DRM/PicsViewer/actions/runs/<id>/jobs`.
4. Při úspěchu se zip a `.sha256` nahrají do Release `v<verze>` (stejná verze = přepíše asset).

## Známé meze a otevřené body

- RAW bez reálného vzorku (generátor RAW neexistuje) – ověřit na fotce z fotoaparátu.
- Ctrl+1…9 na české klávesnici: řešeno čtením VK kódu ve `ui/keys.py` jen pro widgety; globální QAction spoléhá na Qt.
  Ověřit u Ondřeje.
- EPS/PS jen s nainstalovaným Ghostscriptem (hlásí to česky). WMF/EMF jen ve Windows.
- Věrnost DOCX/PPTX je základní (text, nadpisy, tabulky, obrázky, pozice tvarů); složité rozvržení ne.
- Windows SmartScreen u nepodepsaného exe (Další informace → Přesto spustit).
- Velikost balíku 69 MB zip; zmenšit lze vynecháním zápisu HEIC (x265) nebo RAW/DICOM (numpy).

- Detekce AI: SynthID a jiné neviditelné vodoznaky offline nejdou; podpis C2PA se neověřuje (jen čte); metadata
  mizí po sociálních sítích a snímku obrazovky. Uživatel to vidí v kartě Původ / AI.
- Vrácení trvalého smazání (Shift+Del) není možné; dialog to říká. Sloučení do existující složky se nevrací (poznámka v Historii).
- Přiřazení přípon: poslední krok (výchozí program) udělá Ondřej v Nastavení Windows jedním kliknutím.

## Další kroky (návrhy)

Viz `docs/FUNKCE.md` §8: hodnocení do XMP, kontaktní arch, RAR přes 7-Zip, věrný náhled přes Office/LibreOffice,
detekce AI z pixelů, ověření podpisu C2PA.

## Deník sešn

- **2026-12-07 (sešna 1, Kristína / Claude Opus 5.5):** návrh, jádro, UI, 45 testů, samotest exe, CI Windows,
  verze 1.0.0. Chyby nalezené ve Windows: vyloučený `pydicom.examples` tiše vypnul DICOM v exe; PyInstaller `optimize=1`
  vyhazoval `assert` v samotestu i s voláním tisku uvnitř (vypadalo to jako nefunkční tisk – build je teď bez -O
  a samotest používá `need()`); `set -e` v CI ukončil krok testů bez výsledků; print `→` v cp1252.
- **2026-12-08 (sešna 2, Kristína / Claude Opus 5.5):** verze 1.1.0 – Zpět/Znovu s historií a deníkem změn souborů
  (včetně Koše), ikony MDI 18 px a písmo 8,8 b, detekce AI z metadat s odznaky a hledáním ve složce, nový rychlý
  náhled, porovnání 2–4 obrázků, duplicity (SHA-1 + dHash), rychlé třídění 1–9, přiřazení přípon a jedna instance.
  Past: `QLocalSocket.flush()` odešle data hned, pak `waitForBytesWritten()` vrátí False – nevolat flush.
  Past: Pillow `Exif.tobytes()` už obsahuje předponu `Exif\0\0`.
  Past: PySide `waitFor…` drží GIL – test jedné instance musí posílat z druhého procesu. Past: QtAwesome ve Windows
  instaluje písma do profilu uživatele (zamítnuto, vlastní podmnožina písma). Past: pád Qt po ukončení COM procesu
  (viz výše); diagnostika: krok CI „Diagnostika pádu (cdb)“ spustí pytest pod cdb a vypíše nativní zásobník.
