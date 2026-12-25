"""Dávkový převod a přejmenování (jako IrfanView Batch): formát, kvalita, změna velikosti, šablona jmen.

Šablona jména: {jmeno} původní jméno bez přípony, {n} pořadí (s nulami podle počtu), {n:4} čtyřmístně,
{datum} dnešní datum, {porizeno} datum pořízení z EXIF (RRRR-MM-DD_HHMMSS), {s} a {v} šířka a výška.
"""
import datetime
import os
import re
from dataclasses import dataclass, field

from . import fileops, formatdb, imageio, ops, safeio, saveimg


@dataclass
class BatchJob:
    entries: list
    out_dir: str = ''                 # '' = stejná složka jako zdroj
    writer: str | None = 'JPEG'       # None = jen přejmenovat (bez převodu)
    opts: dict = field(default_factory=dict)
    template: str = '{jmeno}'
    resize: dict | None = None        # {'mode': 'long'|'percent'|'box', 'value': .., 'w': .., 'h': .., 'shrink_only': True}
    keep_meta: bool = True
    exif_rotate: bool = True
    overwrite: str = 'rename'         # rename | overwrite | skip
    start: int = 1
    all_pages: bool = True            # PDF, TIFF a dokumenty: všechny strany (jinak jen první)
    edited: dict = field(default_factory=dict)     # {číslo strany: obrázek} – strana upravená v prohlížeči
    notes: list = field(default_factory=list)      # co stojí za zmínku, i když to není chyba


@dataclass
class Step:
    """Plán jednoho souboru: kam půjde a co se stane, když tam už něco je."""
    entry: object
    n: int                            # pořadí pro {n}
    dst: str                          # '' = přeskočí se
    what: str                         # nove | prepise | cislo (přidá (2)) | preskoci | beze_zmeny


def expand_template(tpl, entry, n, total, im=None, taken=''):
    stem = os.path.splitext(entry.name)[0]
    width = max(2, len(str(total + n)))

    def rep(m):
        key, _, arg = m.group(1).partition(':')
        if key == 'jmeno':
            return stem
        if key == 'n':
            return str(n).zfill(int(arg) if arg.isdigit() else width)
        if key == 'datum':
            return datetime.date.today().isoformat()
        if key == 'porizeno':
            try:
                t = datetime.datetime.strptime(taken[:19], '%Y:%m:%d %H:%M:%S')
            except ValueError:
                t = datetime.datetime.fromtimestamp(entry.mtime or 0)
            return t.strftime('%Y-%m-%d_%H%M%S')
        if key in ('s', 'v') and im is not None:
            return str(im.width if key == 's' else im.height)
        return m.group(0)
    name = re.sub(r'\{([a-z]+(?::\d+)?)\}', rep, tpl)
    return re.sub(r'[<>:"/\\|?*]', '_', name).strip() or stem


def _resize(im, spec):
    if not spec:
        return im
    w, h = im.size
    mode = spec.get('mode')
    if mode == 'percent':
        nw, nh = ops.fit_size(w, h, percent=float(spec['value']))
    elif mode == 'long':
        nw, nh = ops.fit_size(w, h, long_side=int(spec['value']))
    else:
        nw, nh = ops.fit_size(w, h, max_w=int(spec['w']), max_h=int(spec['h']))
    if spec.get('shrink_only', True) and (nw >= w or nh >= h):
        return im
    return ops.resize(im, nw, nh, spec.get('filter', 'lanczos'))


