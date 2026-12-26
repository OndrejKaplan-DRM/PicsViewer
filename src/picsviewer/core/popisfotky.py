"""Popis a datum do hotové fotky ve složce. Obraz se nečte ani nepřekóduje, mění se jen popisná pole souboru (`inplace`).

Programy si popis opisují na víc míst: EXIF čte Průzkumník, XMP většina ostatních, někde je i v komentáři. Nový text proto
dostanou všechna místa, kde byl ten dosavadní, jinak by jiný program dál ukazoval starý. Název nebo komentář, který říká něco
jiného, zůstane, stejně jako údaje mikroskopů a map uložené v popisu TIFF. Datum, které se nezměnilo, se nepřepisuje.

Kam se do souboru psát nedá (RAW, PSD a další) nebo když to tak chce nastavení, jde popis do souboru .xmp vedle fotky.
"""
import os
import re
import struct
from dataclasses import dataclass, replace

from . import iim, imageio, inplace, photoinfo, popis, safeio, xmpmeta

SAID = xmpmeta.SAID
TEXT, TITLE, COMMENT = 'ifd0:270', 'ifd0:40091', 'ifd0:40092'       # popis EXIF, název a komentář z Průzkumníku
VERSION, TAKEN, SCANNED = 'exif:36864', 'exif:36867', 'exif:36868'   # verze EXIF, kdy fotka vznikla, kdy se digitalizovala
ZONE, FRACTION, USER = 'exif:36881', 'exif:37521', 'exif:37510'      # časové pásmo a zlomek vteřiny k datu, komentář fotoaparátu
SHOT = ('exif:33434', 'exif:33437')                                # doba expozice a clona: zapisuje je foťák, skener ne
COPY = '{http://ns.adobe.com/tiff/1.0/}ImageDescription'             # opis popisu EXIF v XMP
IPTC, IPTC_TIFF, COMMENTS = 'iptc', f'ifd0:{photoinfo.IPTC}', 'comments'   # údaje starších programů: IPTC v JPEG a v TIFF, komentáře JPEG
BLOCK, MADE = 'block', 'made'                                      # má soubor údaje EXIF? datum vzniku v textu PNG
CREATED = '{http://ns.adobe.com/xap/1.0/}CreateDate'                # kdy vznikl soubor nebo sken, protějšek SCANNED
KEYS = (TEXT, TITLE, COMMENT, VERSION, TAKEN, SCANNED, ZONE, FRACTION, USER, *SHOT, COPY, IPTC, IPTC_TIFF, COMMENTS, BLOCK, MADE, CREATED,
        *SAID.values())
LOOSE = ('.png', '.webp')                                          # EXIF mít nemusí a nezakládá se v nich, stačí XMP

WHOLE = re.compile(r'\d{4}(:\d\d){2} \d\d(:\d\d){2}')               # okamžik v EXIF


@dataclass(frozen=True)
class Said:
    """Co je k fotce napsané, rozdělené do políček okna. `camera` je celý okamžik z foťáku, políčko Kdy je pak prázdné."""
    who: str = ''
    when: str = ''
    camera: str = ''
    text: str = ''                                                  # popis vcelku

    @property
    def empty(self):
        return not (self.who or self.when)


def read(entry):
    """Popis a datum fotky v seznamu."""
    found = popis.Found()
    if entry.fmt is not None and entry.fmt.read in ('pil', 'pilwin', 'pilgs'):
        try:
            with safeio.reading(entry.real), imageio.header(entry) as im:
                found = popis.of(entry.real, im)
        except (OSError, ValueError, SyntaxError, struct.error):     # vadný obrázek: popis může mít aspoň vedle
            found = popis.of(entry.real)
    else:
        found = popis.of(entry.real)
        if entry.fmt is not None and entry.fmt.read == 'raw' and not found.day:
            found = replace(found, day=inplace.raw_taken(entry.real))
    return Said(*popis.parted(found.text, found.sure), '' if found.sure else found.day, found.text)


