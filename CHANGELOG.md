# Změny

## 1.12.0 (připravuje se)

- **Popis a datum u kterékoli fotky ve složce (Shift+F2).** Okno ukáže fotku a pod ní políčka „Kdo a kde“ a „Kdy“. Enter zapíše a přejde
  na další, stejné datum nebo popis dostanou jedním tlačítkem i ostatní vybrané fotky, zápis jde vrátit. Obraz se nečte ani nepřekóduje,
  mění se jen popisná pole souboru.
- Zapisuje se do JPEG, PNG, WebP a TIFF. Fotka z RAW a dalších formátů, do kterých zapsat nejde, dostane soubor .xmp vedle sebe.
- Datum změněné v PicsVieweru ukáže Průzkumník Windows i u PNG, kterému předtím datum zapsal on nebo skener.
- **Přečíst text: u sporného slova je na výběr, co na papíře nejspíš stálo** („plnení“ → „plnění“). Návrhy posílá OCR-boy od verze 0.12,
  stačí na návrh kliknout a potvrdit. Důvod je teď u každého nejistého slova a stejně i ve zprávě a v komentářích ve Wordu.
- Slovo, které OCR-boy (od verze 0.16) sám opravil podle češtiny, zůstává ke schválení, původní čtení je na jedno kliknutí a zpráva
  o čtení má seznam takových oprav. Popisek výkresu, který si OCR-boy takhle přepsal, se do výkresu bez schválení nezapíše.
- **Zavřená okna uvolní paměť.** Staré fotky, Uložit jako, Informace a další okna zůstávala v paměti i s obrázkem až do konce programu:
  u skenu A4 v 600 dpi asi 250 MB za každé otevření Starých fotek a 130 MB za každé Uložit jako.

## 1.11.1 (2026-12-26)

- Opraveno: když do složky přibyl nebo z ní zmizel soubor (stahování, OneDrive, jiný program), výběr více souborů spadl na jeden
  a příkaz, třeba F6 Přesunout, pak pracoval jen s ním. Vybrané zůstane všechno.
- Opraveno: hledání duplicit navrhovalo do Koše původní soubor a nechávalo „Potok - kopie.jpg“, když kopie vznikla v Průzkumníku.
  Teď zůstane soubor s kratším jménem.
- Opraveno: Esc ukončil u prezentace jen celou obrazovku a fotky se v okně střídaly dál. Teď prezentaci zastaví a vrátí se tam,
  odkud vyšla.
- Opraveno: s vypnutým nastavením „Pamatovat si změny souborů“ nešlo dávat hvězdičky, barvy ani štítky, skončilo to chybou (od verze 1.8.2).
- Opraveno: panel Informace otevřený u jiné fotky, než u které se zavřel, ukazoval údaje té předchozí. Panel schovaný za záložkou
  druhého panelu příkaz vytáhne dopředu, dřív to vypadalo, že klávesa nic nedělá.
- Opraveno: šipka se seznamem kroků u tlačítek Zpět a Znovu zmizela po otevření obrázku a návratu do seznamu.
- Opraveno: proužek rychlého třídění (T) zabíral polovinu okna a v Porovnání zůstala fotka malá, když se jedna z ostatních smazala.

## 1.11.0 (2026-12-26)

- **Popis a datum staré fotky přímo v souboru.** V okně Digitalizace starých fotek jsou pod náhledem políčka „Kdo a kde“ a „Kdy“
  (F2, Enter jde na další fotku). Datum stačí zhruba: „1974“, „léto 1974“, „24. 12. 1968“, „konec 60. let“; řádek pod políčky hned
  řekne, co z něj program pochopil. Tlačítko I ostatním dá stejný popis nebo datum dalším fotkám na skenu a co se psalo dřív, se
  nabídne. Zápis jde do JPEG, PNG i TIFF.
- **Vidí ho i ostatní programy.** Průzkumník Windows ukáže popis jako název fotky a datum jako datum pořízení. Změna názvu nebo data
  v Průzkumníku se zase ukáže v PicsVieweru.
