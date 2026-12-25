"""Skutečné stisky české klávesnice ve skutečném okně Windows.

Testy posílají Qt hotové události, takže nepoznají, jak si stisk přeloží Windows a Qt. Tady jde přes systém (keybd_event)
s českým rozložením, tedy stejně jako z klávesnice: horní řada dává +ěščřžýáíé a číslici až se Shiftem.
"""
import ctypes
import os
import sys
import time

CZECH = '00000405'
SHIFT, CTRL, ALT, F22 = 0x10, 0x11, 0x12, 0x85
KEYUP, KLF_ACTIVATE, KLF_SETFORPROCESS = 2, 1, 0x100
WM_HOTKEY, TOPMOST, NOTOPMOST, NOMOVE_NOSIZE = 0x312, -1, -2, 3


class Keyboard:
    """Česká klávesnice; po zkoušce vrátí původní rozložení."""

    def __init__(self, pump):
        from ctypes import wintypes
        u = self.user = ctypes.WinDLL('user32')
        self.pump, self.ways = pump, []
        for fn in (u.LoadKeyboardLayoutW, u.ActivateKeyboardLayout, u.GetKeyboardLayout, u.GetForegroundWindow):
            fn.restype = ctypes.c_void_p
        u.LoadKeyboardLayoutW.argtypes = [wintypes.LPCWSTR, wintypes.UINT]
        u.ActivateKeyboardLayout.argtypes = [ctypes.c_void_p, wintypes.UINT]
        u.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
        u.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_void_p]
        u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [wintypes.UINT]
        u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        u.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        u.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.PeekMessageW.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [wintypes.UINT] * 3
        u.mouse_event.argtypes = [wintypes.DWORD] * 4 + [ctypes.c_void_p]

    def __enter__(self):
        self.old = self.user.GetKeyboardLayout(0)
        self.layout = self.user.LoadKeyboardLayoutW(CZECH, KLF_ACTIVATE)
        self.user.ActivateKeyboardLayout(self.layout, KLF_SETFORPROCESS)
        self.pump(.3)
        return self

    def __exit__(self, *_):
        self.user.ActivateKeyboardLayout(self.old, KLF_SETFORPROCESS)
        self.pump(.2)

    def front(self, widget):
        """Stisky dostává jen okno v popředí; bez něj by zkouška nic neříkala."""
        from .selftest import need
        win, u, self.ways = int(widget.window().winId()), self.user, []
        for way in (self._by_hotkey, self._by_click) * 3:
            if u.GetForegroundWindow() == win:
                break
            self.ways.append(way(win))
            self.pump(.3)
        need(u.GetForegroundWindow() == win, f'okno se nepodařilo dostat do popředí ({", ".join(self.ways)}), je tam {self.in_front()}')
        widget.setFocus()
        self.pump(.2)
        need(widget.hasFocus(), f'klávesy nedostává {type(widget).__name__}')

    def _by_hotkey(self, win):
        """Program na pozadí si popředí sám vzít nesmí, dostane ho až po vlastní klávesové zkratce. F22 na klávesnicích není."""
        from ctypes import wintypes
        u, msg, came = self.user, wintypes.MSG(), False
        if not u.RegisterHotKey(None, 1, 0, F22):
            return 'zkratka F22 nejde zaregistrovat'
        try:
            for up in (0, KEYUP):
                u.keybd_event(F22, 0, up, None)
            end = time.time() + 1
            while not came and time.time() < end:
                came = bool(u.PeekMessageW(ctypes.byref(msg), None, WM_HOTKEY, WM_HOTKEY, 1))
                time.sleep(.01)
            u.SetForegroundWindow(win)
        finally:
            u.UnregisterHotKey(None, 1)
        return 'zkratka přišla' if came else 'zkratka nepřišla'

    def _by_click(self, win):
        """Kliknutí myší na titulek, jako to udělá člověk."""
        from ctypes import wintypes
        u, r, at = self.user, wintypes.RECT(), wintypes.POINT()
        u.SetWindowPos(win, TOPMOST, 0, 0, 0, 0, NOMOVE_NOSIZE)
        u.GetWindowRect(win, ctypes.byref(r))
        u.SetCursorPos((r.left + r.right) // 2, r.top + 12)
        for what in (2, 4):                                      # levé tlačítko dolů a nahoru
            u.mouse_event(what, 0, 0, 0, None)
        self.pump(.2)
        u.GetCursorPos(ctypes.byref(at))
        u.SetWindowPos(win, NOTOPMOST, 0, 0, 0, 0, NOMOVE_NOSIZE)
        return f'klik na {at.x},{at.y} do okna {r.left},{r.top}–{r.right},{r.bottom}'

    def in_front(self):
        """Které okno je v popředí (do hlášky, když to není naše)."""
        from .selftest_rada import windows
        now = self.user.GetForegroundWindow()
        return next((f'„{title}“ ({os.path.basename(path)})' for h, _pid, path, title in windows() if h == now), f'okno {now} bez titulku')

    def press(self, *codes):
        for vk in codes:
            self.user.keybd_event(vk, self.user.MapVirtualKeyExW(vk, 0, self.layout), 0, None)
        for vk in reversed(codes):
            self.user.keybd_event(vk, self.user.MapVirtualKeyExW(vk, 0, self.layout), KEYUP, None)
        self.pump(.5)


def run_ui(rep, app, w, shots_dir):
    from PySide6.QtGui import QGuiApplication

    from .selftest import _check, _pump, need

    def pump(sec):
        _pump(app, sec)

    def real():
        if not sys.platform.startswith('win') or QGuiApplication.platformName() != 'windows':
            return 'jen ve skutečném okně Windows'
        old = w.s.favorites()
        try:
            with Keyboard(pump) as kb:
                return ', '.join(fn(kb) for fn in (typing, favourites, stars, drawing))
        finally:
            w.s.set_favorites(old)
            w.back_to_list()

    def typing(kb):
        """Kontrola samotné zkoušky: klávesnice je opravdu česká."""
        from PySide6.QtWidgets import QDialog, QLineEdit
        d = QDialog(w)
        e = QLineEdit(d)
        d.show()
        try:
            kb.front(e)
            for codes in ((0x32,), (0x30,), (SHIFT, 0x32)):
                kb.press(*codes)
            need(e.text() == 'ěé2', f'klávesy 2, 0 a Shift+2 napsaly {e.text()!r}')
        finally:
            d.close()
        return 'česká klávesnice'

    def favourites(kb):
        from .ui.keys import Digits
        root = os.path.join(str(w.paths.home), 'klávesy')
        a, b = os.path.join(root, 'první'), os.path.join(root, 'druhá')
        for p in (a, b):
            os.makedirs(p, exist_ok=True)
        w.s.set_favorites([('první', a), ('druhá', b)])
        w.back_to_list()
        digits, got = w.findChild(Digits), []
        for on in (False, True):                                 # bez filtru: co by na české klávesnici udělalo samotné Qt
            w.navigate(root)
            (w.installEventFilter if on else w.removeEventFilter)(digits)
            kb.front(w.browser.view())
            kb.press(CTRL, 0x32)
            got.append(os.path.basename(w.cwd))
        need(got[1] == 'druhá', f'Ctrl+2: složka {got}')
        kb.press(CTRL, 0x31)
        need(os.path.basename(w.cwd) == 'první', f'Ctrl+1: složka {w.cwd}')
        return f'Ctrl+2 a Ctrl+1 otevřou oblíbené složky (samotné Qt: {"taky" if got[0] == "druhá" else "nic"})'

    def stars(kb):
        from .core import xmpmeta
        from .selftest_v18 import _schema
        folder = os.path.join(str(w.paths.home), 'klávesy', 'hvězdy')
        os.makedirs(folder, exist_ok=True)
        pic = os.path.join(folder, 'obrázek.png')
        _schema(pic)
        w.navigate(folder)
        w.browser.select_vpath(next(e.vpath for e in w.browser.model.entries if e.name == 'obrázek.png'))
        kb.front(w.browser.view())
        kb.press(ALT, 0x34)
        need(xmpmeta.read(pic).rating == 4, f'Alt+4: hodnocení {xmpmeta.read(pic).rating}')
        w.s.set_favorites([])
        w.open_path(pic)
        pump(.6)
        v = w.viewer.view
        kb.front(v)
        kb.press(CTRL, 0x30)
        fit = v.zoom
        kb.press(CTRL, 0x31)                                     # Ctrl a „+“: bez oblíbené složky zvětšuje
        need(v.zoom > fit * 1.01, f'Ctrl a +: zvětšení {fit:.3f} → {v.zoom:.3f}')
        kb.press(CTRL, 0x30)
        need(abs(v.zoom - fit) < 1e-6, f'Ctrl+0: zvětšení {v.zoom:.3f} místo {fit:.3f}')
        return 'Alt+4 dá hvězdičky, Ctrl a + zvětší, Ctrl+0 celý obrázek'

    def drawing(kb):
        import time
        dlg = w.act_vector()
        end = time.time() + 60
        while dlg.job is not None:
            need(time.time() < end, 'rozpoznání nedoběhlo za 60 s')
            pump(.03)
        try:
            c = dlg.canvas
            c.fit()
            whole = c.zoom
            c.zoom_by(2)
            kb.front(c)
            kb.press(CTRL, 0x30)
            need(abs(c.zoom - whole) < 1e-6, f'Ctrl+0 ve Výkresu: {c.zoom:.3f} místo {whole:.3f}')
            return 'Ctrl+0 ve Výkresu'
        finally:
            dlg.canvas.d.set_saved()
            dlg.close()
    _check(rep, 'ui_klavesy', real)
