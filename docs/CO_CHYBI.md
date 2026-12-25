# Co PicsViewer zatím neumí nebo není ověřené

Stav k 1.7.1 (2026-12-25). Poctivý seznam proti zadání z 13. a 24. 12.; co se udělá, se odsud smaže.

## Chybí celé

| Co | Poznámka |
|---|---|
| Převod schématu, výkresu a mapy na vektory (SVG, DXF) a jejich úpravy | etapa E7, plán v `ROZVAHA_1.3.md` |
| Najít v obrázku podle nakresleného vzoru | zbytek etapy E6 |
| Zadní strana fotky a uložení ve 16 bitech v okně Staré fotky | zbytek etapy E2 |
| Pořadí souborů stejné jako v okně Průzkumníka, dvojice RAW + JPEG, formát EXR | z rešerše stížností na prohlížeče |
| „Otevřít v…“ pro PDF-boy, OCR-boy a Paint-Boy | OCR-boye program volá jen pro čtení textu |

## Umí jen zčásti

- Druh obsahu: schéma, plán a mapu od sebe nerozliší (všechno je „výkres“). Tabulku bez linek čte jako text.
- Vrácení změn: trvalé smazání (Shift+Del) vrátit nejde, program se na něj vždy ptá.

## Neověřené na skutečném počítači

- Start a rychlost na T460. Na serveru GitHubu trvá první start 0,9 s a další 0,4 s, T460 bude pomalejší.
- Čtení textu se skutečným OCR-boyem ve Windows. V Linuxu běžel skutečný, ve Windows zkoušky hraje jeho roli napodobenina.
- Staré fotky na skutečném skenu z alba (zkoušené jen na složeném obrázku).
- RAW ze skutečného fotoaparátu, Ctrl+1…9 a Alt+0…9 na české klávesnici.
- Aktualizace přes starší verzi ve stejné složce.
