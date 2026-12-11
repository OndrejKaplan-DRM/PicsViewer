# Podporované formáty

> Vygenerováno z `src/picsviewer/core/formatdb.py`. Neupravovat ručně.

| Formát | Přípony | Kategorie | Čtení | Zápis | Komprese | Alfa | Anim./strany |
|---|---|---|---|---|---|---|---|
| JPEG | .jpg .jpeg .jpe .jfif | Rastrový obrázek | pil | JPEG | ano | – | – |
| PNG | .png .apng | Rastrový obrázek | pil | PNG | ne | ano | anim |
| GIF | .gif | Rastrový obrázek | pil | GIF | ne | ano | anim |
| Windows Bitmap | .bmp .dib | Rastrový obrázek | pil | BMP | ne | ano | – |
| TIFF | .tif .tiff | Rastrový obrázek | pil | TIFF | obojí | ano | strany |
| WebP | .webp | Rastrový obrázek | pil | WEBP | obojí | ano | anim |
| AVIF | .avif .avifs | Rastrový obrázek | pil | AVIF | obojí | ano | anim |
| HEIF / HEIC | .heic .heif .hif .heics | Rastrový obrázek | pil | HEIF | ano | ano | strany |
| JPEG XL | .jxl | Rastrový obrázek | pil | JXL | obojí | ano | anim |
| JPEG 2000 | .jp2 .j2k .jpx .jpc .jpf .j2c | Rastrový obrázek | pil | JPEG2000 | obojí | ano | – |
| Ikona Windows | .ico | Rastrový obrázek | pil | ICO | ne | ano | strany |
| Kurzor Windows | .cur | Rastrový obrázek | pil | – | ne | ano | – |
| Ikona macOS | .icns | Rastrový obrázek | pil | ICNS | ne | ano | strany |
| Targa | .tga .tpic .vda .icb .vst | Rastrový obrázek | pil | TGA | ne | ano | – |
| PCX | .pcx | Rastrový obrázek | pil | PCX | ne | – | – |
| DCX | .dcx | Rastrový obrázek | pil | – | ne | – | strany |
| Netpbm (PPM/PGM/PBM) | .ppm .pgm .pbm .pnm .pfm | Rastrový obrázek | pil | PPM | ne | – | – |
| QOI | .qoi | Rastrový obrázek | pil | QOI | ne | ano | – |
| DirectDraw Surface | .dds | Rastrový obrázek | pil | DDS | obojí | ano | – |
| Photoshop | .psd | Rastrový obrázek | pil | – | ne | ano | strany |
| SGI | .sgi .rgb .rgba .bw | Rastrový obrázek | pil | SGI | ne | ano | – |
| X Bitmap | .xbm | Rastrový obrázek | pil | XBM | ne | – | – |
| X Pixmap | .xpm | Rastrový obrázek | pil | – | ne | ano | – |
| IFUNC Image | .im | Rastrový obrázek | pil | – | ne | – | – |
| Microsoft Paint | .msp | Rastrový obrázek | pil | MSP | ne | – | – |
| FITS | .fits .fit .fts | Rastrový obrázek | pil | – | ne | – | – |
| FLI/FLC animace | .fli .flc | Rastrový obrázek | pil | – | ne | – | anim |
| Kodak Photo CD | .pcd | Rastrový obrázek | pil | – | ano | – | – |
| MPO (3D foto) | .mpo | Rastrový obrázek | pil | – | ano | – | strany |
| Sun Raster | .ras | Rastrový obrázek | pil | – | ne | – | – |
| Blizzard Texture | .blp | Rastrový obrázek | pil | – | obojí | ano | – |
| Texture Atlas | .ftc .ftu | Rastrový obrázek | pil | – | obojí | ano | – |
| GIMP štětec | .gbr | Rastrový obrázek | pil | – | ne | ano | – |
| Quake2 textura | .wal | Rastrový obrázek | pil | – | ne | – | – |
| Windows Metafile | .wmf .emf | Vektorová grafika | pilwin | – | ne | – | – |
| Encapsulated PostScript | .eps .ps | Vektorová grafika | pilgs | – | ne | – | – |
| SVG | .svg .svgz | Vektorová grafika | svg | – | ne | ano | – |
| RAW fotoaparátu | .dng .cr2 .cr3 .crw .nef .nrw .arw .srf .sr2 .orf .rw2 .raf .pef .srw .x3f .3fr .kdc .dcr .mrw .erf .mef .mos .rwl .iiq .raw | RAW fotoaparátu | raw | – | ne | – | – |
| DICOM | .dcm .dicom | Medicínský obraz | dicom | – | obojí | – | strany |
| PDF | .pdf | Dokument PDF | pdf | PDF | obojí | ano | strany |
| Word (OOXML) | .docx .docm .dotx | Kancelářský dokument | office | – | – | – | strany |
| Excel (OOXML) | .xlsx .xlsm .xltx | Kancelářský dokument | office | – | – | – | strany |
| PowerPoint (OOXML) | .pptx .pptm .ppsx | Kancelářský dokument | office | – | – | – | strany |
| OpenDocument | .odt .ods .odp .odg | Kancelářský dokument | office | – | – | – | strany |
| EPUB e-kniha | .epub | Kancelářský dokument | epub | – | – | – | – |
| Rich Text Format | .rtf | Textový soubor | text | – | – | – | strany |
| CSV / TSV | .csv .tsv | Textový soubor | text | – | – | – | strany |
| Text | .txt .md .log .ini .cfg .json .xml .html .htm .yaml .yml .toml .py .js .css .c .h .cpp .cs .java .sql .bat .cmd .ps1 .sh .tex .srt | Textový soubor | text | – | – | – | strany |
| ZIP / CBZ | .zip .cbz | Archiv | archive | – | ne | – | – |
| 7-Zip / CB7 | .7z .cb7 | Archiv | archive | – | ne | – | – |
| RAR / CBR | .rar .cbr | Archiv | archive | – | ne | – | – |
| TAR | .tar .tgz .tbz2 .txz .gz .bz2 .xz | Archiv | archive | – | ne | – | – |
| Video | .mp4 .m4v .mov .avi .mkv .wmv .webm .mpg .mpeg .3gp .flv .ts | Jiný soubor (náhled Windows) | shell | – | ano | – | anim |
| Starý Office | .doc .xls .ppt .vsd .pub | Jiný soubor (náhled Windows) | shell | – | – | – | – |

54 formátů, 172 přípon, zápis do 21 formátů.

Čtečky: `pil` Pillow (+ pillow-heif, pillow-jxl), `pilwin` Pillow jen ve Windows, `pilgs` Pillow + Ghostscript, `svg` QtSvg, `pdf` PDFium, `raw` LibRaw, `dicom` pydicom, `office`/`epub`/`text` vlastní sazba (docrender), `archive` vfs, `shell` miniatura Windows.
