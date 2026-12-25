"""Popis a datum fotky: co člověk napíše („děda u řeky“, „léto 1974“), co se z toho zapíše do souboru a jak se to přečte zpátky.

U starých fotek bývá datum známé jen zhruba, programy ale řadí fotky podle úplného dne. Do souboru proto jde dvojí údaj:
do EXIF celý den, u roku nebo ročního období doplněný (okno předem ukáže, jaký), a do XMP a do popisu jen to, co je opravdu
známé. Karta Informace podle toho pozná, že den je doplněný, a neukáže ho jako skutečný.
"""
import datetime
import re
import unicodedata
from dataclasses import dataclass
from xml.sax.saxutils import escape, quoteattr

from PIL import Image

from . import photoinfo, xmpmeta

NOON = '12:00:00'                                                 # hodina, kterou program doplní ke dni
OLDEST, LONGEST = 1826, 500                                       # rok nejstarší fotografie; nejdelší text jednoho políčka
MONTHS = ('led(?:en|na|nu)', 'unora?u?', 'brez(?:en|na|nu)', 'dub(?:en|na|nu)', 'kvet(?:en|na|nu)', 'cerv(?:en|na|nu)', 'cerven(?:ec|ce|ci)',
          'srp(?:en|na|nu)', 'zari', 'rij(?:en|na|nu)', 'listopadu?', 'prosin(?:ec|ce|ci)')
MONTH_NAMES = ('leden', 'únor', 'březen', 'duben', 'květen', 'červen', 'červenec', 'srpen', 'září', 'říjen', 'listopad', 'prosinec')
# období: vzor, na který den se fotka zařadí, a jestli je tím měsíc opravdu známý
SEASONS = ((r'jar(?:o|a|e|ni)', (4, 1), False), (r'let(?:o|a|e|ni)', (7, 1), False), (r'prazdnin\w*', (7, 1), False),
           (r'podzim\w*', (10, 1), False), (r'zim(?:a|e|u|y|ni)', (1, 1), False), (r'velikono\w*', (4, 1), False), (r'mikulas\w*', (12, 6), True),
           (r'stedr\w* (?:den|dne|vecer)', (12, 24), True), (r'vanoc\w*', (12, 24), True), (r'silvestr\w*', (12, 31), True),
           (r'nov(?:y|eho) rok\w*', (1, 1), True))
TENS = {'dvacat': 20, 'tricat': 30, 'ctyricat': 40, 'padesat': 50, 'sedesat': 60, 'sedmdesat': 70, 'osmdesat': 80, 'devadesat': 90}
PARTS = (('zacat|pocat', 0), ('polovin|pulk', 5), ('konec|konce|koncem', 8))
SEP, YEAR = r'\s*[./-]\s*', r'(?<!\d)(1[89]\d\d|20\d\d)(?!\d)'
FROM_TO = r'(?<!\d)(\d{1,2})\s*\.?(?:\s*(\d{1,2})\s*\.(?:\s*(\d{4}))?)?\s*-\s*\d{1,2}\s*\.\s*(\d{1,2})\s*\.\s*(\d{4})(?!\d)'
# co si do popisu píšou foťáky a programy samy
JUNK = re.compile(r'digital camera|^sony dsc|^dcim|exif_jpeg|jpeg_picture|^default$|^untitled$|^image description$|jpeg|quality ?=|created with|'
                  r'written by|photoshop|applemark|acd systems|lead tech|^lavc|ulead|software|https?://', re.I)


@dataclass(frozen=True)
class When:
    """Datum, jak ho program pochopil. `month` a `day` jsou 0, když nejsou známé; `place` je den, na který se fotka zařadí."""
    year: int
    month: int = 0
    day: int = 0
    place: tuple = (1, 1)
    plain: bool = True                                            # text neříká nic navíc: samotné datum

    @property
    def exif(self):
        """Poledne: posun časového pásma v jiném programu pak nezmění den ani rok."""
        return f'{self.year:04d}:{self.place[0]:02d}:{self.place[1]:02d} {NOON}'

    @property
    def iso(self):
        return f'{self.year:04d}' + (f'-{self.month:02d}' if self.month else '') + (f'-{self.day:02d}' if self.day else '')

    @property
    def czech(self):
        return f'{self.place[1]}. {self.place[0]}. {self.year}'


# ---------- co uživatel napsal ----------
def tidy(text):
    """Jeden řádek bez neviditelných znaků (vložený text může nést cokoli)."""
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in str(text)).split())[:LONGEST].strip()


def _plain(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower()) if not unicodedata.combining(c)).replace('–', '-').replace('—', '-')


