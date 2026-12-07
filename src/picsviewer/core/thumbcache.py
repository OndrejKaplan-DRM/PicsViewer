"""Cache miniatur na disku (SQLite v cache/thumbs.db, WebP). Platnost hlídá čas změny a velikost souboru.

Čtení z více vláken (každé vlákno má vlastní spojení), zápisy se řadí zámkem; velikost se
občas ořízne podle posledního použití.
"""
import io
import os
import sqlite3
import threading
import time

from PIL import Image

SCHEMA = '''CREATE TABLE IF NOT EXISTS thumbs (
    key TEXT PRIMARY KEY, mtime REAL, size INTEGER, w INTEGER, h INTEGER, taken TEXT, pages INTEGER,
    data BLOB, atime REAL)'''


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
            row = self._conn().execute('SELECT mtime, size, w, h, taken, pages, data FROM thumbs WHERE key=?',
                                       (self.key(entry, px),)).fetchone()
        except sqlite3.Error:
            return None
        if not row or abs(row[0] - entry.mtime) > 0.001 or row[1] != entry.size:
            return None
        meta = {k: v for k, v in zip(('w', 'h', 'taken', 'pages'), row[2:6]) if v}
        if row[6] is None:
            return None, meta
        try:
            im = Image.open(io.BytesIO(row[6]))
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
                c.execute('INSERT OR REPLACE INTO thumbs VALUES (?,?,?,?,?,?,?,?,?)',
                          (self.key(entry, px), entry.mtime, entry.size, meta.get('w'), meta.get('h'),
                           meta.get('taken'), meta.get('pages'), data, time.time()))
                c.commit()
                self._writes += 1
                if self._writes % 500 == 0:
                    self.prune()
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
                c.commit()
                c.execute('VACUUM')
            except sqlite3.Error:
                pass

    def size_bytes(self):
        try:
            return os.path.getsize(self.path)
        except OSError:
            return 0
