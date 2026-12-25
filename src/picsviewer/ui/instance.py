"""Jedna instance pro otevírání z Průzkumníku: dvojklik na soubor pošle cestu už běžícímu oknu (bez druhého startu).

Platí jen pro start s cestou; obyčejné spuštění otevře nové okno jako dřív. Jméno kanálu zahrnuje
domovskou složku programu, takže dvě přenosné kopie se nepletou.
"""
import getpass
import hashlib
import sys


def channel_name(home):
    try:
        user = getpass.getuser()
    except Exception:   # noqa: BLE001
        user = 'user'
    h = hashlib.sha1(f'{user}|{str(home).lower()}'.encode()).hexdigest()[:12]
    return f'PicsViewer-{h}'


def then_do(win, action):
    """Po otevření souboru rovnou spustí akci (`--vykres`, `--stare-fotky`); jiné akce zvenčí spustit nejde."""
    if action in ('vector', 'old_photos'):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: win.do(action))


def send_to_running(name, path, then=None, timeout_ms=400, ack_ms=3000):
    """True = běžící okno cestu potvrdilo a tento proces může skončit (bez potvrzení se otevře vlastní okno).
    `then` = akce hned po otevření (`then_do`), posílá se před cestou oddělená tabulátorem.

    Blokující (waitFor…): volat před smyčkou událostí nebo z vedlejšího vlákna.
    """
    from PySide6.QtNetwork import QLocalSocket
    s = QLocalSocket()
    s.connectToServer(name)
    if not s.waitForConnected(timeout_ms):
        return False
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)   # ASFW_ANY: okno smí vyskočit do popředí
        except (AttributeError, OSError):
            pass
    s.write((f'{then}\t{path}' if then else path).encode('utf-8') + b'\n')
    if not (s.waitForBytesWritten(1000) or s.bytesToWrite() == 0):
        s.abort()
        return False
    ack = b''
    while b'\n' not in ack and s.waitForReadyRead(ack_ms):   # potvrzení: Windows pipe jinak data ztratí
        ack += bytes(s.readAll())
    ack += bytes(s.readAll())
    s.abort()
    return ack.startswith(b'ok')


def serve(name, win):
    """Naslouchá v hlavním okně; každá přijatá cesta se otevře a okno přijde do popředí."""
    from PySide6.QtNetwork import QLocalServer
    srv = QLocalServer(win)
    if not srv.listen(name):
        QLocalServer.removeServer(name)    # zbytek po pádu (Linux/macOS)
        if not srv.listen(name):
            return None

    def on_conn():
        c = srv.nextPendingConnection()
        if c is None:
            return
        buf = bytearray()

        def read():
            buf.extend(bytes(c.readAll()))
            if b'\n' in buf:
                then, _, path = bytes(buf).split(b'\n', 1)[0].decode('utf-8', 'replace').strip().rpartition('\t')
                c.write(b'ok\n')
                c.flush()
                c.disconnectFromServer()      # počká na odeslání potvrzení
                if path:
                    if win.isMinimized():
                        win.showNormal()
                    win.raise_()
                    win.activateWindow()
                    win.open_path(path)
                    then_do(win, then)
        c.readyRead.connect(read)
    srv.newConnection.connect(on_conn)
    return srv
