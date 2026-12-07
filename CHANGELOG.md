# Změny

## 1.0.0 – 2026-12-07

První verze „na klíč“.

- Prohlížeč a seznam souborů ve stylu Total Commanderu / Windows 2000 (klasický, XP, systémový vzhled), panely jako doky.
- 53 formátů / 170 přípon: rastry včetně HEIC, AVIF, JPEG XL, JPEG 2000, PSD, DDS, QOI; RAW; SVG; PDF; DICOM;
  DOCX/XLSX/PPTX/ODF/EPUB/RTF/CSV/MD/TXT bez Office; archivy ZIP/CBZ/7z/TAR jako složky; video přes miniatury Windows.
- Okamžité listování (předčítání, rychlý náhled velkých JPEG), miniatury ve více vláknech s cache na disku.
- Informace: soubor (KB, atributy), obrázek (hloubka, DPI, ICC, odhad kvality JPEG), EXIF, GPS → Mapy.cz, PNG texty,
  histogram, MD5/SHA-256, technické info o formátu.
- Úpravy: otočení (JPEG bezztrátově), ořez, velikost/DPI, plátno, šedá, negativ, barevná hloubka 1–32 b, jas/kontrast/
  gama/sytost, doostření, Zpět/Znovu.
- Uložit jako s odhadem velikosti, dávkový převod a přejmenování podle šablony, tisk s náhledem.
- Oblíbené složky (Ctrl+D, Ctrl+1…9), F-klávesy jako v TC, rychlý náhled mezerníkem, vlastní klávesy.
- Přenosná složka bez instalace; samotest `PicsViewer.exe --selftest` (ověřeno ve Windows Server 2025 v CI:
  45 testů, 43 formátů, 105 převodů, tisk do PDF, miniatury Windows, Koš).
