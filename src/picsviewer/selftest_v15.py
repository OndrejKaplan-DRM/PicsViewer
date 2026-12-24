"""Samotest verze 1.5 (volá selftest._ui): hledání funkcí a čtení textu přes OCR-boy (napodobenina = dávka se záznamem)."""
import json
import os
import sys
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontMetrics, QImage, QPainter

SLOVA = [('Faktura', 60, 60, 'ok'), ('číslo', 300, 60, 'ok'), ('l2', 470, 60, 'nejiste'),
         ('Celkem', 60, 160, 'ok'), ('1 250,00', 420, 160, 'ok'), ('Kč', 700, 160, 'rukou')]


def fake_ocrboy(folder, image):
    """Složka „OCRboy“ s nastroj.json a skriptem, který vypíše připravený průběh a zkopíruje připravený model."""
    os.makedirs(folder, exist_ok=True)
    im = QImage(900, 300, QImage.Format.Format_RGB32)
    im.fill(Qt.GlobalColor.white)
    font = QFont()
    font.setPixelSize(40)
    fm = QFontMetrics(font)
    p = QPainter(im)
    p.setFont(font)
    box = {}
    for t, x, y, _s in SLOVA:
        p.drawText(x, y + fm.ascent(), t)
        box[t] = [x, y, x + fm.horizontalAdvance(t), y + fm.height()]
    p.end()
    im.save(image)
    k = 72 / 96
    rows = [[w for w in SLOVA if w[2] == y] for y in (60, 160)]
    pt = lambda b: [v * k for v in b]
    lines = [{'velikost': 20, 'slova': [{'text': t, 'box': pt(box[t]), 'stav': s, 'jistota': 1.0 if s == 'ok' else 0.4,
                                         'proc': [] if s == 'ok' else ['„l“: motory l / 1']} for t, _x, _y, s in r]} for r in rows]
    full = [{'words': [{'text': t, 'box': pt(box[t]), 'chars': [{'c': c, **({'ab': 'l|1'} if c == 'l' and t == 'l2' else {})}
                                                                for c in t]} for t, _x, _y, _s in r]} for r in rows]
    table = {'kind': 'table', 'rows': 1, 'cols': 2, 'ruled': True, 'cells': [
        {'r': 0, 'c': 0, 'lines': [{'words': full[1]['words'][:1]}]}, {'r': 0, 'c': 1, 'lines': [{'words': full[1]['words'][1:]}]}]}
    model = {'smlouva': 1, 'pdf': {'strany': [{'strana': 1, 'rozmer': [900 * k, 300 * k], 'radky': lines}]},
             'pages': [{'index': 0, 'lines': full, 'prep': {'body': {'dpi': 96}},
                        'blocks': [{'kind': 'heading', 'lines': [full[0]]}, table]}]}
    span = [[min(box[w[0]][0] for w in r) - 6, r[0][2] - 4, max(box[w[0]][2] for w in r) + 6, r[0][2] + 56] for r in rows]
    evs = [{'krok': 'nacteno', 'stran': 1}, {'krok': 'strana', 'strana': 1},
           {'krok': 'puvodni', 'obraz': image, 'w': 900, 'h': 300, 'meritko': 1.0, 'rohy': None},
           {'krok': 'upraveno', 'obraz': image, 'kroky': []}, {'krok': 'radky', 'boxy': span}]
    evs += [{'krok': 'cte_a', 'i': i, 'text': ' '.join(w[0] for w in r)} for i, r in enumerate(rows)]
    evs += [{'krok': 'hlas', 'i': i, 'slova': [[w[0], box[w[0]], w[3] != 'ok'] for w in r]} for i, r in enumerate(rows)]
    evs += [{'krok': 'strana_hotova', 'strana': 1, 'ke_kontrole': 2}, {'krok': 'hotovo'}]
    with open(os.path.join(folder, 'prubeh.jsonl'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(json.dumps(e, ensure_ascii=False) for e in evs) + '\n')
    with open(os.path.join(folder, 'model.json'), 'w', encoding='utf-8') as fh:
        json.dump(model, fh, ensure_ascii=False)
    win = sys.platform == 'win32'
    cli = 'OCRboy-cli.cmd' if win else 'OCRboy-cli.sh'
    text = ('@echo off\r\ntype "%~dp0prubeh.jsonl"\r\ncopy /y "%~dp0model.json" "%~4" >nul\r\n' if win else
            '#!/bin/sh\nd=$(dirname "$0")\ncat "$d/prubeh.jsonl"\ncp "$d/model.json" "$4"\n')
    with open(os.path.join(folder, cli), 'w', encoding='ascii', newline='') as fh:
        fh.write(text)
    if not win:
        os.chmod(os.path.join(folder, cli), 0o755)
    with open(os.path.join(folder, 'nastroj.json'), 'w', encoding='utf-8') as fh:
        json.dump({'id': 'ocr-boy', 'nazev': 'OCR-boy', 'verze': 'test', 'smlouva': 1, 'cli': cli}, fh)
    return folder


def run_ui(rep, app, w, shots_dir):
    from .selftest import _check, _pump, need

    def shot(dlg, name):
        dlg.grab().save(os.path.join(shots_dir, f'shot_{name}.png'))

    def palette():
        t = time.perf_counter()
        dlg = w.act_palette(run=False)
        dlg.show()
        ms = round((time.perf_counter() - t) * 1000)
        dlg.edit.setText('precist text')
        _pump(app, 0.2)
        first = dlg.list.item(0).data(Qt.ItemDataRole.UserRole)
        need(first[1] == 'ocr', f'hledání „precist text“ → {first}')
        dlg.edit.setText('otocit')
        _pump(app, 0.2)
        shot(dlg, 'palette')
        dlg.close()
        return f'okno za {ms} ms'
    _check(rep, 'ui_palette_15', palette)

    def ocr():
        from .core import ocrboy
        folder = os.path.join(str(w.paths.home), 'ocr15')
        os.makedirs(folder, exist_ok=True)
        img = os.path.join(folder, 'uctenka.png')
        old = w.s.get('files.ocrboy')
        w.s.set('files.ocrboy', fake_ocrboy(os.path.join(folder, 'OCRboy'), img))
        ocrboy.reset()
        try:
            w.open_path(img)
            _pump(app, 0.8)
            t = time.perf_counter()
            dlg = w.act_ocr()
            job, snap = dlg.job, False
            while job.state == 'cte' and time.perf_counter() - t < 30:
                _pump(app, 0.02)
                if job.lines and not snap:
                    dlg._refresh_live()
                    shot(dlg, 'ocr_live')
                    snap = True
            need(job.state == 'hotovo', f'čtení skončilo: {job.state} {job.error}')
            r = dlg.review
            need([x.text for x in r.disp] == ['l2', 'Kč'], f'sporná slova {[x.text for x in r.disp]}')
            need(r.sugs[0].text() == '12', f'návrh opravy {r.sugs[0].text()}')
            _pump(app, 0.2)
            shot(dlg, 'ocr_review')
            r.sugs[0].click()
            r.approve()
            out = dlg.save()
            names = sorted(os.listdir(out))
            need(names == ['data', 'uctenka.docx', 'uctenka.txt', 'uctenka.xlsx', 'uctenka_zprava.txt'], f'výstup {names}')
            dlg.close()
            return f'přečteno a uloženo za {round((time.perf_counter() - t) * 1000)} ms: {", ".join(names)}'
        finally:
            w.s.set('files.ocrboy', old)
            ocrboy.reset()
            w.back_to_list()
            _pump(app, 0.2)
    _check(rep, 'ui_ocr_15', ocr)
