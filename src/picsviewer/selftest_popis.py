"""Samotest okna Popis a datum (verze 1.12): psaní, zápis do tří formátů na pozadí, stejné datum ostatním a Zpět."""
import os
import time


def run_ui(rep, app, w, shots_dir):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMessageBox

    from .core import popisfotky, vfs
    from .selftest import _check, _pump, need

    def said(path):
        s = popisfotky.read(vfs.entry_for(path))
        return s.who, s.when

    def describe():
        folder = os.path.join(str(w.paths.home), 'popis12')
        files = _photos(folder)
        before = {p: _bytes(p) for p in files}
        w.navigate(folder)
        need(w.browser.select_vpath(files[0]), 'první fotka není v seznamu')
        t = time.perf_counter()
        dlg = w.act_describe(run=False)
        dlg.show()
        opened = (time.perf_counter() - t) * 1000

        def yes():
            box = app.activeModalWidget()
            if isinstance(box, QMessageBox):
                asked.append(box.text())
                box.button(QMessageBox.StandardButton.Yes).click()
        asked, answer = [], QTimer(interval=100, timeout=yes)          # otázka „I ostatním fotkám“ čeká na skutečné tlačítko

        def calm():
            end = time.time() + 20
            while dlg.job is not None or dlg.queue:
                need(time.time() < end, 'zápis nedoběhl za 20 s')
                _pump(app, .01)
        try:
            _pump(app, .4)
            for i, who in enumerate(('Děda Žák a babička Růžena na lodičce', 'Teta Věra')):
                dlg.who.setText(who)
                dlg.when.setText('léto 1974')
                _pump(app, .3)
                if not i:
                    dlg.grab().save(os.path.join(shots_dir, 'shot_popis.png'))
                dlg.step(1, dlg.who)
            calm()
            need(said(files[0]) == ('Děda Žák a babička Růžena na lodičce', 'léto 1974') and said(files[1]) == ('Teta Věra', 'léto 1974'),
                 f'zapsáno: {[said(p) for p in files]}, okno: {dlg.status.text()}')
            took = dlg.at
            dlg.show_at(0)
            answer.start()
            dlg.share('when')
            answer.stop()
            need(len(asked) == 1 and '„léto 1974“' in asked[0], f'otázka před zápisem ostatním: {asked}')
            calm()
            need([said(p)[1] for p in files] == ['léto 1974'] * 3, f'ostatním: {[said(p) for p in files]}, okno: {dlg.status.text()}')
            for _ in range(3):
                dlg.undo()
            need(all(_bytes(p) == before[p] for p in files), f'Zpět nevrátilo soubory, okno: {dlg.status.text()}')
        finally:
            answer.stop()
            dlg.unsaved.clear()
            dlg.restore()
            dlg.close()
            w.back_to_list()
        return f'JPEG, PNG a TIFF, okno za {opened:.0f} ms, po dvou zápisech na {took + 1}. fotce'
    _check(rep, 'ui_popis_12', describe)


def _bytes(path):
    with open(path, 'rb') as fh:
        return fh.read()


def _photos(folder):
    """Tři „staré fotky“: loďka na řece pod kopci."""
    from PIL import Image, ImageDraw, ImageFilter
    os.makedirs(folder, exist_ok=True)
    out = []
    for i, name in enumerate(('foto1.jpg', 'foto2.png', 'foto3.tif')):
        im = Image.new('RGB', (1500, 1000), '#d9c8a4')
        d = ImageDraw.Draw(im)
        d.polygon([(0, 520), (380, 260 + 60 * i), (820, 470), (1180, 230), (1500, 500), (1500, 640), (0, 640)], '#8d7a5c')
        d.rectangle([0, 600, 1500, 1000], '#b09a74')
        for y in range(630, 1000, 34):
            d.line([(60 + 37 * y % 300, y), (420 + 53 * y % 900, y)], '#c4b18c', 5)
        d.polygon([(520, 760), (1010, 760), (930, 840), (600, 840)], '#4f3d2a')
        for x in (690, 830):
            d.ellipse([x - 32, 590, x + 32, 654], '#6b543b')
            d.polygon([(x - 48, 762), (x - 26, 654), (x + 26, 654), (x + 48, 762)], '#5a4530')
        im = im.filter(ImageFilter.GaussianBlur(1.5))
        out.append(os.path.join(folder, name))
        im.save(out[-1])
    return out