- **Karta Informace má nahoře oddíl Popis:** text, název, komentář a datum, i když je zapsal jiný program (ACDSee, Lightroom, Průzkumník,
  IPTC, vedlejší .xmp). Háčky a čárky v popisech dosud ukazovala rozbitě. U přibližného data řekne, že den není známý.
- Opraveno, **ztráta údajů:** úprava, otočení nebo převod fotky v TIFF a JPEG XL smazaly údaje od jiných programů uložené v XMP (popis,
  hodnocení, štítky a datum z Lightroomu), u TIFF a PNG i údaje IPTC.
- Opraveno: hodnocení a štítky uvnitř velkého sbaleného TIFF nebyly v seznamu vidět a nové hodnocení zakrylo dosavadní štítky.
- Opraveno: zrnitá fotka se v nejvyšší kvalitě s plnými barvami (4:4:4) do JPEG neuložila, skončilo to chybou.
- Opraveno: TIFF s kompresí jpeg nebo group4 končil u obrázku, který ji neumí (třeba barevný s group4), nesrozumitelnou chybou. Teď se
  uloží bez ztráty s kompresí LZW a okno Uložit jako to předem řekne.
- Opraveno: Zpět vrátilo soubor s hodnocením (`foto.xmp` u fotky `Foto.gif`) s jinými velkými písmeny v názvu.
- Opraveno: fotka bez polohy dostávala do EXIF prázdnou část GPS a EXIF v JPEG XL jiné programy podle normy nepřečetly.

## 1.10.0 (2026-12-25)

- **Staré fotky se najdou i na skutečných stránkách alba** (Nástroje → Digitalizace starých fotek, Ctrl+Shift+G): na kartonu se
  strukturou, vedle popisků, nalepené těsně u sebe i nakřivo. Na 33 dvoustranách alba z roku 1901 našel program všech 112 fotek
  a nic navíc; verze 1.9.1 na nich nenašla ani jednu.
- **Rámečky jdou opravit rukou.** Na skenu jde táhnout za roh, stranu nebo celý rámeček, natočit ho, nakreslit nový (k okrajům fotky
  se přichytí sám), přitáhnout ho k hraně, posunout o hranu dál nebo smazat. Všechno vrací Ctrl+Z. Výsledek je vidět hned, před
  úpravou a po ní na jednom obrázku s posuvnou čárou.
- **Kde si program není jistý, tam je rámeček žlutý.** F3 jde na další sporný, tlačítko V pořádku ho schválí. Hledání se ukazuje přímo
  na skenu: které plochy program bere za fotku a které hrany si vybral.
- **Celé album naráz:** další skeny se prohledávají na pozadí a zaškrtnuté fotky se uloží ze všech najednou jako jeden krok Zpět. Umí
  i PDF a TIFF s více stranami. Opravené rámečky zůstanou po zavření okna, po pádu i po přejmenování nebo přesunu skenu. Opravená
  fotka nahradí svou dřívější podobu, jen když ji mezitím nikdo nezměnil.
- **Bílý okraj papíru** se na přání ořízne. Pozná se podle rovné vnitřní hrany, takže světlá obloha zůstane celá.
- **Ukázka Staré fotky** (Nápověda → Ukázky): sedm tipů nad cvičnou stránkou alba.
- **F1 v každém okně** (Výkres, Staré fotky, Čtení textu, Porovnání) ukáže jeho klávesy, stejně jako tlačítko s otazníkem. Najít
  funkci (Ctrl+Shift+F) teď zná i to, co je schované v těchto oknech, a rovnou je otevře.
- **Česká klávesnice:** Ctrl+1 až Ctrl+9 (oblíbené složky) a Ctrl+0 v oknech fungují bez Shiftu. Ctrl a klávesa + zvětšuje, dokud
  není nastavená oblíbená složka 1.
