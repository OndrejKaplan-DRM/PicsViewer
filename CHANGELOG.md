# Změny

## 1.1.0 – 2026-12-08

- **Zpět / Znovu srozumitelně:** kroky mají jména („Zpět: Otočeno doprava“), šipka u tlačítek ukáže seznam kroků,
  panel Historie (Ctrl+H), návrat na libovolný krok; 30 kroků s limitem paměti.
- **Vracení změn souborů:** když v obrázku není co vracet, Ctrl+Z vrátí poslední změnu na disku – uložení, otočení
  v seznamu, Uložit jako přes soubor, přejmenování, přesun, kopii, vložení, novou složku, dávku, třídění i mazání
  do Koše (obnoví z Koše). Deník přežije restart, zálohy v `cache\undo`, cizí změnu souboru nepřepíše bez dotazu.
- **Původ obrázku (stopy AI):** IPTC Digital Source Type, C2PA / Content Credentials, parametry Stable Diffusion,
  ComfyUI, InvokeAI, NovelAI, Fooocus, SwarmUI, Midjourney, „Made/Edited with Google AI“, AIGC; verdikt se ★
  spolehlivostí, generátor a prompt; odznak AI na miniaturách; hledání ve složce. Jen metadata – meze jsou vypsané.
- **Rychlý náhled (mezerník):** ztmavené pozadí, karta se stínem a zaoblením, údaje o souboru, nápověda kláves.
- **Porovnání 2–4 obrázků (Ctrl+K)** se společným zvětšením a posunem, vyznačením většího rozlišení a rozdílovým snímkem.
- **Duplicity:** stejné soubory i podobné fotky (dHash), nejlepší kus zůstane, ostatní do Koše / jinam (vratně).
- **Rychlé třídění (T, pak 1–9, 0 přeskočí)** do připravených složek; funguje i s českou horní řadou.
- **Přiřazení přípon** (jen pro uživatele, bez správce) a otevření souboru z Průzkumníku v už běžícím okně.
- Moderní barevné ikony (Material Design, vlastní podmnožina písma 7 kB) o 10 % větší, písmo panelů 8,8 b;
  data PDF v Informacích čitelně.
- Windows: mazání do Koše vlastním voláním ve vedlejším vlákně a COM procesu držený naživu (oprava pádu Qt, který se
  projevil v testech po mazání do Koše).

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
