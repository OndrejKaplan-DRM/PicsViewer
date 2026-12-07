# PicsViewer

Přenosný prohlížeč obrázků a dokumentů pro Windows ve stylu IrfanView / ACDSee a vzhledu Total Commanderu.
Rychlé listování, 53 formátů (včetně HEIC, AVIF, JPEG XL, RAW, PDF, DICOM, DOCX/XLSX/PPTX bez Office a archivů ZIP/7z),
informace o souborech, převody, úpravy a tisk. Bez instalace: jedna složka, kterou lze nosit i na flashce.

## Stažení a spuštění

1. Stáhněte `PicsViewer-<verze>-win64.zip` z [Releases](https://github.com/OndrejKaplan-DRM/PicsViewer/releases/latest).
2. Rozbalte kamkoli (např. `D:\Programy\PicsViewer`) a spusťte `PicsViewer.exe`.
3. Nastavení je v `config\PicsViewer.ini`, cache miniatur v `cache\`. Nic se nezapisuje do registru.

Windows 10 nebo 11, 64 bitů. Windows SmartScreen může při prvním spuštění varovat (program není podepsaný):
„Další informace → Přesto spustit“.

## Nejčastější klávesy

| Klávesa | Seznam souborů | Prohlížeč obrázku |
|---|---|---|
| Enter | otevřít obrázek / složku / archiv | celá obrazovka |
| Šipky, Home, End | výběr | další, předchozí, první, poslední |
| PgDn / PgUp | o stránku | skok o 50 souborů (nastavitelné) |
| Mezerník | rychlý náhled | přizpůsobit ↔ 100 % |
| Esc | – | zpět na seznam |
| F2 F3 F4 F5 F6 F7 F8 F9 | přejmenovat, zobrazit, upravit v editoru, kopírovat, přesunout, nová složka, smazat, převést | |
| Ctrl+D, Ctrl+1…9 | oblíbené složky | |
| I / Alt+Enter | informace o souboru | |
| L / R, H / V, C, Ctrl+R | | otočit, překlopit, oříznout výběr, změnit velikost |
| F1 | všechny klávesy a funkce | |

Úplný seznam: [docs/OPERACE.md](docs/OPERACE.md). Funkce podle priorit: [docs/FUNKCE.md](docs/FUNKCE.md).
Formáty: [docs/FORMATY.md](docs/FORMATY.md). Případy užití: [docs/USECASES.md](docs/USECASES.md).

## Vývoj

```text
pip install -r requirements.txt -r requirements-dev.txt
python -m picsviewer [soubor|složka]        # spuštění ze zdrojáků (PYTHONPATH=src), data v portable/
python -m pytest -q tests                    # testy (bez displeje: QT_QPA_PLATFORM=offscreen)
python tools/build.py                        # sestavení dist/PicsViewer a zip (ve Windows)
python tools/gen_docs.py                     # obnoví docs/OPERACE.md a docs/FORMATY.md z kódu
```

Každý push do `main` spustí GitHub Actions ve Windows: testy, sestavení, samotest hotového exe
(`PicsViewer.exe --selftest out.json`), výsledky a snímky obrazovky do větve `ci-results`, zip do Releases.

Python 3.12, Qt 6 (PySide6), Pillow. Struktura a pravidla pro práci s AI: [CLAUDE.md](CLAUDE.md), paměť projektu:
[docs/PAMET.md](docs/PAMET.md). Licence: MIT (zdrojový kód), knihovny v balíku viz [CREDITS.md](CREDITS.md).
