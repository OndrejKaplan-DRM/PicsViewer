# Co PicsViewer zatím neumí nebo není ověřené

Stav k 1.9.0 (2026-12-25). Poctivý seznam proti zadání z 13. a 24. 12.; co se udělá, se odsud smaže.

## Chybí celé

| Co | Poznámka |
|---|---|
| Výkres: otevření DXF | zatím se do něj jen ukládá |
| Zadní strana fotky a uložení ve 16 bitech v okně Staré fotky | zbytek etapy E2 |
| Pořadí souborů stejné jako v okně Průzkumníka, dvojice RAW + JPEG, formát EXR | z rešerše stížností na prohlížeče |
| „Otevřít v…“ pro PDF-boy, OCR-boy a Paint-Boy | OCR-boye program volá jen pro čtení textu |

## Umí jen zčásti

- Výkres z ručně kreslené předlohy je polotovar: kružnice vyjdou jako několik oblouků, kousky rukopisu zůstanou mezi čarami
  a tužka ležící na papíře nebo tmavý okraj bloku se převedou taky. U tištěných schémat a plánů se dočišťuje málo.
- Výkres neví, co která značka znamená. Najít stejné umí jen podle vzoru, který mu uživatel ukáže.
- Fotka zvlněné mapy: rohy vyjdou i o několik bodů vedle, protože papír není rovný. Sken je přesný na desetiny bodu.
- Přepis popisků přes OCR-boy: na šesti cvičných výkresech přečetl správně 71 ze 78, sám zapsal 65 a mezi nimi žádný špatně.
  Zbytek čeká na schválení. Nejslabší je rozmazaná fotka schématu, tam se schvaluje skoro všechno (značka Ω se plete s 0).
  Popisky psané rukou sám nezapisuje, jen navrhuje: na jedné skutečné fotce vyšel správně první návrh u 7 ze 14 a další 4
  byly v nabídce. Písmena, která se dotýkají čáry, zůstanou součástí čáry.
- Druh obsahu: schéma, plán a mapu od sebe nerozliší (všechno je „výkres“). Tabulku bez linek čte jako text.
- Úprava zadaná dřív, než se velký obrázek načte, se neprovede; program to jen napíše do stavového řádku.
- Vrácení změn: trvalé smazání (Shift+Del) vrátit nejde, program se na něj vždy ptá.

## Neověřené na skutečném počítači

- Start a rychlost na T460. Na serveru GitHubu trvá první start 0,9 s a další 0,4 s, T460 bude pomalejší.
- Čtení textu a popisků výkresu se skutečným OCR-boyem ve Windows. V Linuxu běžel skutečný, ve Windows hraje jeho roli
  napodobenina.
- Výkres na skutečném skenu z katastru nebo ze stavebního úřadu. Zkoušený je na cvičných výkresech a sedmi cizích fotkách
  ručních schémat; DXF otevřela knihovna ezdxf, AutoCAD ani LibreCAD k dispozici nejsou.
- Staré fotky na skutečném skenu z alba (zkoušené jen na složeném obrázku).
- RAW ze skutečného fotoaparátu, Ctrl+1…9 a Alt+0…9 na české klávesnici.
- Aktualizace přes starší verzi ve stejné složce.
