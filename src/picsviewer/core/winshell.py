"""Napojení na Windows: miniatury Průzkumníka (IShellItemImageFactory), výchozí program, tapeta,
Průzkumník s označeným souborem. Mimo Windows funkce vrací None / nic nedělají.

Jen ctypes, žádný pywin32: COM se volá přímo přes vtable.
"""
import ctypes
import os
import subprocess
import sys
import threading

IS_WIN = os.name == 'nt'
_tls = threading.local()


_mta_cookie = []


def keep_com_alive():
    """Drží COM procesu naživu (CoIncrementMTAUsage). Bez toho poslední vlákno, které COM ukončí (např. mazání do
    Koše přes SHFileOperation), uvolní i Windows.Globalization.dll, na kterou má Qt uložený ukazatel z
    QLocale::uiLanguages (WinRT) – další práce QFileSystemModel pak spadne (access violation, zjištěno cdb v CI).
    Volat jednou při startu; bez účinku mimo Windows."""
    if not IS_WIN or _mta_cookie:
        return
    try:
        cookie = ctypes.c_void_p()
        if ctypes.windll.ole32.CoIncrementMTAUsage(ctypes.byref(cookie)) == 0:
            _mta_cookie.append(cookie)
    except (AttributeError, OSError):
        pass


def open_default(path: str):
    if IS_WIN:
        os.startfile(path)   # noqa: S606 – otevření přidruženým programem je záměr
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', path])
    else:
        subprocess.Popen(['xdg-open', path])


def show_in_explorer(path: str):
    if IS_WIN:
        subprocess.Popen(['explorer', '/select,', os.path.normpath(path)])
    else:
        open_default(os.path.dirname(path))


def set_wallpaper(path: str) -> bool:
    if not IS_WIN:
        return False
    SPI_SETDESKWALLPAPER, SPIF_UPDATE = 20, 0x3
    return bool(ctypes.windll.user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, os.path.abspath(path),
                                                           SPIF_UPDATE))


def launch(cmd: str, path: str) -> None:
    """Spustí externí editor s cestou k souboru."""
    if not cmd:
        raise ValueError('Externí editor není nastaven (Nástroje → Nastavení → Soubory).')
    exe = os.path.expandvars(cmd.strip().strip('"'))
    subprocess.Popen([exe, path], close_fds=True)


# ---------- miniatury z Windows ----------
if IS_WIN:
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [('Data1', wintypes.DWORD), ('Data2', wintypes.WORD), ('Data3', wintypes.WORD),
                    ('Data4', ctypes.c_ubyte * 8)]

        def __init__(self, s):
            super().__init__()
            ole32 = ctypes.windll.ole32
            ole32.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(self))

    class SIZE(ctypes.Structure):
        _fields_ = [('cx', ctypes.c_long), ('cy', ctypes.c_long)]

    class BITMAP(ctypes.Structure):
        _fields_ = [('bmType', ctypes.c_long), ('bmWidth', ctypes.c_long), ('bmHeight', ctypes.c_long),
                    ('bmWidthBytes', ctypes.c_long), ('bmPlanes', wintypes.WORD), ('bmBitsPixel', wintypes.WORD),
                    ('bmBits', ctypes.c_void_p)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [('biSize', wintypes.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long),
                    ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                    ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', ctypes.c_long),
                    ('biYPelsPerMeter', ctypes.c_long), ('biClrUsed', wintypes.DWORD),
                    ('biClrImportant', wintypes.DWORD)]

    IID_IShellItemImageFactory = '{bcc18b79-ba16-442f-80c4-8a59c30c463b}'
    SIIGBF_BIGGERSIZEOK, SIIGBF_THUMBNAILONLY = 0x1, 0x8
    _GetImage = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, SIZE, ctypes.c_int,
                                   ctypes.POINTER(wintypes.HBITMAP))
    _Release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)


def _co_init():
    if not getattr(_tls, 'com', False):
        ctypes.windll.ole32.CoInitializeEx(None, 0x2)   # COINIT_APARTMENTTHREADED
        _tls.com = True


def thumbnail(path: str, px: int, thumbnail_only=True):
    """Miniatura souboru tak, jak ji ukazuje Průzkumník (video, Office, …). Vrací PIL.Image nebo None."""
    if not IS_WIN:
        return None
    try:
        return _thumbnail(path, px, thumbnail_only)
    except OSError:
        return None


def _thumbnail(path, px, thumbnail_only):
    from PIL import Image
    _co_init()
    shell32, gdi32 = ctypes.windll.shell32, ctypes.windll.gdi32
    iid = GUID(IID_IShellItemImageFactory)
    factory = ctypes.c_void_p()
    hr = shell32.SHCreateItemFromParsingName(ctypes.c_wchar_p(os.path.abspath(path)), None, ctypes.byref(iid),
                                             ctypes.byref(factory))
    if hr != 0 or not factory:
        return None
    vtbl = ctypes.cast(ctypes.cast(factory, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    get_image = _GetImage(vtbl[3])
    release = _Release(vtbl[2])
    hbm = wintypes.HBITMAP()
    flags = SIIGBF_BIGGERSIZEOK | (SIIGBF_THUMBNAILONLY if thumbnail_only else 0)
    try:
        hr = get_image(factory, SIZE(px, px), flags, ctypes.byref(hbm))
    finally:
        release(factory)
    if hr != 0 or not hbm:
        return None
    try:
        bm = BITMAP()
        gdi32.GetObjectW(hbm, ctypes.sizeof(bm), ctypes.byref(bm))
        w, h = bm.bmWidth, abs(bm.bmHeight)
        if w <= 0 or h <= 0:
            return None
        bih = BITMAPINFOHEADER()
        bih.biSize = ctypes.sizeof(bih)
        bih.biWidth, bih.biHeight, bih.biPlanes, bih.biBitCount = w, -h, 1, 32
        buf = ctypes.create_string_buffer(w * h * 4)
        hdc = ctypes.windll.user32.GetDC(None)
        try:
            lines = gdi32.GetDIBits(hdc, hbm, 0, h, buf, ctypes.byref(bih), 0)
        finally:
            ctypes.windll.user32.ReleaseDC(None, hdc)
        if lines != h:
            return None
        im = Image.frombuffer('RGBA', (w, h), buf.raw, 'raw', 'BGRA', 0, 1).copy()
        if im.getchannel('A').getextrema() == (0, 0):
            im.putalpha(255)
        return im
    finally:
        gdi32.DeleteObject(hbm)
