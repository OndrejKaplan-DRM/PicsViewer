# Tutoriály: 20 dílů po dvou minutách

Zadání (Ondřej 2026-12-26): „chtel bych mit moznost ukazat jak se v tom pracuje pomoci tutorialu. Mohla bys prosim v kazdem programu
udelat 20 cca 2minutovych tutorialu, ktere ukazuji hlavni funkce a usevasy - neco po.vzoru Slunecni Soustavy 200“ a „Bylo by to na
vyzadani, nikoli pri startu“. Seznam všech 80 dílů pro čtyři programy: https://claude.ai/artifact/NXGA4WsDCCqeuHBoqM7fUZ

## Stav 26. 12. 2026, 5:08 (větev `claude/project-thread-1nbtq6`, v `main` není)

| Část | Stav |
|---|---|
| Společné jeviště `ui/tutorial/` (stejné pro PicsViewer, PDF-boy, OCR-boy) | hotové, vyzkoušené v Linuxu bez okna |
| Díly PicsVieweru 1 až 20 `ui/lessons/` | hotové, každý 91–112 s, zkouška `tests/test_tutorial_lessons.py` přehraje všech dvacet (i v okně 1264 × 632), 44 ze 44 prošlo v Linuxu 26. 12. |
| Spuštění z programu | Nápověda → Tutoriály a přepínač `--tutorial [ČÍSLO]`: vlastní proces, zkouška `tests/test_tutorial_start.py`; výběr dílu, pauza, návrat o kapitolu a volné zkoušení ručně neprojité |
| Vývojové skripty | `/mnt/project-files/tutorialy/skripty/`: `run1.py` přehraje díl zrychleně se snímky, `mriz.py` z nich složí mřížku, `natoc.py` natočí MP4 |
| Délky a kapitoly | `ui/lessons/times.py`, po změně dílu `python tools/tutorial_times.py` (45 s); bez nich by „další kapitola“ díl ukončila |
| Windows, skutečná myš a zvuk systému | nevyzkoušené |
| Standardy: `std check --ratchet` hlásí B2 (díl 8 `edits.shrink` má 87 řádků) a C3 (čtení přibaleného `cteni.json` v `reading.py`) | opravit před sloučením |
| PDF-boy, OCR-boy, Paint-Boy | nezačaté (Paint-Boy má dnešního průvodce s pěti příběhy, z něj se vychází) |

**Čím pokračovat:** Ondřejův názor na podobu (videa dílů 1 a 17 v `/mnt/project-files/tutorialy/`) → standardy B2 a C3 → nahradit
`ui/ukazky/` → Windows přes větev `zkouska` (po dohodě s vláknem PicsVieweru) → sloučit → jádro zkopírovat do PDF-boye.
Větev obsahuje 1.11.1 (`89a759f`).

## Jak je to postavené

| Soubor | Co dělá |
|---|---|
| `ui/tutorial/pict.py` | piktogramy kreslené kódem (žádný znak, který by ve Windows zdržel hledáním písma) |
| `bar.py`, `stage.py`, `player.py`, `theatre.py` | pruh s titulkem, jeviště s ukazatelem, přehrávač (čas, pauza, kapitoly), spojení s oknem |
| `acts.py`, `gestures.py` | slovník scénáře: `say`, `chapter`, `click`, `menu`, `press`, `type`, `drag`, `pick`, `until`, `need`… |
| `boxes.py` | dialogy a nabídky programu se po dobu dílu vloží do okna; zkratky pod nimi mlčí, protože Qt by stejnou klávesu nedalo nikomu |
| `props.py` | kulisy „co s tím dál mimo program“: mail, složka, web, chat, list papíru, sešit, dokument |
| `chooser.py`, `host.py` | výběr dílu; `Host` = co jádro potřebuje vědět o programu |
| `ui/lessons/` | díly PicsVieweru, cvičné soubory `practice.py`, okno `window.py`, záznam skutečného čtení textu `reading.py` |
| `resources/cvicne/` | šest fotek krajiny (CC0, Poly Haven), kreslené listiny a záznam čtení faktury OCR-boyem 0.11.0 |

Díl běží ve skutečném programu nad cvičnou složkou v dočasném adresáři. Nesahá na uživatelovy soubory, nastavení, schránku ani Koš
a nic nepouští. Díl o čtení textu přehrává záznam skutečného běhu OCR-boye (`tools/record_reading.py`), aby nečekal.

## Pravidla dílu

- Příběh: problém → postup → výsledek → co s ním dál mimo program. Ne přehlídka tlačítek.
- 13 až 17 titulků, 3 až 5 kapitol, 98 až 120 s. Titulek kolem 85 znaků, nejvýš 130, neutrálně bez tykání.
- Tvrzení v titulku se hned ověří: `s.need(podmínka, 'co je špatně')`. Díl, který neplatí, tak spadne ve zkoušce, ne před divákem.
- Na změnu, kterou program dělá se zpožděním (hlídání složky, časovač), čekat přes `s.until`, ne přes pevnou pauzu.
- Znaky ✓ ✗ ★ ani cizí písmo do vlastních textů nepatří.

## Co díly našly v programu

Osm chyb, které byly ve vydané 1.11.0 a které zkoušky neviděly (opravené na téhle větvi, každá se zkouškou): výběr víc souborů po
načtení složky, kopie místo originálu u duplicit, Esc v prezentaci ze seznamu, údaje v panelu Informace po otevření, panel vrácený za
záložku, ztracený seznam kroků u Zpět, velikost v porovnání po smazání, výška proužku třídění. Podrobně `.std/journal.jsonl`.

Devátá se našla u dílu 20: hledání funkcí (Ctrl+Shift+F) neznalo 59 ze 130 běžných slov (černobílá, narovnat, třídit…). Doplněná
synonyma hlídá `tests/test_palette.py`; v opravě předané vláknu PicsVieweru ještě nejsou.

Ukázková videa dílů 1 a 17: `/mnt/project-files/tutorialy/`.
