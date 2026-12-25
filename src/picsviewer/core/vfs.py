"""Virtuální souborový systém: běžné složky a archivy (ZIP, 7z, TAR) procházené jako složky.

Cesta do archivu se zapisuje jako v Total Commanderu: C:\\Foto\\dovolena.zip\\den1\\IMG_001.jpg.
"""
import io
import os
import re
import stat
import tarfile
import threading
import zipfile
from dataclasses import dataclass
from functools import lru_cache

from . import formatdb

ARCHIVE_EXTS = formatdb.known_exts({'archive'}) | set(formatdb.COMPOUND_EXTS)
_WIN = os.name == 'nt'
_HIDDEN = 0x2 | 0x4  # FILE_ATTRIBUTE_HIDDEN | SYSTEM


@dataclass
class Entry:
    name: str
    vpath: str            # zobrazovaná cesta
    real: str             # skutečný soubor na disku (u archivu soubor archivu)
    inner: str | None     # cesta uvnitř archivu ('' = kořen archivu), None = běžný soubor
    kind: str             # 'parent', 'dir', 'archive', 'file'
    size: int = 0
    mtime: float = 0.0
    attrs: int = 0

    @property
    def in_archive(self):
        return self.inner is not None

    @property
    def fmt(self):
        return formatdb.for_name(self.name) if self.kind in ('file', 'archive') else None

    @property
    def ext(self):
        return formatdb.ext_of(self.name)


_NUM = re.compile(r'(\d+)')


def natural_key(name: str):
    return [(0, int(t), '') if t.isdigit() else (1, 0, t.casefold()) for t in _NUM.split(name) if t]


def is_archive_name(name: str) -> bool:
    return formatdb.ext_of(name) in ARCHIVE_EXTS


# ---------- rozklad cesty ----------
def split_vpath(vpath: str):
    """Vrátí (skutečná cesta, vnitřní cesta nebo None). Hledá nejdelší existující soubor-archiv v cestě."""
    p = os.path.normpath(vpath) if vpath else vpath
    if not p or os.path.exists(p):
        if p and os.path.isfile(p) and is_archive_name(p):
            return p, ''
        return p, None
    parts = re.split(r'[\\/]', p)
    for i in range(len(parts) - 1, 0, -1):
        head = os.sep.join(parts[:i]) or os.sep
        if _WIN and len(parts[0]) == 2 and parts[0][1] == ':' and i == 1:
            head = parts[0] + os.sep
        if os.path.isfile(head) and is_archive_name(head):
            return head, '/'.join(parts[i:])
        if os.path.exists(head):
            break
    return p, None


def join_v(real: str, inner: str | None) -> str:
    if inner is None:
        return real
    return real if not inner else real.rstrip('\\/') + os.sep + inner.replace('/', os.sep)


def parent_of(vpath: str) -> str | None:
    real, inner = split_vpath(vpath)
    if inner:
        up = inner.rstrip('/').rpartition('/')[0]
        return join_v(real, up)
    if inner == '':
        return os.path.dirname(real.rstrip('\\/')) or None
    par = os.path.dirname(real.rstrip('\\/'))
    return par if par and par != real else None


# ---------- archivy ----------
def safe_member(name: str) -> bool:
    """Jméno v archivu, které po rozbalení zůstane uvnitř cílové složky."""
    return bool(name) and not name.startswith(('/', '\\')) and '..' not in re.split(r'[\\/]', name) \
        and (':' not in name or not _WIN) and not re.match(r'[A-Za-z]:', name)