def lacks(entry, said, key):
    """Chybí u fotky popis (`who`) nebo datum (`when`), takže se smí doplnit stejný jako u ostatních? Snímek RAW datum má vždycky,
    i když ho program neumí přečíst."""
    return not getattr(said, key) and not (key == 'when' and (said.camera or entry.fmt.cat == 'raw'))


def fits(path, mode='embed'):
    """Jde popis přímo do souboru? Jinak bude v souboru .xmp vedle."""
    return mode == 'embed' and os.path.splitext(path)[1].lower() in inplace.EXTS


def write(path, was, who, when, mode='embed', keep_mtime=True, rec=None):
    """Zapíše, co se proti `was` změnilo. Vrací soubory, do kterých se psalo; prázdné = nic nového. `rec` je zapisovač deníku."""
    who, when = popis.tidy(who), popis.tidy(when)
    if (who, when) == (was.who, was.when):
        return []
    text, day = popis.caption(who, when), popis.when(when)[0]
    new = {}
    if text != was.text:
        new['text'] = text
    if _day(day) != _day(popis.when(was.when)[0]):
        new['day'] = day
    done, side = [], xmpmeta.find_sidecar(path)
    if new and fits(path, mode):
        try:
            _inside(path, new, keep_mtime, rec)
            done.append(path)
        except (xmpmeta.TooBig, ValueError, struct.error):           # nezvyklá stavba souboru: popis půjde vedle
            pass
    if new and (not done or (side and popis.beside(path) != popis.Found())):
        done.append(_beside(path, side, new, rec))
    return done


def _day(day):
    return day and (day.exif, day.iso)


def _inside(path, new, keep_mtime, rec):
    now, ext = inplace.get(path, KEYS), os.path.splitext(path)[1].lower()
    fields = {k: v for k, v in _changes(now, new, ext == '.png', ext in LOOSE).items() if v != now[k]}
    if ext in LOOSE and not now[BLOCK]:
        fields = {k: v for k, v in fields.items() if k.startswith('{') or k == MADE}
    if not fields:
        return
    if rec is not None:
        rec.will_touch(path)
    inplace.put(path, fields, keep_mtime)
    if rec is not None:
        rec.meta(path, {k: now[k] for k in fields}, inplace.get(path, fields), keep_mtime)


def _beside(path, side, new, rec):
    """Vedlejší soubor .xmp. Nový převezme, co o fotce říká sám soubor, protože má při čtení přednost."""
    dest = side or xmpmeta.sidecar(path)
    if side:
        with open(side, 'rb') as fh:
            packet = fh.read()
    else:
        packet = xmpmeta.embedded_packet(path)
    now = xmpmeta.properties(packet, SAID.values())
    packet = xmpmeta.with_properties(packet, {k: v for k, v in _changes(now, new, True).items() if k.startswith('{')})
    if rec is not None:
        rec.will_write(dest)
    safeio.write_bytes(dest, packet or xmpmeta.build_packet(b''))
    return dest


# ---------- co se v souboru změní ----------
def said(now, key):
    """Text jednoho pole, ať ho zapsal jakýkoli program."""
    v = now.get(key)
    if not v or key.startswith('{'):
        return xmpmeta.phrase(v)
    if key in (IPTC, IPTC_TIFF):
        return next((photoinfo.text(t) for part, field, t, _ in iim.items(_old(now, key))[0] if (part, field) == (2, iim.CAPTION)), '')
    if key == COMMENTS:
        return photoinfo.text(bytes.fromhex(v[-1][1]))
    return photoinfo.text(bytes.fromhex(v[1]), int(key.partition(':')[2]))


def _old(now, key):
    """Bajty starších údajů IPTC."""
    return bytes.fromhex(now[key][key == IPTC_TIFF])


def _older(now, *fields):
    """Údaje IPTC bez těchto polí. Znakovou sadu mají neurčitou, nové texty proto patří jen do EXIF a XMP."""
    out = {}
    for key in (IPTC, IPTC_TIFF):
        if now.get(key):
            raw = iim.without(_old(now, key), fields)
            if raw != _old(now, key):
                out[key] = [now[key][0], raw.hex()] if key == IPTC_TIFF else [raw.hex(), now[key][1] and iim.digest(raw).hex()]
    return out


