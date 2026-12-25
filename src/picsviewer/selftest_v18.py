"""Samotest verze 1.8 (volá selftest._ui): převod schématu na čáry, hledání podle vzoru, uložení a exporty v hotovém exe."""
import os
import time


def _schema(path):
    """Obvod na čtverečkovaném papíře: tři stejné součástky (jedna na výšku), žárovka a popisky."""
    from PIL import Image, ImageDraw, ImageFont
    up = 3
    im = Image.new('RGB', (1200 * up, 900 * up), '#fbfaf4')
    d = ImageDraw.Draw(im)

    def line(*pts, w=5, ink='#1c1c22'):
        d.line([(x * up, y * up) for x, y in pts], fill=ink, width=round(w * up), joint='curve')
    for i in range(1, 30):
        line((40 * i, 0), (40 * i, 900), w=1.4, ink='#bcd3e6')
    for i in range(1, 23):
        line((0, 40 * i), (1200, 40 * i), w=1.4, ink='#bcd3e6')
    line((210, 210), (330, 210))
    line((450, 210), (690, 210))
    line((810, 210), (1010, 210), (1010, 390))
    line((1010, 510), (1010, 710), (645, 710))
    line((555, 710), (210, 710), (210, 210))
    for x, y in ((390, 210), (750, 210)):
        line((x - 60, y - 20), (x + 60, y - 20), (x + 60, y + 20), (x - 60, y + 20), (x - 60, y - 20))
        line((x - 40, y + 50), (x + 30, y - 50), w=3)
    line((990, 390), (1030, 390), (1030, 510), (990, 510), (990, 390))
    line((1060, 490), (960, 420), w=3)
    d.ellipse([v * up for v in (600 - 47, 710 - 47, 600 + 47, 710 + 47)], outline='#1c1c22', width=5 * up)
    font = ImageFont.load_default(size=30 * up)
    for x, y, t in ((350, 275, 'R1 470'), (710, 275, 'R2 1k'), (840, 470, 'R3 10k'), (560, 775, 'E10')):
        d.text((x * up, y * up), t, font=font, fill='#1c1c22')
    im.resize((1200, 900), Image.Resampling.BOX).save(path)


def run_ui(rep, app, w, shots_dir):
    from .selftest import _check, _pump, need

    def wait(done, what, limit=60):
        end = time.time() + limit
        while not done():
            need(time.time() < end, f'{what} nedoběhlo za {limit} s')
            _pump(app, .03)

    def vectors():
        folder = os.path.join(str(w.paths.home), 'vykresy18')
        os.makedirs(folder, exist_ok=True)
        src = os.path.join(folder, 'schema.png')
        _schema(src)
        with open(src, 'rb') as f:
            original = f.read()
        w.navigate(folder)
        w.open_path(src)
        _pump(app, .5)
        t = time.perf_counter()
        dlg = w.act_vector()
        c = dlg.canvas
        wait(lambda: dlg.job is None, 'rozpoznání')
        took = time.perf_counter() - t
        dlg._grow.stop()                                         # kreslení výsledku zleva doprava je jen podívaná
        c.hidden = set()
        kinds = [s.kind for s in c.d.shapes.values()]
        need(kinds.count('lomena') >= 3 and kinds.count('kruh') == 1 and kinds.count('text') >= 4, f'rozpoznáno: {dlg.status.text()}')
        need('Linky papíru' in dlg.status.text(), f'čtverečky papíru: {dlg.status.text()}')
        dlg.look()
        dlg.find.from_box(300, 140, 480, 268)
        wait(lambda: dlg.find.job is None, 'hledání')
        at = sorted((*q.at, q.turn % 180) for q in dlg.find.good())
        need(len(at) == 2 and all(abs(u - v) < 12 for q, r in zip(at, ((750, 210, 0), (1010, 450, 90))) for u, v in zip(q, r)), f'podobná místa: {at}')
        _pump(app, .3)
        dlg.grab().save(os.path.join(shots_dir, 'shot_vektor.png'))
        dlg.find.clear()
        n = len(c.d.shapes)
        c.select([next(s.id for s in c.d.shapes.values() if s.kind == 'kruh')])
        dlg.delete()
        need(len(c.d.shapes) == n - 1, 'mazání')
        c.undo()
        need(len(c.d.shapes) == n, 'Zpět')
        svg = dlg.save()
        need(svg == os.path.join(folder, 'schema.svg'), f'uloženo do {svg}')
        sizes = {}
        for kind, start in (('dxf', b'0\r\nSECTION'), ('pdf', b'%PDF'), ('png', b'\x89PNG')):
            p = dlg.export(kind, os.path.join(folder, f'export.{kind}'))
            with open(p, 'rb') as f:
                data = f.read()
            need(data.startswith(start), f'export {kind}: {data[:20]}')
            sizes[kind] = len(data) // 1024
        dlg.close()
        with open(src, 'rb') as f:
            need(f.read() == original, 'originál se změnil')
        w.open_path(svg)                                         # vlastní výkres musí umět ukázat i prohlížeč
        _pump(app, .8)
        w.grab().save(os.path.join(shots_dir, 'shot_vektor_svg.png'))
        w.back_to_list()
        return f'{len(kinds)} tvarů za {took:.1f} s, 2 podobná místa, exporty {sizes} kB'
    _check(rep, 'ui_vectors_18', vectors)