def when(text, today=None):
    """(datum nebo None, proč ne). Nerozpoznaný text se nezahodí, jen se nedá použít jako datum."""
    t, today = _plain(tidy(text)), today or datetime.date.today()
    if not t:
        return None, ''
    year, month, day, place, used = _read(t, today)
    if year is None:
        return None, 'Rok napište čtyřmi číslicemi.' if used else 'Rok z toho není poznat.'
    try:
        date = datetime.date(year, *place)
    except ValueError:
        return None, 'Takové datum v kalendáři není.'
    if date > today:
        return None, 'To datum teprve bude.'
    if year < OLDEST:
        return None, 'Tehdy ještě fotky nebyly.'
    rest = t[:used[0]] + ' ' + t[used[1]:]
    return When(year, month, day, place, not re.search(r'[a-z0-9]', rest)), ''


def _century(two, today):
    """Rok ze dvou číslic, jen když nemůže být z tohoto století."""
    y = int(two)
    return 1900 + y if y > today.year % 100 else None


def _read(t, today):
    """(rok, měsíc, den, den k zařazení, kde to v textu je). Rok None + místo = rok jen dvěma číslicemi, které mohou být i z 21. století."""
    m = re.search(FROM_TO, t)                                                                                    # 1.-15. 7. 1974, 30. 6. - 14. 7. 1974
    if m:
        day, month, year, last, end = (int(g) if g else 0 for g in m.groups())
        same = month in (0, last) and year in (0, end)
        return year or end, last if same else 0, 0, (month or last, day), m.span()
    m = re.search(r'(?<!\d)(\d{4})' + SEP + r'(\d{1,2})' + SEP + r'(\d{1,2})(?!\d)', t)                            # 1968-12-24
    if m:
        return int(m[1]), int(m[2]), int(m[3]), (int(m[2]), int(m[3])), m.span()
    m = re.search(r'(?<!\d)(\d{1,2})' + SEP + r'(\d{1,2})' + SEP + r"'?(\d{4}|\d\d)(?!\d)", t)                     # 24. 12. 1968, 24.12.68
    if m:
        year = int(m[3]) if len(m[3]) == 4 else _century(m[3], today)
        return year, int(m[2]), int(m[1]), (int(m[2]), int(m[1])), m.span()
    year, span = _year(t, today)
    for i, name in enumerate(MONTHS, 1):                                                                         # 24. prosince 1968, červenec 1974
        m = re.search(r'(?:(?<!\d)(\d{1,2})\s*\.?\s*)?\b' + name + r'\b', t)
        if m and span:
            day = int(m[1]) if m[1] and not (m.start(1) <= span[0] < m.end(1)) else 0
            return year, i, day, (i, day or 1), _join(t, m.span(), span)
    m = re.search(r'(?<![\d./-])(\d{1,2})\s*[./]\s*(\d{4})(?!\d)', t) or re.search(r'(?<!\d)(\d{4})-(\d\d)(?!\d)', t)   # 7/1974, 1974-07
    if m:
        a, b = int(m[1]), int(m[2])
        year_, month = (a, b) if a > 99 else (b, a)
        if 1 <= month <= 12:
            return year_, month, 0, (month, 1), m.span()
    m = re.search(r'(?<![\d./-])(\d{1,2})\s*/\s*(\d\d)(?![\d./])', t)                                             # 7/74
    if m and 1 <= int(m[1]) <= 12:
        return _century(m[2], today), int(m[1]), 0, (int(m[1]), 1), m.span()
    for name, place, known in SEASONS:                                                                           # léto 1974, Vánoce 1968
        m = re.search(r'\b(?:' + name + r')\b', t)
        if m and span and not _decade(t):
            return year, place[0] if known else 0, 0, place, _join(t, m.span(), span)
    return year, 0, 0, (1, 1), span


def _join(t, a, b):
    """Obě části data jako jeden kus, když mezi nimi nic není („léto 1974“); jinak jen rok a zbytek zůstane v popisu."""
    a, b = sorted((a, b))
    return (a[0], b[1]) if not re.search(r'[a-z0-9]', t[a[1]:b[0]]) else b


def _year(t, today):
    """(rok, místo v textu). „50. léta“ je rok 1950, „konec 60. let“ 1968."""
    m = re.search(YEAR, t)
    if m:
        return int(m[1]), m.span()
    d = _decade(t)
    if d:
        return d
    m = [*re.finditer(r"(?<![\d.])'?(\d\d)(?![\d.])", t)][-1:]
    return (_century(m[0][1], today), m[0].span()) if m else (None, None)


def _decade(t):
    m = re.search(r'(?<!\d)(\d0)(?:\.\s*let(?:a|ech)?|\s*let(?:a|ech))\b', t)                                       # „40 let“ je výročí
    if m:
        year = 1900 + int(m[1])
    else:
        m = re.search(r'\b(' + '|'.join(TENS) + r')\w*\s+let(?:a|ech)?\b|\bleta?\s+(' + '|'.join(TENS) + r')\w*', t)
        if not m:
            return None
        year = 1900 + TENS[m[1] or m[2]]
    return year + next((k for name, k in PARTS if re.search(r'\b(?:' + name + ')', t)), 0), m.span()