def _changes(now, new, png, loose=False):
    """Pole, která se mají změnit: {pole: hodnota nebo None}. V PNG patří popis jen do XMP, víc Průzkumník nečte ani nemění."""
    out = {}
    if 'text' in new:
        out |= _texts(now, new['text'], png)
    if 'day' in new:
        out |= _dates(now, new['day']) | (_more_dates(now, new['day']) if loose else {})
    return out


def _texts(now, text, png):
    there = {k: popis.human(said(now, k)) for k in (SAID['text'], SAID['own'], SAID['title'], TEXT, TITLE, SAID['comment'], COMMENT, USER,
                                                    IPTC, IPTC_TIFF, COMMENTS, COPY)}
    old = next(filter(None, there.values()), '')
    same = [k for k, t in there.items() if old and t == old]
    out = {k: None for k in same if k not in (IPTC, IPTC_TIFF)}      # opisy starého textu: nový dostanou níže, nebo zmizí
    out |= _older(now, iim.CAPTION) if IPTC in same or IPTC_TIFF in same else {}
    if text:
        out[SAID['text']] = xmpmeta.phrased(SAID['text'], now.get(SAID['text']), text)
        out |= {k: xmpmeta.phrased(k, now[k], text) for k in (SAID['own'], SAID['title']) if k in same}
    if not png:
        if not popis.MACHINE.match(said(now, TEXT)):
            out[TEXT] = _ascii(text)
        for key in (TITLE, COMMENT):
            if key in same or (key == TITLE and not there[key]):
                out[key] = _wide(text)
    return out


def _dates(now, day):
    out = dict.fromkeys((TAKEN, ZONE, FRACTION, SAID['created'], SAID['taken'])) | _older(now, iim.DAY, iim.HOUR)
    if day is None:
        if any(now.get(k) for k in SHOT) and WHOLE.fullmatch(said(now, SCANNED)):
            out[TAKEN] = _ascii(said(now, SCANNED))                  # smazané datum: platí zase to, které zapsal foťák
        return out
    old = said(now, TAKEN)
    out[TAKEN] = _ascii(day.exif)
    out[SAID['created']] = xmpmeta.phrased(SAID['created'], now.get(SAID['created']), day.iso)
    out[SAID['taken']] = xmpmeta.phrased(SAID['taken'], now.get(SAID['taken']), day.exif[:10].replace(':', '-') + 'T' + popis.NOON)
    if not said(now, SCANNED) and WHOLE.fullmatch(old) and not popis.known(said(now, SAID['created']), old):
        out[SCANNED] = _ascii(old)                                   # okamžik z foťáku nebo ze skeneru se neztratí
    if not said(now, VERSION):
        out[VERSION] = [inplace.UNDEFINED, b'0232'.hex()]
    return out


def _more_dates(now, day):
    """PNG a WebP: text PNG „Creation Time“ má v Průzkumníku přednost před XMP, ukazoval by tedy dál staré datum."""
    out = {MADE: [inplace.made(now[MADE][0][0], day.exif)] if day and now[MADE] else None}
    moment = xmpmeta.phrase(now[SAID['taken']]) or _made(now)
    old = popis.whole(moment)
    if day and old and not now[CREATED] and not popis.known(said(now, SAID['created']), old):
        out[CREATED] = moment                                        # okamžik z foťáku nebo ze skeneru se neztratí
    return out


def _made(now):
    """Datum z textu PNG „Creation Time“ zapsané jako v XMP. Jen tvar, který čte i Průzkumník, jiný se nechá být."""
    m = re.search(rb'Creation Time\0(\d{4}):(\d\d):(\d\d) (\d\d:\d\d:\d\d)', bytes.fromhex(now[MADE][0][1])) if now[MADE] else None
    return '{}-{}-{}T{}'.format(*(x.decode() for x in m.groups())) if m else ''


def _ascii(text):
    return [inplace.ASCII, (text.encode('utf-8', 'ignore') + b'\0').hex()] if text else None


def _wide(text):
    return [inplace.BYTE, (text.encode('utf-16-le', 'ignore') + b'\0\0').hex()] if text else None
