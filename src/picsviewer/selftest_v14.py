"""Samotest verze 1.4 (volá selftest._ui): chytrá poznámka a staré fotky (OpenCV v exe), od 1.11 i jejich popis a datum."""
import os
import time


def run_ui(rep, app, w, shots_dir):
    from .selftest import _check, _pump, need

    def notes_and_photos():
        import numpy as np
        from PIL import Image, ImageDraw
        from .core import fotonalez, imageio, notes, oldphoto, popis
        folder = os.path.join(str(w.paths.home), 'fotky14')
        os.makedirs(folder, exist_ok=True)
        p = os.path.join(folder, 'IMG_0001.jpg')
        Image.new('RGB', (320, 240), (150, 110, 70)).save(p)
        t = time.perf_counter()
        notes.save([p], 'Babička Anna, Praha 1962')
        q = os.path.join(folder, 'babicka_1962.jpg')
        os.rename(p, q)
        found = notes.find(q)
        need(found and found[0].names() == ['babicka_1962.jpg'], 'poznámka nenašla přejmenovanou fotku')
        t_note = round((time.perf_counter() - t) * 1000)
        scan = Image.new('RGB', (2400, 3300), (246, 246, 243))
        rng = np.random.default_rng(1)
        for cx, cy, pw, ph, a in ((600, 800, 900, 650, 4.0), (1700, 850, 700, 950, -6.5), (1200, 2300, 1500, 1000, 1.5)):
            im = Image.fromarray((rng.random((ph, pw, 3)) * 60 + np.array([150, 120, 80])).astype(np.uint8))
            ImageDraw.Draw(im).ellipse((pw * .3, ph * .2, pw * .7, ph * .8), fill=(70, 50, 30))
            im = im.convert('RGBA').rotate(-a, expand=True, resample=Image.BICUBIC)
            scan.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)
        sp = os.path.join(folder, 'album_sken.jpg')
        scan.save(sp, quality=92)
        t = time.perf_counter()
        frames = oldphoto.frames(fotonalez.Scene(scan))
        t_find = round((time.perf_counter() - t) * 1000)
        need(len(frames) == 3 and abs(frames[1].angle + 6.5) < 0.8, f'digitalizace: {frames}')
        w.open_path(sp)
        _pump(app, 1.0)
        dlg = w.act_old_photos(run=False)
        dlg.resize(1180, 760)
        dlg.show()
        _until(app, lambda: dlg.view.scene is not None and dlg.view.shown is None and dlg.opening is None, 'hledání fotek v okně')
        dlg.describe()
        dlg.who.setText('Babička Anna a Jiří Žák, Šumava')
        dlg.when.setText('léto 1962')
        _pump(app, 0.5)                                          # náhled PŘED a PO
        dlg.grab().save(os.path.join(shots_dir, 'shot_oldphoto.png'))
        dlg.save()
        _until(app, lambda: dlg.saving is None, 'uložení fotek')
        made = sorted(n for n in os.listdir(folder) if n.startswith('album_sken_foto'))
        need(made == [f'album_sken_foto0{n}.png' for n in (1, 2, 3)], f'uložené fotky: {made}, {dlg.status.text()}')
        said, day = _said(os.path.join(folder, made[0]))
        need(said == 'Babička Anna a Jiří Žák, Šumava, léto 1962' and day == '1962:07:01 12:00:00|1962', f'popis v uložené fotce: {said!r}, {day!r}')
        packed = os.path.join(folder, 'sbalene.jxl')             # údaje sbalené přes brotli: je v sestaveném programu?
        imageio.ensure_plugins()
        scan.resize((240, 330)).save(packed, 'JXL', xmp=popis.facts('Děda', '1962')['xmp'], compress_metadata=True)
        need(_said(packed) == ('Děda, 1962', '1962:01:01 12:00:00|1962'), f'popis v JPEG XL: {_said(packed)}')
        dlg.close()
        w.do('undo')
        need(not [n for n in os.listdir(folder) if n.startswith('album_sken_foto')], 'Zpět uložené fotky neodstranilo')
        w.back_to_list()
        _pump(app, 0.3)
        import cv2
        return f'poznámka {t_note} ms, OpenCV {cv2.__version__}, 3 fotky na skenu za {t_find} ms, uložené a vrácené'
    _check(rep, 'ui_notes_photos_14', notes_and_photos)


def _said(path):
    from PIL import Image
    from .core import popis
    with Image.open(path) as im:
        return popis.read(im).text, popis.taken(im)


def _until(app, ok, what, seconds=30):
    from .selftest import _pump, need
    end = time.monotonic() + seconds
    while not ok():
        need(time.monotonic() < end, f'{what}: nedočkalo se ani za {seconds} s')
        _pump(app, 0.05)