def caption(who, text):
    """Popis do souboru. Datum v něm je, jen když ho strojový údaj neumí vyjádřit přesně („léto 1974“) nebo text říká něco navíc."""
    who, text = tidy(who), tidy(text)
    w = when(text)[0]
    if not text or (w is not None and w.day and w.plain) or _plain(text) in _plain(who):
        return who
    return f'{who}, {text}' if who else text


# ---------- zápis ----------
XMP = ('<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>\n<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="' + xmpmeta.RDF + '">'
       '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/"{date}>'
       '{text}</rdf:Description></rdf:RDF></x:xmpmeta>\n<?xpacket end="w"?>')
XMP_TEXT = '<dc:description><rdf:Alt><rdf:li xml:lang="x-default">{}</rdf:li></rdf:Alt></dc:description>'


def facts(who, text, scanned=''):
    """Údaje do `Image.info` nového souboru: EXIF (čte ho Průzkumník i foťákové programy) a XMP. Prázdné, když není co zapsat."""
    about, w = caption(who, text), when(text)[0]
    if not about and w is None:
        return {}
    ex = Image.Exif()
    part = ex.get_ifd(photoinfo.EXIF_IFD)
    part[0x9000] = b'0232'
    if about:
        ex[0x010E] = photoinfo.utf8(about)
        ex[0x9C9B] = about.encode('utf-16-le', 'ignore') + b'\0\0'                 # název v Průzkumníku, háčky v něm čte spolehlivě
    if w is not None:
        part[0x9003] = w.exif
        if scanned:                                               # samotné datum skenu by Průzkumník ukázal jako datum fotky
            part[0x9004] = scanned
    packet = XMP.format(date=f' photoshop:DateCreated={quoteattr(w.iso)}' if w else '', text=XMP_TEXT.format(escape(about)) if about else '')
    return {'exif': photoinfo.exif_bytes(ex), 'xmp': packet.encode('utf-8', 'ignore')}


# ---------- čtení ----------
def read(im):
    """(popis, datum tak přesně, jak je známé) z otevřeného obrázku, ať ho popsal jakýkoli program: XMP, EXIF, IPTC."""
    text, created = xmpmeta.about(_packet(im))
    ex = photoinfo.exif_of(im)
    part = ex.get_ifd(photoinfo.EXIF_IFD)
    if not text:
        tags = [(ex.get(tag), tag) for tag in (0x010E, 0x9C9B, 0x9C9C)] + [(part.get(photoinfo.USER_COMMENT), photoinfo.USER_COMMENT)]
        found = [photoinfo.text(*pair) for pair in tags] + photoinfo.iptc(im).get(120, []) + [photoinfo.text(im.info.get('comment'))]
        text = next((t for t in found if t and '\ufffd' not in t and not re.search(r'[\x00-\x08\x0e-\x1f]', t) and not JUNK.search(t)), '')
    return text, known(created, photoinfo.text(part.get(0x9003)))


def beside(path):
    """Popis z vedlejšího souboru .xmp (fotky RAW a formáty, do kterých se údaje nezapisují)."""
    side = xmpmeta.find_sidecar(path)
    try:
        with open(side, 'rb') as fh:
            return xmpmeta.about(fh.read())[0]
    except OSError:
        return ''


def _packet(im):
    return im.info.get('xmp') or im.info.get(photoinfo.XMP_TEXT) or ''


def known(created, taken):
    """Co je z data opravdu známé: „1974“, „červenec 1974“ nebo „24. 12. 1968“. Prázdné, když EXIF říká i hodinu nebo jiný den."""
    m = re.fullmatch(r'(\d{4})(?:-(\d\d))?(?:-(\d\d))?', created)
    if not m or not 1 <= int(m[2] or 1) <= 12 or (taken and taken[:19] != taken[:11] + NOON) or not taken.startswith(created.replace('-', ':')[:len(taken)]):
        return ''
    return f'{int(m[3])}. {int(m[2])}. {m[1]}' if m[3] else f'{MONTH_NAMES[int(m[2]) - 1]} {m[1]}' if m[2] else m[1]


def taken(im):
    """Datum pořízení pro seznam: hodnota z EXIF, za svislou čarou to, co je z ní opravdu známé."""
    ex = im.getexif()
    day = photoinfo.text(ex.get_ifd(photoinfo.EXIF_IFD).get(0x9003) or ex.get(0x0132))
    sure = known(xmpmeta.about(_packet(im))[1], day) if day.endswith(NOON) else ''
    return f'{day}|{sure}' if sure else day
