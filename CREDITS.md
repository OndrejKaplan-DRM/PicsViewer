# Licence a původ

PicsViewer (zdrojový kód v tomto repu): **MIT License**, © 2026 Ondřej Kaplan. Kód napsala AI (Claude) podle zadání
Ondřeje Kaplana. Ikony panelu nástrojů jsou z písma Material Design Icons (podmnožina 52 znaků v `resources/`); když písmo chybí,
kreslí je kód (`src/picsviewer/ui/icons.py`).

Sestavený program pro Windows obsahuje tyto knihovny (licence platí pro jejich části):

| Knihovna | Licence | Použití |
|---|---|---|
| Python 3.12 | PSF License | běhové prostředí |
| Qt 6 / PySide6 6.12 | LGPL-3.0 (dynamicky linkováno, knihovny v `_internal\` lze vyměnit) | okna, kreslení, SVG, tisk |
| Pillow 13 | MIT-CMU (HPND) | čtení a zápis většiny formátů |
| pillow-heif 1.9 (libheif, libde265, x265) | BSD-3; LGPL-3.0; x265 GPL-2.0 | HEIC/HEIF |
| pillow-jxl-plugin 1.3 (libjxl) | MIT / BSD-3 | JPEG XL |
| pypdfium2 5 / PDFium | Apache-2.0 / BSD-3 | PDF |
| rawpy 0.28 / LibRaw | MIT / LGPL-2.1 nebo CDDL-1.0 | RAW fotoaparátů |
| numpy 2.5 (OpenBLAS) | BSD-3 | data pro RAW a DICOM |
| pydicom 3 | MIT | DICOM |
| py7zr 1.1 | LGPL-2.1+ | archivy 7z |
| OpenCV (opencv-python-headless) 5.1 | Apache-2.0 | digitalizace starých fotek (hledání fotek na skenu, narovnání, odšumění) |
| 7-Zip (Igor Pavlov) – **není součástí balíku**, volá se nainstalovaný `7z.exe` | LGPL-2.1+ s omezením unRAR | čtení RAR a CBR |
| Send2Trash 2.2 | BSD-3 | mazání do Koše |
| Material Design Icons 6.9 (Pictogrammers) | Apache-2.0 | ikony panelu nástrojů a nabídek (podmnožina písma, `resources/MDI-LICENSE.txt`) |

## Cvičné obrázky tutoriálů

Fotky krajiny v `src/picsviewer/resources/cvicne/` jsou výřezy z panoramat z Poly Haven, všechna pod licencí **CC0** (volné dílo,
uvedení autora není povinné, ale patří se):

| Soubor | Panorama | Autor |
|---|---|---|
| `louka.webp` | [Spruit Sunrise](https://polyhaven.com/a/spruit_sunrise) | Greg Zaal |
| `smrky.webp` | [Immenstädter Horn](https://polyhaven.com/a/immenstadter_horn) | Andreas Mischok |
| `potok.webp` | [Monbachtal Riverbank](https://polyhaven.com/a/monbachtal_riverbank) | Andreas Mischok |
| `more.webp`, `mraky.webp` | [Umhlanga Sunrise](https://polyhaven.com/a/umhlanga_sunrise) | Greg Zaal |
| `zima.webp` | [Stierberg Sunrise](https://polyhaven.com/a/stierberg_sunrise) | Grzegorz Wronkowski |

Faktura, plán, mapa a schéma ve stejné složce jsou vlastní, kreslí je `tools/lesson_papers.py`; všechna jména, čísla a částky jsou
vymyšlené. Písmo na nich je Inter (SIL Open Font License 1.1), v balíku není.

## Celek

Protože balík obsahuje x265 (GPL-2.0), šíří se sestavený program jako celek za podmínek GPL; úplný zdrojový kód je
veřejně na https://github.com/OndrejKaplan-DRM/PicsViewer. Program je pro osobní použití, ne pro prodej.