class _Archive:
    """Obsah archivu: seznam členů a čtení dat. Soubor se otevírá jen na čtení a hned zavírá, jinak by archiv, jehož
    obálka je v seznamu vidět, ve Windows nešel smazat, přejmenovat ani přesunout."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.members = {}   # vnitřní cesta -> (velikost, mtime)
        self.kind = ''
        self._zip = None    # seznam členů bez otevřeného souboru
        self._tar = {}      # vnitřní cesta -> (kde v archivu začínají data, velikost)
        self._names = {}    # zobrazované jméno -> jméno v archivu
        low = path.lower()
        if low.endswith(('.zip', '.cbz')) or zipfile.is_zipfile(path):
            self._open_zip()
        elif low.endswith(('.7z', '.cb7')):
            self._open_7z()
        elif low.endswith(('.rar', '.cbr')) or _is_rar(path):
            self._open_rar()
        else:
            self._open_tar()
        for name in [n for n in self.members if not safe_member(n)]:
            del self.members[name]                 # „../“ a „C:“ míří mimo archiv; takové jméno je chyba nebo útok

    def _open_zip(self):
        self.kind = 'zip'
        with zipfile.ZipFile(self.path) as self._zip:
            pass
        for zi in self._zip.infolist():
            name = zi.filename
            if not (zi.flag_bits & 0x800):
                try:   # české Windows ukládají jména v OEM kódování CP852
                    raw = name.encode('cp437')
                    name = raw.decode('utf-8') if _looks_utf8(raw) else raw.decode('cp852')
                except (UnicodeEncodeError, UnicodeDecodeError):
                    pass
            self._names[name] = zi.filename
            if not zi.is_dir():
                y, mo, d, h, mi, s = zi.date_time
                import time
                try:
                    mt = time.mktime((y, mo, d, h, mi, s, 0, 0, -1))
                except (OverflowError, ValueError):
                    mt = 0.0
                self.members[name.rstrip('/')] = (zi.file_size, mt)

    def _open_tar(self):
        self.kind = 'tar'
        with tarfile.open(self.path) as tar:
            for ti in tar.getmembers():
                if ti.isfile():
                    name = ti.name.lstrip('./')
                    self.members[name] = (ti.size, float(ti.mtime))
                    self._names[name] = ti.name
                    if not ti.issparse():
                        self._tar[name] = (ti.offset_data, ti.size)

    def _open_7z(self):
        import py7zr   # líný import: jen když je potřeba
        self.kind = '7z'
        with py7zr.SevenZipFile(self.path) as z:
            for fi in z.list():
                if not fi.is_directory:
                    mt = fi.creationtime.timestamp() if fi.creationtime else 0.0
                    self.members[fi.filename] = (fi.uncompressed, mt)
                    self._names[fi.filename] = fi.filename

    def _open_rar(self):
        from . import sevenzip
        self.kind = 'rar'
        for raw, size, mt in sevenzip.list_members(self.path, SEVENZIP_PATH[0]):
            name = raw.replace('\\', '/')
            self.members[name] = (size, mt)
            self._names[name] = raw

    def read(self, inner: str) -> bytes:
        name = self._names.get(inner, inner)
        if self.kind == 'rar':
            from . import sevenzip
            return sevenzip.read(self.path, name, SEVENZIP_PATH[0])
        with self.lock:
            if self._zip:
                with open(self.path, 'rb') as self._zip.fp:     # seznam členů zůstává, otevře se jen soubor
                    try:
                        return self._zip.read(name)
                    finally:
                        self._zip.fp = None
            if self.kind == 'tar':
                with tarfile.open(self.path) as tar:
                    if inner in self._tar:
                        tar.fileobj.seek(self._tar[inner][0])
                        return tar.fileobj.read(self._tar[inner][1])
                    fh = tar.extractfile(name)
                    return fh.read() if fh else b''
            import py7zr
            from py7zr.io import BytesIOFactory
            with py7zr.SevenZipFile(self.path) as z:
                fac = BytesIOFactory(limit=1 << 31)
                z.extract(targets=[name], factory=fac)
                bio = fac.get(name)
                bio.seek(0)
                return bio.read()

    def children(self, inner: str):
        """Přímí potomci: (jméno, je_složka, velikost, mtime)."""
        pre = inner.strip('/') + '/' if inner.strip('/') else ''
        dirs, files = {}, {}
        for path, (size, mt) in self.members.items():
            if not path.startswith(pre):
                continue
            rest = path[len(pre):]
            head, sep, _ = rest.partition('/')
            if sep:
                dirs.setdefault(head, mt)
            elif head:
                files[head] = (size, mt)
        return dirs, files


SEVENZIP_PATH = ['']     # nastavená cesta k 7z.exe (Nastavení → Soubory), prázdné = najít


def _is_rar(path):
    try:
        with open(path, 'rb') as fh:
            return fh.read(7) in (b'Rar!\x1a\x07\x00', b'Rar!\x1a\x07\x01')
    except OSError:
        return False


def _looks_utf8(raw: bytes) -> bool:
    try:
        raw.decode('utf-8')
        return any(b >= 0x80 for b in raw)
    except UnicodeDecodeError:
        return False


_arch_lock = threading.Lock()
_arch_cache = {}


def get_archive(path) -> _Archive:
    st = os.stat(path)
    key = (os.path.normcase(os.path.abspath(path)), st.st_mtime_ns, st.st_size)
    with _arch_lock:
        a = _arch_cache.get(key)
        if a is None:
            a = _Archive(path)
            if len(_arch_cache) > 8:
                _arch_cache.pop(next(iter(_arch_cache)))
            _arch_cache[key] = a
        return a


def close_archives():
    with _arch_lock:
        _arch_cache.clear()


# ---------- výpis složky ----------
def list_dir(vpath: str, show_hidden=False, show_all=False, parent_entry=True):
    """Seznam položek složky nebo místa v archivu. Vyhazuje OSError, když složka není."""
    real, inner = split_vpath(vpath)
    known = formatdb.known_exts()
    out = []
    par = parent_of(vpath)
    if parent_entry and par:
        out.append(Entry('..', par, par, None, 'parent'))
    if inner is not None:
        arc = get_archive(real)
        dirs, files = arc.children(inner)
        base = inner.strip('/')
        for d, mt in dirs.items():
            sub = f'{base}/{d}' if base else d
            out.append(Entry(d, join_v(real, sub), real, sub, 'dir', 0, mt))
        for f, (size, mt) in files.items():
            if not show_all and formatdb.ext_of(f) not in known:
                continue
            sub = f'{base}/{f}' if base else f
            out.append(Entry(f, join_v(real, sub), real, sub, 'file', size, mt))
        return out
    with os.scandir(real) as it:
        for de in it:
            try:
                st = de.stat()
            except OSError:
                continue
            attrs = getattr(st, 'st_file_attributes', 0)
            if not show_hidden and ((attrs & _HIDDEN) or (not _WIN and de.name.startswith('.'))):
                continue
            if stat.S_ISDIR(st.st_mode):
                out.append(Entry(de.name, de.path, de.path, None, 'dir', 0, st.st_mtime, attrs))
                continue
            ext = formatdb.ext_of(de.name)
            if is_archive_name(de.name):
                out.append(Entry(de.name, de.path, de.path, '', 'archive', st.st_size, st.st_mtime, attrs))
            elif show_all or ext in known:
                out.append(Entry(de.name, de.path, de.path, None, 'file', st.st_size, st.st_mtime, attrs))
    return out


def entry_for(vpath: str) -> Entry | None:
    """Položka pro jeden soubor (i uvnitř archivu)."""
    real, inner = split_vpath(vpath)
    name = os.path.basename(vpath.rstrip('\\/'))
    if inner:
        arc = get_archive(real)
        if inner in arc.members:
            size, mt = arc.members[inner]
            return Entry(name, vpath, real, inner, 'file', size, mt)
        return Entry(name, vpath, real, inner, 'dir')
    try:
        st = os.stat(real)
    except OSError:
        return None
    attrs = getattr(st, 'st_file_attributes', 0)
    if stat.S_ISDIR(st.st_mode):
        return Entry(name, real, real, None, 'dir', 0, st.st_mtime, attrs)
    kind = 'archive' if inner == '' else 'file'
    return Entry(name, real, real, '' if kind == 'archive' else None, kind, st.st_size, st.st_mtime, attrs)


def read_bytes(entry: Entry) -> bytes:
    if entry.inner:
        return get_archive(entry.real).read(entry.inner)
    with open(entry.real, 'rb') as fh:
        return fh.read()


def open_source(entry: Entry):
    """Zdroj pro dekodér: cesta na disku, nebo BytesIO s daty z archivu."""
    if entry.inner:
        return io.BytesIO(read_bytes(entry))
    return entry.real


def is_dir(vpath: str) -> bool:
    real, inner = split_vpath(vpath)
    if inner is not None:
        if inner == '':
            return True
        arc = get_archive(real)
        dirs, files = arc.children(inner)
        return inner not in arc.members and (bool(dirs) or bool(files))
    return os.path.isdir(real)


@lru_cache(maxsize=1)
def _drives():
    if not _WIN:
        return ['/']
    import string
    return [f'{d}:\\' for d in string.ascii_uppercase if os.path.exists(f'{d}:\\')]