- **Skeny a snímky v odstínech šedi s 16 bity** se při úpravě, uložení ani předání jinému programu nezmění na bílou plochu.
  TIFF s opačným pořadím bajtů (Mac, ImageJ) jde otevřít.
- Opraveno: přechod do jiné složky nad otevřeným obrázkem (strom, cesta, Zpět v historii) nechal na obrazovce viset starý obrázek;
  teď se ukáže seznam nové složky.

## 1.9.1 (2026-12-25)

- **Příkaz stisknutý dřív, než se obrázek načte, se už neztratí.** Úprava, uložení, tisk, kopie do schránky, čtení textu i výkres
  na načtení počkají a pak se provedou. Dosud program jen napsal, že se obrázek ještě načítá. Úprava spuštěná ze seznamu
  proto stačí jednou.
- **Smazat jde až obrázek, který je vidět.** Při rychlém listování zůstává na obrazovce chvíli předchozí fotka; otázka na smazání
  se teď objeví, až je načtená ta, které se týká.
- **Okna se vejdou na menší obrazovku** (1366 × 768, Full HD se zvětšením 150 %). Digitalizace starých fotek, Čtení textu, Výkres,
  Porovnání, Dávkový převod a další mívaly tlačítka dole za hlavním panelem Windows. Obrázky v okně Staré fotky se teď
  zvětšují s oknem a okno jde maximalizovat.
- **Externí editor a ostatní programy řady Boy** se spouštějí v čistém prostředí. Dosud zdědily cestu ke knihovnám PicsVieweru,
  takže jiný program na Qt nebo OpenCV mohl načíst cizí knihovnu a spadnout.
- Opraveno: oblíbené složky na hvězdičce v panelu nástrojů a na Ctrl+D se neotevřely (nabídka Oblíbené nahoře fungovala).
- Hledání duplicit a stop AI: dlouhá cesta ke složce okno neroztáhne a průběh je vidět přes celou šířku.
- Vyzkoušeno ve Windows s hotovým PDF-boyem 0.18.0 a Paint-Boyem 1.3.0: obrázek si převezmou, okno se otevře do jedné vteřiny.

## 1.9.0 (2026-12-25)

- **Výkres: popisky přečte OCR-boy.** Karta Texty (tlačítko Přepsat texty) pošle OCR-boyi všechny popisky, které jsou po převodu
  jen obrysem písma. Na výkresu je vidět, který se právě čte a co v něm motory vidí, seznam se plní za běhu. Na čem se čtení
  shodnou, to se zapíše samo a vrátí to jedno Zpět. Sporné popisky se schvalují po jednom: nahoře předloha, pod ní návrh,
  jiná čtení na tlačítkách, Enter schválí a jde na další. Popisek jde nechat obrysem a všechno jde psát i ručně bez OCR-boye.
- **Výkres: přívody zůstanou kolmé,** když se součástka posune tažením, šipkami nebo se změní její velikost (vypíná se
  zatržítkem Kolmé přívody).
- **Výkres: řádky písma** se najdou i na nakloněném nebo zvlněném listu, svislé kóty se čtou jako svislé, závorky a lomítka
  zůstanou v řádku. Na malém schématu popsaném rukou se poznají i velká písmena (dosud z nich byly čáry).
- **Čtení textu:** dokument naskenovaný na bok nebo vzhůru nohama se při kontrole ukazuje narovnaný, i s výřezem slova. Řádky
  tabulek se v náhledu textu nezalamují a sloupce stojí pod sebou.
- **Výkres:** rámeček textu je široký jako text (dosud se šířka odhadovala podle počtu písmen) a dlouhý přepsaný popisek
  nepřečnívá předlohu.
- **Otevřít v jiném programu řady Boy** (Ctrl+J, menu Soubor a místní nabídka): PDF-boy, OCR-boy a Paint-Boy se najdou samy, když
  leží ve společné složce vedle PicsVieweru. Vybrané soubory se jim předají. Když má obrázek neuložené úpravy, program se zeptá,
  co předat. Formát, který druhý program nečte (HEIC, RAW, TGA…), se předá jako kopie v PNG ze složky `_PicsViewer\_output`.
