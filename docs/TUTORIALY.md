# Tutoriály: 20 dílů po dvou minutách

Zadání (Ondřej 2026-12-26): „chtel bych mit moznost ukazat jak se v tom pracuje pomoci tutorialu. Mohla bys prosim v kazdem programu
udelat 20 cca 2minutovych tutorialu, ktere ukazuji hlavni funkce a usevasy - neco po.vzoru Slunecni Soustavy 200“ a „Bylo by to na
vyzadani, nikoli pri startu“. Seznam všech 80 dílů pro čtyři programy: https://claude.ai/artifact/NXGA4WsDCCqeuHBoqM7fUZ

## Stav 26. 12. 2026, 4:55 (větev `claude/project-thread-1nbtq6`, v `main` není)

| Část | Stav |
|---|---|
| Společné jeviště `ui/tutorial/` (stejné pro PicsViewer, PDF-boy, OCR-boy) | hotové, vyzkoušené v Linuxu bez okna |
| Díly PicsVieweru 1 až 19 `ui/lessons/` | hotové, každý 96–112 s, přehrané zrychleně bez chyby (5–16 a 18 naposledy před poslední změnou jeviště: zkratky pod vloženým oknem, pauza při odchodu do jiného programu) |
| Díl 20 Najít každou funkci | rozmyšlený (osnova dole), nenapsaný |
| Spuštění z programu (`--tutorial`, Nápověda) | nezapojené, přehrává se jen vývojovým skriptem (`/mnt/project-files/tutorialy/skripty/`: `run1.py` přehraje díl zrychleně se snímky, `mriz.py` z nich složí mřížku, `natoc.py` natočí MP4) |
| Vlastní zkoušky dílů, délky v `times.py`, CREDITS | chybí |
| Windows, skutečná myš a zvuk systému, malé okno 1264 × 632 | nevyzkoušené |
| Standardy: `std check --ratchet` hlásí B2 (díl 8 `edits.shrink` má 87 řádků) a C3 (čtení přibaleného `cteni.json` v `reading.py`) | opravit před sloučením |
| PDF-boy, OCR-boy, Paint-Boy | nezačaté (Paint-Boy má dnešního průvodce s pěti příběhy, z něj se vychází) |

**Čím pokračovat:** přehrát znovu díly 5–16 a 18 → díl 20 → zapojit do programu → `tools/tutorial_times.py` a zkoušky → nahradit
`ui/ukazky/` → Windows přes větev `zkouska` → domluvit sloučení s vláknem PicsVieweru → stejné jádro zkopírovat do PDF-boye.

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

## Osnova posledního dílu

**20 Najít každou funkci.** Najít funkci (Ctrl+Shift+F) bez háčků, připnout na panel, F1 klávesy, Nastavení skočí na volbu, Mám problém.
Předtím doplnit laická slova do `SYNONYMA` v `ui/palette.py` (dnes nic nenajde „černobílá“, „prodleva“).

## Co díly našly v programu

Osm chyb, které byly ve vydané 1.11.0 a které zkoušky neviděly (opravené na téhle větvi, každá se zkouškou): výběr víc souborů po
načtení složky, kopie místo originálu u duplicit, Esc v prezentaci ze seznamu, údaje v panelu Informace po otevření, panel vrácený za
záložku, ztracený seznam kroků u Zpět, velikost v porovnání po smazání, výška proužku třídění. Podrobně `.std/journal.jsonl`.
