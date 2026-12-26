# Lekce projektu PicsViewer

Max 40 řádků. Formát: `- [rozsah] pravidlo. (důkaz, datum)`. Lekce bez důkazu sem nepatří.

Rozbor 2026-12-26: dalších 15 chyb a 8 z tutoriálů. Čistý zkušební vstup (jen 8 bitů, bez háčků, bez zrna, malý soubor, bez údajů
cizího programu) 7, jiné chování Windows 3, zbytek po jedné. Z tutoriálů všech 8 leželo mezi částmi programu, ne v nich.

Rozbor deníku 2026-12-25: 30 chyb. Do vydání se dostalo 17, ačkoliv všechny tehdejší zkoušky prošly. Příčiny (některá chyba patří do
dvou skupin): ztráta práce nebo dat 11, jen Windows nebo hotové exe 9, souběh s vlastní prací na pozadí nebo s druhým oknem 6,
knihovna vrací něco jiného, než se čekalo 4, příkaz nebo okno nikdo nikdy neotevřel 2.

- [programy s registrem příkazů] Registr projít celý ve čtyřech stavech: ze seznamu, z otevřeného souboru, nad neuloženou úpravou
  a během načítání (tam porovnat s tímtéž příkazem po načtení). Zkoušky psané k funkcím tyhle stavy nevidí. (`test_vsechny_prikazy.py`
  puštěná zpětně na 1.9.0: 17 tiše zahozených příkazů a 1 pád; na 1.7.1 navíc ztracená úprava; v 1.9.1 přechod do jiné složky nechal
  na obrazovce obrázek, který program už neznal; 2026-12-25)
- [zkoušky] Novou průřezovou zkoušku pustit i na verzi, ve které hledaná chyba je (`git worktree add`). Zkouška, která chybu nikdy
  neviděla, nic nedokazuje. (první podoba zkoušky načítání prošla na 1.9.0 s 17 chybami: soubor, který měla načítat, neexistoval)
- [zkoušky] Chybějící vstup musí zkoušku shodit, ne ho přeskočit. (`if os.path.exists` skrylo, že 3 ze 6 souborů pro zkoušku všech
  příkazů neexistují: vícestránkový TIFF, ZIP a JPEG s EXIF se nezkoušely; 2026-12-25)
- [okna, která drží rozdělanou práci] Po napsání vypsat všechny cesty ven: zavření, jiný soubor, pád, vypnutí Windows, plný disk,
  změna souboru zvenčí, druhé okno programu. (17 ztrát dat našlo čtení kódu jiným vláknem touhle otázkou, 279 zkoušek ani jednu)
- [vlákna na pozadí] Výsledek nese, čeho se týká a jak je starý, a při doručení se porovná s tím, co je na obrazovce a na disku teď.
  Zkoušet se zadrženým vláknem (událost, kterou pustí zkouška), ne čekáním. (štítek smazaný pozdní miniaturou, příkaz na jiném obrázku)
- [zkoušky, které padají zřídka] Neopakovat naslepo: dvakrát to byla skutečná chyba. Kopie zkoušky s výpisem stavu ve smyčkách pod
  zátěží našly příčinu za 2 minuty, čtení kódu za 10 minut nic. (Zpět na souboru, který program sám četl; 2026-12-25)
- [vydání] Nejdřív větev `zkouska`, pak `main`: do zavedení skončilo ten den 7 z 10 sestavení chybou nebo zrušením, potom žádné ze 3.
  (běhy GitHub Actions 2026-12-25)
- [vzhled oken] Snímky z Windows si prohlédnout s otázkou „jde na všechno kliknout?“. Useknutá okna na nich byla vidět od první verze
  a nikdo se nezeptal; teď velikost hlídá zkouška. (digitalizace a dávka bez tlačítek na 1024 × 768; 2026-12-25)
- [knihovny] Předpoklad o tom, co knihovna vrací, ověřit jedním řádkem dřív, než se na něm postaví kód, a verzi zamknout. (Pillow píše
  EXIF jen v ASCII; `minAreaRect` v OpenCV 5 má jiný úhel; funkce pro obrysy v OpenCV 5 berou jen float32 a int32)
- [rozpoznávání] Nejdřív pravda a měřidlo na skutečných datech, pak ladění. (digitalizace starých fotek prošla na vymyšleném skenu
  a na skutečném albu nenašla ani jednu fotku ze 112; dvě verze to tak vyšlo)
- [deník] U neúspěšných pokusů psát i minuty (`--min`): zatím nejde spočítat, co slepé uličky stály. (0 min u všech 3; 2026-12-25)
- [zkoušky] Přehrát celý úkol od začátku do konce jako člověk a uprostřed něco změnit zvenčí. (tutoriály: 8 chyb ve vydané 1.11.0,
  995 zkoušek funkcí prošlo; do složky přibyl soubor a F6 přesunulo jednu fotku ze tří; 2026-12-26)
- [zkoušky] Vstupy míchat jako formát × vlastnost: 16 bitů, háčky, zrno, velký sbalený soubor, údaje od jiného programu. (7 z 15 chyb)
- [nastavení] Průchod všemi příkazy pouštět i s vypnutými volbami; náhradní objekt musí umět všechno, co skutečný. (s vypnutou historií
  změn padaly hvězdičky od 1.8.2 do 1.11.0, `NullRecorder` neměl novou metodu)
- [měření cizího programu] Vstup nejdřív ověřit jiným programem. (vadné XMP obrátilo závěr o datu PNG v Průzkumníku; 2026-12-26)