- **Ostatní programy řady umí předat soubor PicsVieweru** rovnou k převodu výkresu na čáry nebo k digitalizaci starých fotek
  (popis `nastroj.json` vedle programu, přepínače `--vykres` a `--stare-fotky`).
- Opraveno: Zpět hned po uložení, smazání nebo přejmenování velkého obrázku ve Windows skončilo hláškou, že soubor je otevřený,
  protože ho program sám ještě četl na pozadí. Teď na čtení počká; na cizí program (antivirus, indexer) počká nejvýš 1,6 s.
- Opraveno: po uložení jedné strany vícestránkového TIFF nebo PDF a po Zpět zůstane otevřená tatáž strana, dřív program skočil
  na první.
- Opraveno: opožděné načtení téže strany už nemůže smazat právě provedenou úpravu.

## 1.8.2 (2026-12-25)

- **Rozdělané úpravy obrázku se průběžně zálohují.** Čtyři vteřiny po úpravě se stav uloží stranou (`BackUp\rozdelane`)
  a práci to nezdrží. Po pádu programu nebo výpadku proudu ho program při dalším startu nabídne: Obnovit, Nechat na
  příště, Zahodit. Vypnutí Windows s neuloženou prací ji taky uloží. Záloha jde vypnout v Nastavení → Soubory.
- **Zahozené úpravy…** (nabídka Úpravy): co se zahodilo při odchodu od obrázku, zůstává měsíc a dá se vrátit.
- **Uložit jako a pak Zrušit** úpravu nezahodí. Týkalo se to hlavně obrázků z archivu a formátů, do kterých nejde psát.
- **Po zahození úprav** ukáže stejný soubor zase originál; dosud se vrátil upravený obrázek, jako by byl uložený.
- **Zpět** vrátí i velikost písmen ve jméně (Foto.gif přepsané souborem foto.gif) a neptá se zbytečně, když se
  otagovaný soubor přejmenoval nebo přesunul. Když ho mezitím změnil jiný program, zeptá se; dosud to po vrácení
  štítků nepoznalo.

Verze 1.8.1 samostatně nevyšla (zkoušky ve Windows našly chybu ve Zpět), všechno z ní je tady.

## 1.8.1 (nevydaná, součást 1.8.2)

- **Rozdělané úpravy se neztratí při odchodu jinam.** Otevření jiného souboru z Průzkumníku, přetažení, další složka,
  přejmenování, přesun nebo vrácení starší změny dosud ukázaly dotaz bez jména a Uložit neuložilo nic. Teď se úpravy uloží
  k obrázku, ke kterému patří. Po uložení se otevře soubor, na který se kliklo.
- **Soubor mezitím uložený jiným programem** se nepřepíše bez otázky; úpravy jde uložit vedle jako novou verzi.
- **Mazání na disku bez Koše:** když je ve složce otevřený soubor, složka zůstane celá. Jediné kopie smazaných souborů
  v záloze programu nezmizí po 2 GB ani po stovce dalších akcí.
- **Zpět proběhne celé, nebo vůbec,** a cizí soubory neodnese: co by mu stálo v cestě, odloží do `BackUp\odlozeno`.
- **Údaje ve fotce zůstanou celé:** háčky v autorovi a popisu, datum a přístroj v TIFF na všech stranách, texty v PNG, popisek
  IPTC. Převod fotky z fotoaparátu do TIFF už neskončí chybou.
- **Výkres:** průběžná záloha běží i při kreslení delší čáry po bodech a zahozená práce se odloží celá.
- **Ukázka Výkresy a schémata** (Nápověda → Ukázky): šest tipů nad cvičným schématem a plánem bytu. Převod skenu na čáry,
  posun součástky, přepis popisků, hledání stejných součástek, skutečné rozměry a předání do CADu.

## 1.8.0 (2026-12-25)