class _Names:
    """Hlídá jména jedné dávky: dva výstupy nikdy nedostanou stejné jméno a výstup nepřepíše zdroj, který teprve přijde na řadu."""

    def __init__(self, job, moving=()):
        self.policy = job.overwrite
        self.sources = {safeio.key(e.real) for e in job.entries if not e.inner}
        self.moving = set(moving)                  # zdroje, které se samy přejmenují a jméno uvolní
        self.used = set()

    def target(self, out_dir, name, own=''):
        dst = os.path.join(out_dir, name)
        k, what = safeio.key(dst), 'nove'
        if k in self.used or (k in self.sources and k != own and k not in self.moving):
            dst, what = self._free(out_dir, name), 'cislo'
        elif k not in self.moving and os.path.exists(dst):
            what = {'skip': 'preskoci', 'rename': 'cislo'}.get(self.policy, 'prepise')
            if what == 'preskoci':
                return '', what
            if what == 'cislo':
                dst = self._free(out_dir, name)
        self.used.add(safeio.key(dst))
        return dst, what

    def _free(self, out_dir, name):
        stem, ext = os.path.splitext(name)
        i = 2
        while True:
            p = os.path.join(out_dir, f'{stem} ({i}){ext}')
            if safeio.key(p) not in self.used and not os.path.exists(p):
                return p
            i += 1


def _out_dir(job, e):
    return job.out_dir or os.path.dirname(e.real)


def _in_place(job, e):
    """Čisté přejmenování ve složce zdroje (jinak se kopíruje)."""
    return job.writer is None and not e.inner and safeio.key(_out_dir(job, e)) == safeio.key(os.path.dirname(e.real))


def plan(job: BatchJob, progress=None):
    """Co dávka udělá, ještě než začne: seznam Step. Podle téhož plánu se pak opravdu přejmenovává."""
    total, raw = len(job.entries), []
    for i, e in enumerate(job.entries):
        if progress and progress(i, total, e.name) is False:
            raise fileops.Cancelled()
        n = job.start + i
        taken = ''
        if '{porizeno}' in job.template and e.fmt and e.fmt.read == 'pil':
            taken = imageio.probe(e).get('taken', '')
        ext = os.path.splitext(e.name)[1] if job.writer is None else formatdb.default_ext(formatdb.by_writer(job.writer))
        raw.append((e, n, _out_dir(job, e), expand_template(job.template, e, n, total, None, taken) + ext))
    keep = {safeio.key(e.real) for e, _n, d, name in raw if _in_place(job, e) and os.path.join(d, name) == e.real}
    moving = {safeio.key(e.real) for e, *_ in raw if _in_place(job, e)} - keep
    names, steps = _Names(job, moving), []
    names.used |= keep
    for e, n, d, name in raw:
        own = safeio.key(e.real) if not e.inner else ''
        if own in keep:
            steps.append(Step(e, n, e.real, 'beze_zmeny'))
            continue
        dst, what = names.target(d, name, own)
        steps.append(Step(e, n, dst, what))
    return steps


def run(job: BatchJob, progress=None, rec=None):
    """Provede dávku. progress(i, total, jméno) -> False = zrušit. Vrátí (výstupy, chyby)."""
    if job.writer is None:
        return _run_rename(job, progress, rec)
    outputs, errors, names = [], [], _Names(job)
    total = len(job.entries)
    for i, e in enumerate(job.entries):
        if progress and progress(i, total, e.name) is False:
            errors.append('Zrušeno uživatelem.')
            break
        try:
            os.makedirs(_out_dir(job, e), exist_ok=True)
            outputs += _convert(job, e, i, total, names, rec)
        except Exception as ex:   # noqa: BLE001 – jedna vadná položka nezastaví dávku
            errors.append(f'{e.name}: {ex}')
    return outputs, errors


