"""Dávkový převod a přejmenování (jako IrfanView Batch): formát, kvalita, změna velikosti, šablona jmen.

Šablona jména: {jmeno} původní jméno bez přípony, {n} pořadí (s nulami podle počtu), {n:4} čtyřmístně,
{datum} dnešní datum, {porizeno} datum pořízení z EXIF (RRRR-MM-DD_HHMMSS), {s} a {v} šířka a výška.
"""
import datetime
import os
import re
from dataclasses import dataclass, field

from . import formatdb, imageio, ops, saveimg, vfs
from .fileops import unique_name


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


def run(job: BatchJob, progress=None, rec=None):
    """Provede dávku. progress(i, total, jméno) -> False = zrušit. Vrátí (výstupy, chyby)."""
    outputs, errors = [], []
    total = len(job.entries)
    for i, e in enumerate(job.entries):
        if progress and progress(i, total, e.name) is False:
            errors.append('Zrušeno uživatelem.')
            break
        try:
            out_dir = job.out_dir or os.path.dirname(e.real if not e.inner else e.real)
            os.makedirs(out_dir, exist_ok=True)
            if job.writer is None:
                outputs.append(_rename_only(job, e, i, total, out_dir, rec))
                continue
            doc = imageio.open_doc(e)
            try:
                im = imageio.render(doc, 0, exif_rotate=job.exif_rotate)
                taken = imageio.exif_taken(doc._pil) if doc._pil is not None else ''
            finally:
                doc.close()
            im = _resize(im, job.resize)
            fmt = formatdb.by_writer(job.writer)
            name = expand_template(job.template, e, job.start + i, total, im, taken) + formatdb.default_ext(fmt)
            dst = _target(out_dir, name, job.overwrite)
            if dst is None:
                continue
            if rec is not None:
                rec.will_write(dst)
            saveimg.save(im, dst, job.writer, job.opts, job.keep_meta, pixels_oriented=job.exif_rotate)
            outputs.append(dst)
        except Exception as ex:   # noqa: BLE001 – jedna vadná položka nezastaví dávku
            errors.append(f'{e.name}: {ex}')
    return outputs, errors


def _target(out_dir, name, policy):
    dst = os.path.join(out_dir, name)
    if os.path.exists(dst):
        if policy == 'skip':
            return None
        if policy == 'rename':
            dst = os.path.join(out_dir, unique_name(out_dir, name))
    return dst


def _rename_only(job, e, i, total, out_dir, rec=None):
    taken = ''
    if e.fmt and e.fmt.read == 'pil':
        taken = imageio.probe(e).get('taken', '')
    name = expand_template(job.template, e, job.start + i, total, None, taken) + os.path.splitext(e.name)[1]
    if e.inner:
        dst = _target(out_dir, name, job.overwrite)
        if dst:
            if rec is not None:
                rec.will_write(dst)
            with open(dst, 'wb') as fh:
                fh.write(vfs.read_bytes(e))
        return dst
    dst = os.path.join(out_dir, name)
    if os.path.normcase(os.path.abspath(dst)) == os.path.normcase(os.path.abspath(e.real)):
        return dst
    dst = _target(out_dir, name, job.overwrite)
    if dst:
        from .fileops import carry_note, carry_sidecars
        from .xmpmeta import companions
        sides = companions(e.real)
        if job.out_dir and os.path.normcase(os.path.abspath(job.out_dir)) != os.path.normcase(os.path.dirname(os.path.abspath(e.real))):
            import shutil
            if rec is not None:
                rec.will_write(dst)
            shutil.copy2(e.real, dst)
        else:
            if os.path.exists(dst):
                if rec is not None:
                    rec.will_write(dst)
                os.remove(dst)
            os.rename(e.real, dst)
            if rec is not None:
                rec.moved(e.real, dst)
        carry_sidecars(sides, e.real, dst, os.path.exists(e.real) is False, rec)
        carry_note(e.real, dst, os.path.exists(e.real) is False, rec)
    return dst