- **Výkres: ze skenu schématu, plánu nebo mapy vzniknou čáry, které jde upravovat** (Nástroje → Převést výkres na čáry
  a upravit, Ctrl+Shift+V, nebo okno Co je na obrázku). Na skenu, fotce i straně PDF program najde čáry, kružnice, oblouky,
  čárkované čáry, plné tvary a písmo a průběh přitom ukazuje. Vyfocený list srovná, sken nakřivo vyrovná, stůl kolem
  listu vynechá, čtverečky a linky papíru uloží do skryté vrstvy.
- **Úpravy:** výběr, tažení a úchopy, čára, lomená čára, obdélník, kružnice, oblouk, text, kóta, komentář, měření, oříznutí,
  protažení, rozdělení, zarovnání, skupiny, vrstvy. Přichytává se na konce, středy, průsečíky a kolmice; délka, úhel
  a rozměry se dají napsat číslem. Co na čáru navazuje, jde s ní. Skutečné míry se počítají z jedné známé délky.
- **Změny a komentáře:** každá úprava proti rozpoznanému stavu je vidět i po novém otevření a jde vrátit po jedné.
- **Najít podobné:** vzor stačí označit rámečkem nebo nakreslit. Program najde ostatní výskyty, i otočené a zrcadlové, a umí
  je vybrat, okomentovat nebo nahradit vzorem.
- **Soubory:** výkres je nový soubor SVG vedle originálu, originál se nemění. Export do DXF pro CAD, PDF, PNG a čistého SVG.
  Jde otevřít i cizí SVG, uloží se jako nový soubor. Rozdělaná práce se průběžně zálohuje a po pádu ji program nabídne;
  zahozená zůstane měsíc v `BackUp\vykresy`. Výkres, který mezitím změnil jiný program, se nepřepíše.
- Texty jsou po převodu obrysy písmen z předlohy, přepisují se ručně (Přepsat texty je projde jeden po druhém).
- Vlastní výkres se v prohlížeči ukazuje na bílém papíru, ne na šachovnici průhlednosti.

## 1.7.1 (2026-12-25)

- **Dvě okna programu naráz se nepřepisují.** Obě sdílejí historii změn i nastavení a zápis jednoho dosud smazal, co
  uložilo druhé: po restartu pak chyběly jeho kroky Zpět, oblíbené složky nebo změněné nastavení. Teď se změny slučují.
  Totéž platí pro soubor nastavení upravený ručně, zatímco program běží.
- **Zpět po přesunu programu.** Program v jiné složce nebo na flashce s jiným písmenem hledal zálohy na starém místě
  a vrácení změny by soubor odsunulo pryč místo obnovení. Zálohy se teď hledají vždy u programu, a když chybí, Zpět
  neudělá nic a řekne proč.
- **Smazaná poznámka na flashce a síti** jde do zálohy programu a Ctrl+Z ji vrátí. Dosud tam mohla zmizet natrvalo.
- **Koš:** program do něj nepošle nic, co by tam Windows smazaly natrvalo: síť i odkaz na ni, flashka, písmeno ze `subst`,
  Koš vypnutý správcem, složka větší než Koš. Takové soubory jdou do zálohy programu. Na vnějších discích s exFAT
  Ctrl+Z soubor v Koši najde.
- **Čerstvý štítek nebo hvězdičky už nepřebije pozdě načtená miniatura.** V nově otevřené složce mohl seznam po označení
  fotky ukázat staré údaje a další úprava štítků by z nich vyšla a nový štítek smazala. Štítky se teď vždy počítají
  z toho, co je v souboru.
- Nový vedlejší soubor `.xmp` převezme hodnocení, barvu a štítky uložené uvnitř obrázku. Dosud je zakryl.
- Nečitelný soubor nastavení nebo historie se před přepsáním odloží vedle (`….poskozeny`). Nastavení uložené
  v Poznámkovém bloku se značkou BOM se už nepovažuje za poškozené.

## 1.7.0 (2026-12-25)