def _convert(job, e, i, total, names, rec):
    fmt = formatdb.by_writer(job.writer)
    own = safeio.key(e.real) if not e.inner else ''
    doc = imageio.open_doc(e)
    try:
        taken = imageio.exif_taken(doc._pil) if doc._pil is not None else ''
        many = job.all_pages and doc.pages > 1 and not doc.animated
        if doc.pages > 1 and not many:
            job.notes.append(f'{e.name}: převeden jen první {"snímek animace" if doc.animated else "list"} (celkem {doc.pages})')

        def page(no):
            im = job.edited.get(no)
            return _resize(im if im is not None else imageio.render(doc, no, exif_rotate=job.exif_rotate), job.resize)

        def target(im, suffix=''):
            name = expand_template(job.template, e, job.start + i, total, im, taken) + suffix + formatdb.default_ext(fmt)
            dst, _what = names.target(_out_dir(job, e), name, own)
            if dst and rec is not None:
                rec.will_write(dst)
            return dst
        first = page(0)
        if many and job.writer in saveimg.MULTIPAGE:
            dst = target(first)
            if dst:
                saveimg.save_pages((first if k == 0 else page(k) for k in range(doc.pages)), dst, job.writer, job.opts,
                                   job.keep_meta)
            return [dst] if dst else []
        out = []
        for k in range(doc.pages if many else 1):
            im = first if k == 0 else page(k)
            dst = target(im, f'_s{k + 1:0{max(2, len(str(doc.pages)))}d}' if many else '')
            if dst:
                saveimg.save(im, dst, job.writer, job.opts, job.keep_meta, pixels_oriented=job.exif_rotate, durable=False)
                out.append(dst)
        return out
    finally:
        doc.close()


def _run_rename(job, progress, rec):
    outputs, errors = [], []
    steps = plan(job)
    todo = []                          # přejmenování na místě: [krok, současná cesta]
    for i, st in enumerate(steps):
        if st.what == 'beze_zmeny':
            outputs.append(st.dst)
        elif not st.dst:
            continue
        elif _in_place(job, st.entry):
            todo.append([st, st.entry.real])
        else:
            if progress and progress(i, len(steps), st.entry.name) is False:
                errors.append('Zrušeno uživatelem.')
                return outputs, errors
            try:
                os.makedirs(os.path.dirname(st.dst), exist_ok=True)
                fileops.copy_one(st.entry, st.dst, rec)
                outputs.append(st.dst)
            except OSError as ex:
                errors.append(f'{st.entry.name}: {ex.strerror or ex}')
    _rename_in_place(todo, job, progress, rec, outputs, errors)
    return outputs, errors


def _rename_in_place(todo, job, progress, rec, outputs, errors):
    """Přejmenuje v pořadí, kdy je cíl volný (02 → 03 dřív než 01 → 02). Kruh (01 ⇄ 02) rozetne dočasné jméno."""
    total, count = len(todo), 0
    while todo:
        busy = {safeio.key(src) for _st, src in todo}
        ready = [t for t in todo if safeio.key(t[0].dst) not in busy or safeio.key(t[0].dst) == safeio.key(t[1])]
        if not ready:
            t = todo[0]
            tmp = os.path.join(os.path.dirname(t[1]), fileops.unique_name(os.path.dirname(t[1]), '~pv_' + os.path.basename(t[1])))
            try:
                fileops.move_one(t[1], tmp, rec)
                t[1] = tmp
            except OSError as ex:
                errors.append(f'{t[0].entry.name}: {ex.strerror or ex}')
                todo.remove(t)
            continue
        for t in ready:
            todo.remove(t)
            st, src = t
            if progress and progress(count, total, st.entry.name) is False:
                errors.append('Zrušeno uživatelem.')
                _put_back([t] + todo, rec)
                return
            count += 1
            try:
                dst = st.dst
                if os.path.exists(dst) and st.what != 'prepise' and safeio.key(dst) != safeio.key(src):
                    dst = os.path.join(os.path.dirname(dst), fileops.unique_name(os.path.dirname(dst), os.path.basename(dst)))
                fileops.move_one(src, dst, rec)
                outputs.append(dst)
            except OSError as ex:
                errors.append(f'{st.entry.name}: {ex.strerror or ex}')


def _put_back(rest, rec):
    """Po zrušení nesmí nikde zůstat dočasné jméno."""
    for st, src in rest:
        if src != st.entry.real and not os.path.exists(st.entry.real):
            fileops.move_one(src, st.entry.real, rec)
