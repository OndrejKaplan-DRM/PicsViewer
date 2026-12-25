# Rozvaha zadání 2026-12-13 (PicsViewer 1.3 → 2.x)

Zadání Ondřeje 2026-12-13 21:58 (Praha) je velké – rozumně na 6–8 sešn. Tady je rozpad na etapy, co je reálné,
co ne a kde potřebuju jeho volbu. Stav etap se odškrtává tady; podrobnosti pak v `PAMET.md` a `CHANGELOG.md`.

Zásada sady Boy (2026-12-10): PicsViewer je **rychlý** nástroj. Co jiný nástroj umí líp, PicsViewer nevyvíjí,
ale volá ho. OCR proto čte OCR-boy (0.7.0: dva motory, slova s rámečky, stav `ok/nejiste`, stopy „proč“,
průběh po řádcích JSON – `OCR/docs/SMLOUVA.md`). PicsViewer ten průběh **ukazuje** a dává ho schválit.

## Etapy

Stav k 2026-12-25: E1 až E5 hotové (E4 vyšla v 1.6.0, E5 v 1.5.0), z E2 zbývá zadní strana fotky a 16bitový TIFF.
E6 (1.7.0, 1.8.0): pozná fotku, text, tabulku a výkres, „nakresli, co mám hledat“ je v okně Výkres; chybí rozlišení
schéma × plán × mapa. E7 hotová v 1.8.0 (mezery v `CO_CHYBI.md`).

| # | Verze | Obsah | Odhad |
|---|---|---|---|
| E1 | 1.3.0 | **Bezpečí a pořádek:** logy, záložka „Mám problém“, verzování názvů bez řetězení, ochrana originálu, porovnání před/po (dva snímky i jeden s příčnou čárou), pracovní složky s jasnými jmény, úklid a archivace, měření startu | 1 sešna |
| E2 | 1.4.0 | **Staré fotky a poznámky:** chytrá poznámka vázaná na fotku (přežije přejmenování), režim „Digitalizace fotek“: rozdělení skenu s více fotkami, narovnání, ořez, konzervativní úprava (úrovně, barevný nádech, vybledlost), uložení ve vysoké kvalitě (TIFF 16 b / PNG / JPEG q95 4:4:4) + zadní strana fotky | 1–2 |
| E3 | průběžně | **Pakl 50 cvičných souborů + deník use casů** (`USECASES_LOG.md`): co se zkoušelo, co selhalo, co se zlepšilo. Podle něj ladím funkce i tutoriály | každá sešna |
| E4 | 1.5.0 | **Tutoriály:** 10 × ~1 min, styl Sluneční soustavy 200 (ukazatel „kliká“ na skutečná tlačítka, ta bliknou, dole se píše vysvětlení; pokaždé náhodný výběr 5–14 tipů; každý tip si připraví vlastní ukázku a po sobě uklidí). Nad paklem z E3 | 1 |
| E5 | 1.6.0 | **OCR názorně:** OCR-boy čte, PicsViewer kreslí průběh (šedá = čeká, červený rámeček = čte se, žlutá = nejisté, zelená = jisté, čtení znovu = blikající rámeček), pak „Schválit sporná místa“ ve stylu Najít/Nahradit (Přijmout / Upravit / Přijmout vše podobné), export s vyznačením (DOCX se zvýrazněním a komentářem, TXT `[?…]`, JSON) | 1–2 |
| E6 | 1.7.0 | **Rozpoznání druhu obsahu** (fotka / text / tabulka / diagram / schéma / mapa) a nabídka vhodné úpravy; detektor „nakresli, co mám hledat“ (výřez jako vzor → najdi podobné, i otočené a zvětšené) | 1 |
| E7 | 1.8.0 | **Vektorizace skenu schématu, výkresu, mapy** → editovatelné vektory (vrstvy, přichytávání, čísla souřadnic, komentáře, sledování změn, SVG/DXF/PDF) | 2–3 |

## Vektorizace: poctivě, co jde a co ne

Přesnost **editoru** jako AutoCAD jde: souřadnice v double, zadání délky a úhlu číslem, přichytávání (konec, střed,
průsečík, kolmo, rovnoběžně), mřížka, vrstvy. Přesnost **rozpoznání ze skenu** je omezená papírem a skenerem:

| Zdroj chyby | Typická velikost | Co s tím |
|---|---|---|
| Rozlišení skenu | 300 dpi = 0,085 mm/px, 600 dpi = 0,042 mm/px | osa čáry s podpixelovým fitem ≈ 0,02–0,05 mm |
| Sesychání a vlhkost papíru | 0,1–0,5 %, staré mapy i přes 1 %, nerovnoměrně | kalibrace podle známých bodů / kót / rámu mapy (afinní nebo polynomická transformace) |
| Zkreslení skeneru / fotky | 0,1–0,3 % po délce; fotka z mobilu řádově víc | perspektiva podle rámu, u fotky jen orientačně |
| Tloušťka čáry, slité čáry, ručně kreslené | rozpoznání klesá | ruční doladění v editoru; vyčištění = kolmost, rovnoběžnost, stejné délky |

Realistické očekávání (odhad, ověřím na paklu): čistý tisk CAD výkresu – čáry a kružnice z velké části správně,
kóty přes OCR; ruční skica a stará mapa – polotovar k dočištění. Značky (elektro, armatury) obecně bez naučeného
modelu nepoznám; ale „ukaž vzor a najdi podobné“ (šablona, otočení, měřítko) jde offline a spolehlivě.

**Katastrální mapy:** aktuální mapu je lepší vzít rovnou jako vektor od ČÚZK (data katastru jsou od 1. 7. 2023
zdarma, formáty VFK / GML / DXF, souřadnice S-JTSK; viz cuzk.gov.cz → Informace o bezúplatném poskytování údajů katastru) – je přesnější, než by byla jakákoli vektorizace skenu.
Vektorizaci skenu má smysl dělat u historických map (stabilní katastr, indikační skici) a u výkresů, které jinak
neexistují. Ověřím na webu, než to zabuduju.

## Co potřebuju od Ondřeje (rychlé volby jsou ve zprávě)

1. Kde žije OCR a vektorizace. 2. Kam pakl cvičných souborů. 3. Jak pojmenovávat verze. 4. Kam pracovní složku.
5. Jestli přibalit OpenCV (+~45 MB rozbaleného balíku). 6. Pořadí etap.

## Rizika

- Rozsah: bez etap by vznikl napůl hotový všeuměl. Každá etapa je samostatně vydaná verze s testy ve Windows.
- Velikost balíku (dnes 70 MB zip): OpenCV +~20 MB zip, editor vektorů ~0, ezdxf (MIT) ~1 MB.
- „Názorné“ OCR je pomalejší (animace); bude přepínač Názorně / Rychle.
- Skener: přímé ovládání (WIA) jen ve Windows a nejde ověřit v CI; jistější je hlídaná složka, kam ukládá skener.