- **Co je na obrázku** (Nástroje, nebo odkaz ve stavovém řádku): program pozná fotku, text, tabulku nebo formulář a výkres
  (schéma, plán, mapu) a nabídne úpravy, které k němu patří. Druh jde v okně přepnout ručně; s označeným výřezem se
  posuzuje jen výřez. U fotek se ve stavovém řádku nic nehlásí a nápověda jde vypnout v Nastavení → Prohlížení.
- Převod čar na vektory program zatím neumí a okno to u výkresu říká.
- **Druhé spuštění programu nesmaže rozdělané čtení textu.** Dvojklik na další obrázek dosud při startu vyprázdnil složku
  `Docasne` i s podklady, se kterými první okno zrovna pracovalo. Teď se maže jen to, co zbylo po skončených programech.

## 1.6.0 (2026-12-25)

Samostatně nevyšla, změny jsou součástí 1.7.0.

- **Ukázky** (Nápověda → Ukázky): deset témat po zhruba minutě, dohromady 61 tipů, a jedenáctá volba namíchá 5 až 14 tipů
  náhodně. Ukazatel sám kliká na skutečná tlačítka programu a u každého tipu je vidět klávesa i cesta v nabídce. Hraje se
  v cvičné složce, kterou si program nakreslí a po ukázce smaže, vlastních souborů se nedotkne. Jde zastavit i přeskočit.
- **Úvodní panel nástrojů bez záplavy ikon:** v seznamu 11, v prohlížeči 14 místo 31. Vše ostatní najde Najít funkci
  (Ctrl+Shift+F) a zaškrtnutím „Mít na panelu nástrojů“ se tam připne. Pravé tlačítko na panelu ikonu odebere, plný panel
  jde vrátit v Nastavení → Vzhled.
- **Soubor na obrazovce už není ve Windows zamčený.** Prohlížený TIFF nebo PDF s více stranami, animaci, ikonu
  a nekomprimovaný obrázek dosud nešlo uložit přes sebe, přejmenovat ani smazat, dokud byl načtený v programu. Totéž
  platilo pro ZIP a TAR, jejichž obálka byla v seznamu vidět.
- **Ukládání PNG je u velké fotky třikrát rychlejší** (24 Mpx: 2,9 s místo 9 s, soubor větší o 3 %). Úroveň komprese jde
  zvolit v Uložit jako. Delší ukládání ukazuje přesýpací hodiny.
- Panely Informace a Historie drží velikost a při přepínání se jen schovají. Dřív po druhém otevření fotky zůstala jejich
  lišta záložek viset přes obrázek.
- Titulky panelů jsou bílé na modré, dřív byly černé a špatně čitelné.
- Náhled sešitů XLSX z jiných programů (například z exportů) nezůstane prázdný a čísla mají formát z Excelu: částky bez
  zaokrouhlení, oddělené tisíce, měna, procenta.

## 1.5.1 (2026-12-25)

Samostatně nevyšla, změny jsou součástí 1.7.0.

Nic omylem nepřepsat ani nesmazat. Opravy k prověrce z 24. 12. (15 nálezů) a k jednomu dalšímu, na který se přišlo při opravě.

- **Dávka** nikdy nepřepíše soubor, který sama vyrobila, ani zdroj, který má teprve zpracovat. Přejmenování do řady
  (02 → 03 → 04) proběhne ve správném pořadí a kruh se rozetne dočasným jménem. Vedlejší `.xmp` a poznámka jdou se
  souborem, celou dávku vrátí Ctrl+Z.
- **Soubory s více stranami:** dávka a „Uložit jako“ převedou všechny strany PDF, TIFF a dokumentů (dřív bez varování jen
  první). Otočení v seznamu otočí celý TIFF, PDF, animaci i všechny velikosti ikony.
- **PDF:** uložení otočené strany dřív vyrobilo PDF s jedinou překreslenou stranou. Teď se jen změní údaj o natočení:
  ostatní strany i text zůstanou. Úprava obrazu se do PDF nezapisuje, nabídne se uložení strany jako obrázku.
