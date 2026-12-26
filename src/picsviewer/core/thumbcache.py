"""Cache miniatur na disku (SQLite v cache/thumbs.db, WebP). Platnost hlídá čas změny a velikost souboru.

Čtení z více vláken (každé vlákno má vlastní spojení), zápisy se řadí zámkem; velikost se
občas ořízne podle posledního použití.
"""
import io
import json
import os
import sqlite3
import threading
import time

from PIL import Image

SCHEMA = '''CREATE TABLE IF NOT EXISTS thumbs (
    key TEXT PRIMARY KEY, mtime REAL, size INTEGER, w INTEGER, h INTEGER, taken TEXT, pages INTEGER,
    data BLOB, atime REAL, ai INTEGER, xmp TEXT)'''
META_KEYS = ('w', 'h', 'taken', 'pages', 'ai')
HASHES = 'CREATE TABLE IF NOT EXISTS hashes (key TEXT PRIMARY KEY, mtime REAL, size INTEGER, dhash INTEGER)'


class ThumbCache:
    def __init__(self, path, max_mb=512, enabled=True):
        self.path = str(path)
        self.max_bytes = max_mb * 1024 * 1024
        self.enabled = enabled
        self._local = threading.local()
        self._wlock = threading.Lock()
        self._writes = 0
        if enabled:
            try:
                c = self._conn()
                c.execute(SCHEMA)
                c.execute(HASHES)
                cols = {r[1] for r in c.execute('PRAGMA table_info(thumbs)')}
                if 'ai' not in cols:      # cache z verze 1.0: doplnit sloupec, staré řádky dopočítá načítač
                    c.execute('ALTER TABLE thumbs ADD COLUMN ai INTEGER')
                if 'xmp' not in cols:     # 1.2: hodnocení a štítky z XMP uvnitř souboru
                    c.execute('ALTER TABLE thumbs ADD COLUMN xmp TEXT')
                c.commit()
            except sqlite3.Error:
                self.enabled = False

    def _conn(self):
        c = getattr(self._local, 'c', None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
            c.execute('PRAGMA journal_mode=WAL')
            c.execute('PRAGMA synchronous=NORMAL')
            self._local.c = c
        return c

    @staticmethod
    def key(entry, px):
        p = entry.vpath
        if os.name == 'nt':
            p = p.lower()
        return f'{p}|{px}'

    def get(self, entry, px):
        if not self.enabled:
            return None
        try:
            row = self._conn().execute('SELECT mtime, size, w, h, taken, pages, ai, data, xmp FROM thumbs WHERE key=?',
                                       (self.key(entry, px),)).fetchone()
        except sqlite3.Error:
            return None
        if not row or abs(row[0] - entry.mtime) > 0.001 or row[1] != entry.size:
            return None
        meta = {k: v for k, v in zip(META_KEYS, row[2:7]) if v is not None and (v or k == 'ai')}
        if row[8] is not None:
            try:
                r, lab, kw = json.loads(row[8])
                meta['xmp'] = (int(r), str(lab), tuple(kw))
            except (ValueError, TypeError):
                pass
        if row[7] is None:
            return None, meta
        try:
            im = Image.open(io.BytesIO(row[7]))
            im.load()
            return im, meta
        except Exception:   # noqa: BLE001
            return None

    def put(self, entry, px, im, meta):
        if not self.enabled:
            return
        data = None
        if im is not None:
            buf = io.BytesIO()
            src = im if im.mode in ('RGB', 'RGBA', 'L') else im.convert('RGBA')
            src.save(buf, 'WEBP', quality=82, method=2)
            data = buf.getvalue()
        with self._wlock:
            try:
                c = self._conn()
                c.execute('INSERT OR REPLACE INTO thumbs (key, mtime, size, w, h, taken, pages, data, atime, ai, xmp) '
                          'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                          (self.key(entry, px), entry.mtime, entry.size, meta.get('w'), meta.get('h'),
                           meta.get('taken'), meta.get('pages'), data, time.time(), meta.get('ai'),
                           _xmp_json(meta.get('xmp'))))
                c.commit()
                self._writes += 1
                if self._writes % 500 == 0:
                    self.prune()
            except sqlite3.Error:
                pass

    def get_hash(self, entry):
        """Uložený dHash obrázku (pro hledání podobných), nebo None."""
        if not self.enabled:
            return None
        try:
            row = self._conn().execute('SELECT mtime, size, dhash FROM hashes WHERE key=?',
                                       (self.key(entry, 'dhash'),)).fetchone()
        except sqlite3.Error:
            return None
        if not row or abs(row[0] - entry.mtime) > 0.001 or row[1] != entry.size:
            return None
        return row[2] & 0xFFFFFFFFFFFFFFFF

    def put_hash(self, entry, value):
        if not self.enabled:
            return
        signed = value - (1 << 64) if value >= 1 << 63 else value
        with self._wlock:
            try:
                c = self._conn()
                c.execute('INSERT OR REPLACE INTO hashes VALUES (?,?,?,?)',
                          (self.key(entry, 'dhash'), entry.mtime, entry.size, signed))
                c.commit()
            except sqlite3.Error:
                pass

    def set_ai(self, entry, px, level):
        if not self.enabled:
            return
        with self._wlock:
            try:
                c = self._conn()
                c.execute('UPDATE thumbs SET ai=? WHERE key=?', (level, self.key(entry, px)))
                c.commit()
            except sqlite3.Error:
                pass

    def set_xmp(self, entry, px, tags, taken=None):
        """Hodnocení a štítky k uložené miniatuře; `taken` je datum pořízení, None = zůstane dosavadní."""
        if not self.enabled:
            return
        with self._wlock:
            try:
                c = self._conn()
                c.execute('UPDATE thumbs SET xmp=?, taken=COALESCE(?, taken) WHERE key=?', (_xmp_json(tags), taken, self.key(entry, px)))
                c.commit()
            except sqlite3.Error:
                pass

    def file_rewritten(self, vpath, mtime, size, tags, taken=None):
        """Po zápisu hodnocení nebo data do souboru: obraz se nezměnil, miniatury platí dál s novým časem a velikostí."""
        if not self.enabled:
            return
        p = vpath.lower() if os.name == 'nt' else vpath
        with self._wlock:
            try:
                c = self._conn()
                c.execute('UPDATE thumbs SET mtime=?, size=?, xmp=?, taken=COALESCE(?, taken) WHERE key >= ? AND key < ?',
                          (mtime, size, _xmp_json(tags), taken, p + '|', p + '}'))
                c.commit()
            except sqlite3.Error:
                pass

    def prune(self):
        try:
            c = self._conn()
            total = c.execute('SELECT COALESCE(SUM(LENGTH(data)), 0) FROM thumbs').fetchone()[0]
            if total > self.max_bytes:
                n = c.execute('SELECT COUNT(*) FROM thumbs').fetchone()[0]
                c.execute('DELETE FROM thumbs WHERE key IN (SELECT key FROM thumbs ORDER BY atime LIMIT ?)',
                          (max(1, n // 4),))
                c.commit()
        except sqlite3.Error:
            pass

    def forget_prefix(self, prefix):
        if not self.enabled:
            return
        p = prefix.lower() if os.name == 'nt' else prefix
        with self._wlock:
            try:
                c = self._conn()
                c.execute('DELETE FROM thumbs WHERE key LIKE ?', (p.replace('%', '\\%') + '%',))
                c.commit()
            except sqlite3.Error:
                pass

    def clear(self):
        with self._wlock:
            try:
                c = self._conn()
                c.execute('DELETE FROM thumbs')
                c.execute('DELETE FROM hashes')
                c.commit()
                c.execute('VACUUM')
            except sqlite3.Error:
                pass

def _xmp_json(tags):
    return None if tags is None else json.dumps([tags[0], tags[1], list(tags[2])], ensure_ascii=False)
