"""Běh OCR-boy na pozadí (QProcess): řádky JSON ze stdout → signál `event`, konec → `finished(ok, zprava)`.

Zrušení a zavření okna ukončí celý strom procesů (OCR-boy pouští vlastní motory): ve Windows `taskkill /T /F`.
Dočasné soubory dětí jdou přes TMP/TEMP do pracovní složky běhu, kterou po konci smaže volající.
"""
import os
import subprocess
import sys

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal
from PySide6.QtWidgets import QFileDialog

from ...core import ocrboy, outside


def pick_program(parent, win):
    """Uživatel ukáže, kde OCR-boy je; cesta se zapamatuje v Nastavení. Vrací, jestli něco vybral."""
    path, _ = QFileDialog.getOpenFileName(parent, 'Kde je OCR-boy?', '', 'OCR-boy (OCRboy-cli.exe nastroj.json);;Vše (*)')
    if path:
        win.s.set('files.ocrboy', path)
        ocrboy.reset()
    return bool(path)


class OcrRun(QObject):
    event = Signal(dict)
    finished = Signal(bool, str)

    def __init__(self, parent, cmd, src, workdir, profile='plny', pages=''):
        super().__init__(parent)
        self.workdir = workdir
        self.model = os.path.join(workdir, 'model.json')
        self.last_error = ''
        self._buf = b''
        self._err = b''
        self._done = False
        os.makedirs(os.path.join(workdir, 'tmp'), exist_ok=True)
        prog, args = ocrboy.command(cmd, src, self.model, profile, pages)
        self.p = QProcess(self)
        env = QProcessEnvironment()
        for k, v in outside.environment().items():
            env.insert(k, v)
        for k in ('TMP', 'TEMP', 'TMPDIR'):
            env.insert(k, os.path.join(workdir, 'tmp'))
        env.insert('PYTHONIOENCODING', 'utf-8')
        env.insert('PYTHONUTF8', '1')
        self.p.setProcessEnvironment(env)
        self.p.setWorkingDirectory(workdir)
        self.p.readyReadStandardOutput.connect(self._out)
        self.p.readyReadStandardError.connect(lambda: self._keep_err(bytes(self.p.readAllStandardError())))
        self.p.finished.connect(self._fin)
        self.p.errorOccurred.connect(self._error)
        with outside.clean():
            self.p.start(prog, args)

    def _keep_err(self, b):
        self._err = (self._err + b)[-4000:]

    def _out(self):
        self._buf += bytes(self.p.readAllStandardOutput())
        *lines, self._buf = self._buf.split(b'\n')
        for raw in lines:
            ev = ocrboy.parse_line(raw.decode('utf-8', 'replace'))
            if ev is None:
                continue
            if ev['krok'] == 'chyba':
                self.last_error = ev.get('zprava', '')
            self.event.emit(ev)

    def _error(self, err):
        if err == QProcess.ProcessError.FailedToStart and not self._done:
            self._done = True
            self.finished.emit(False, f'OCR-boy se nepodařilo spustit: {self.p.errorString()}')

    def _fin(self, code, _status):
        if self._done:
            return
        self._out()
        self._done = True
        if code == 0 and os.path.isfile(self.model):
            self.finished.emit(True, '')
            return
        tail = self._err.decode('utf-8', 'replace').strip().splitlines()[-3:]
        msg = self.last_error or (' '.join(tail) if tail else f'OCR-boy skončil s kódem {code}.')
        self.finished.emit(False, msg)

    def running(self):
        return self.p.state() != QProcess.ProcessState.NotRunning

    def cancel(self):
        """Ukončí OCR-boy i jeho děti; finished se už nevyšle."""
        self._done = True
        if not self.running():
            return
        pid = self.p.processId()
        if sys.platform == 'win32' and pid:
            try:
                outside.run(['taskkill', '/PID', str(pid), '/T', '/F'], timeout=10, creationflags=0x08000000)
            except (OSError, subprocess.TimeoutExpired):
                pass
        self.p.kill()
        self.p.waitForFinished(3000)