- **Animace:** upravený snímek nepřepíše celou animaci, uloží se zvlášť.
- **Disk bez Koše** (flashka, karta, síť): Windows by tam mazaly natrvalo. Program soubory přesune do své zálohy a Ctrl+Z
  je vrátí. Trvalé smazání se vždy ptá a výchozí odpověď je Ne.
- **Kopírování a přesun:** složka se do stejnojmenné sloučí soubor po souboru a jde to vrátit; při zrušení se ukáže, co se
  stihlo; „Použít pro všechny“ platí zvlášť pro složky a zvlášť pro soubory a u obou souborů je velikost a čas.
- **Archivy:** jméno souboru mířící mimo cílovou složku (`..`, `C:`) se nerozbalí.
- Zápisy souborů se dokončují až na disku a cíl se vymění naráz; když soubor na chvíli drží antivirus, zkusí se to znovu.
- Vypnutá záloha změn, neuložený obrázek ze schránky, strana kontaktního archu a ztracený EXIF se teď ohlásí.

## 1.5.0 – 2026-12-25

- **Přečíst text (OCR)** (Ctrl+Shift+T; Nástroje): čte sourozenec OCR-boy, PicsViewer ukazuje, co se právě děje – šedé
  řádky čekají, červený rámeček se čte, oranžový bliká při opakovaném čtení, zelená slova jsou jistá, žlutá sporná.
  Vedle běží záznam kroků a co na řádku viděl který motor. Dvě rychlosti: pečlivé (výchozí) a rychlé.
- **Kontrola sporných slov jako Najít/Nahradit:** Enter schválí a skočí na další, F3 další, Ctrl+Enter schválí všechna stejná,
  tlačítka nabízejí jiná možná čtení a hláška vysvětlí, proč je slovo sporné. Kliknutím do obrázku jde opravit každé slovo.
- **Výstup:** Word (sporná slova žlutě a s komentářem), Excel (jen když jsou v dokumentu tabulky, čísla jako čísla), TXT
  a zpráva o čtení ve složce `_PicsViewer\_output` vedle souboru. Originál se nemění, k uložené kontrole jde se vrátit.
- Čte se víc vybraných souborů za sebou; z prohlížeče i jen výběr nebo obrázek s úpravami.
- **Najít funkci** (Ctrl+Shift+F; Nápověda): stačí napsat, co je potřeba („otočit“, „do pdf“, „tapeta“), i bez háčků.
- Zavření okna dřív, než se dodělají miniatury, už nepíše chybu do záznamu.

## 1.4.0 – 2026-12-14

- **Chytrá poznámka k fotce** (Ctrl+N, v prohlížeči N; Obrázek → Hodnocení): textová poznámka k jedné nebo více
  fotkám, uložená jako čitelný text do `_PicsViewer\PracovniPoznamky` ve složce fotky. Fotku pozná podle jména,
  po přejmenování mimo program podle obsahu (SHA-256) a po přeuložení podle obrazu (dHash + datum pořízení); jde se
  souborem při přejmenování, kopii, přesunu i dávce. Ukazuje se ve stavovém řádku (✎) a v panelu Informace;
  uložení i smazání vrátí Ctrl+Z.
- **Digitalizace starých fotek** (Ctrl+Shift+G, Nástroje): na skenu najde všechny fotky (bílé i černé víko skeneru),
  ukáže je červenými očíslovanými rámečky, narovná (natočení ±45°), ořízne a šetrně upraví (jen narovnat / jemně /
  středně / výrazně: úrovně po kanálech, vybledlost, zčásti barevný nádech, u silnějších jemné odšumění). Před / po
  vedle sebe, uložení do PNG, JPEG 95 % 4:4:4 nebo TIFF se zachovaným DPI a profilem ICC; originál skenu se nemění,
  Ctrl+Z uložené fotky odstraní. Používá OpenCV (přibaleno).
## 1.3.1 – 2026-12-13

- **Verze s řadami a iteracemi** (volba Ondřeje 3a): první úprava originálu `Foto_v02.0.jpg`, další úprava téže verze
  `Foto_v02.1.jpg`, `Foto_v02.2.jpg`…, nová úprava z originálu `Foto_v03.0.jpg`. Ze jména je vidět, z čeho verze
  vznikla. Starší `Foto_v02.jpg` z 1.3.0 platí jako `v02.0`.

## 1.3.0 – 2026-12-13

- **Ochrana originálu a verze bez řetězení:** Ctrl+S uloží úpravy jako novou verzi vedle originálu (`Foto_v02.jpg`,
  pak `Foto_v03.jpg` – nikdy `Foto_v02_v02`); originál zůstane nedotčený. Číslo je vždy nejvyšší existující + 1, takže
  smazaná verze se nepřepíše. Přes originál jen vědomě (Soubor → Pokročilé → Uložit přes originál, s potvrzením) nebo
  volbou v Nastavení → Soubory. **Verze souboru** (Shift+V) porovná originál s nejnovějšími verzemi.
- **Před / po (klávesa O, tlačítko v panelu):** příčná čára přes jeden snímek (táhne se myší), pak dva snímky vedle
  sebe, pak vypnuto. Na otevřené verzi `Foto_vNN` porovná s originálem; po ořezu nebo otočení rovnou vedle sebe.
- **Mám problém (Shift+F1, záchranný kruh v panelu):** Co se dělo (hledání v pracovním deníku), Kam zmizel soubor
  (stopa přejmenování, přesunů, verzí a mazání, kde je soubor teď), Vrátit změnu (až po zvolený krok), Stav a úklid
  (velikosti složek, časy startu), Popsat problém (zip s popisem, deníkem a záznamy chyb; nic se neposílá).
- **Pracovní složky s jasnými jmény** vedle programu: `BackUp` (zálohy pro Zpět; dřív `cache\undo`, přesune se samo),
  `PracovniDenik` (den po dni, čitelné v Poznámkovém bloku), `Logy` (chyby, pády, `start.log`), `Archiv` (dny deníku
  starší než 30 dní se sbalí do zipu po měsících), `Docasne` (maže se při startu).
- Čas startu se měří a zapisuje (Logy\start.log, Mám problém → Stav a úklid).

## 1.2.0 – 2026-12-11

- **Hodnocení, barvy a štítky do XMP:** Alt+1…5 hvězdičky (Alt+0 nebo stejná klávesa znovu zruší), Alt+6…9 barevné
  značky, Ctrl+T štítky; i pro víc vybraných souborů. Zapisuje se jako v Lightroomu a Bridge (xmp:Rating, xmp:Label,
  dc:subject) a navíc MicrosoftPhoto:Rating / EXIF Rating pro Průzkumník. JPEG, PNG a WebP beze změny obrazu (jen
  blok XMP), ostatní formáty a RAW do vedlejšího `jméno.xmp`, který jde se souborem při přejmenování, kopii, přesunu
  i mazání. Datum změny souboru zůstává (volba). Zpět/Znovu bez kopie fotky.
- Hvězdičky a barevný pruh na miniaturách, sloupce **Hodnocení** a **Štítky**, sekce v Informacích a ve stavovém řádku,
  řazení podle hodnocení, filtr „Hodnocení: ★★★ a víc / barva…“ a `#štítek` v řádku Filtr.
- **Kontaktní arch** (Ctrl+Shift+K): mřížka miniatur na stránky s popisky, hvězdičkami a záhlavím; živý náhled; tisk,
  PDF nebo obrázky stran.
- **RAR a CBR** jako složky přes nainstalovaný 7-Zip (i RAR5); bez 7-Zipu srozumitelná hláška.
- Uložení upraveného obrázku přes původní soubor zachová hodnocení zapsané po otevření (XMP se bere z disku).
- Skok do oblíbené složky Ctrl+1…9 je teď v kontrole kolizí kláves (dřív mimo registr akcí).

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
