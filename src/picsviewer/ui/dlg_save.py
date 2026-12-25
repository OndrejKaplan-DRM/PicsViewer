"""Uložit jako / převod formátu (s odhadem velikosti souboru) a dávkový převod a přejmenování."""
import json
import os
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton,
                               QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from ..core import batch, formatdb, meta, safeio, saveimg
from . import dialogs
from .winsize import Scrolled, fit


class OptionsPanel(QWidget):
    """Volby kodéru podle formatdb.SAVE_OPTS (kvalita, komprese, bezztrátově…)."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.form = QFormLayout(self)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.widgets = {}

    def set_writer(self, writer, values=None):
        while self.form.rowCount():
            self.form.removeRow(0)
        self.widgets = {}
        values = values or {}
        for key, label, typ, default, rng in formatdb.SAVE_OPTS.get(writer, []):
            v = values.get(key, default)
            if typ == 'int':
                w = QSpinBox(minimum=rng[0], maximum=rng[1], value=int(v))
                w.valueChanged.connect(self.changed)
            elif typ == 'bool':
                w = QCheckBox()
                w.setChecked(bool(v))
                w.toggled.connect(self.changed)
            else:
                w = QComboBox()
                w.addItems(rng)
                w.setCurrentText(str(v))
                w.currentIndexChanged.connect(self.changed)
            w.setToolTip(formatdb.SAVE_TIPS.get((writer, key), ''))
            self.form.addRow(label + ':', w)
            self.widgets[key] = (typ, w)
        if not self.widgets:
            self.form.addRow(QLabel('Formát nemá volby.'))

    def values(self):
        out = {}
        for k, (typ, w) in self.widgets.items():
            out[k] = w.value() if typ == 'int' else w.isChecked() if typ == 'bool' else w.currentText()
        return out


def _format_combo():
    c = QComboBox()
    for f in formatdb.writable_formats():
        c.addItem(f'{f.name} ({f.exts[0]})', f.write)
    return c


def _load_opts(settings, writer):
    try:
        return json.loads(settings.get_raw('SaveAs', f'opts_{writer}', '{}'))
    except ValueError:
        return {}


class _Estimator(QObject):
    done = Signal(int, object)


class SaveAsDialog(QDialog):
    def __init__(self, parent, im, entry, folder, settings, strip=False, pages=1, animated=False):
        super().__init__(parent)
        self.setWindowTitle('Uložit jako / převést formát')
        self.im, self.s, self.entry, self.pages = im, settings, entry, pages
        fit(self, 560, 420)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        row = QHBoxLayout()
        self.folder = QLineEdit(folder)
        b = QPushButton('…')
        b.setFixedWidth(28)
        b.clicked.connect(self._browse)
        row.addWidget(self.folder, 1)
        row.addWidget(b)
        form.addRow('Složka:', row)
        stem = os.path.splitext(entry.name)[0] if entry else 'obrazek'
        self.name = QLineEdit(stem)
        form.addRow('Jméno:', self.name)
        self.fmt = _format_combo()
        form.addRow('Formát:', self.fmt)
        lay.addLayout(form)
        grp = QGroupBox('Volby formátu')
        gl = QVBoxLayout(grp)
        self.opts = OptionsPanel()
        gl.addWidget(self.opts)
        lay.addWidget(grp)
        self.keep = QCheckBox('Zachovat metadata (EXIF, profil ICC, DPI)')
        self.keep.setChecked(settings.get('files.keep_meta') and not strip)
        lay.addWidget(self.keep)
        self.all_pages = QCheckBox()
        self.all_pages.setVisible(pages > 1 and not animated)
        self.all_pages.clicked.connect(lambda: setattr(self, '_pages_chosen', True))
        self._pages_chosen = animated or pages < 2
        lay.addWidget(self.all_pages)
        self.estimate = QLabel()
        self.estimate.setWordWrap(True)
        self.desc = QLabel()
        self.desc.setWordWrap(True)
        self.desc.setStyleSheet('color:#444')
        lay.addWidget(self.estimate)
        lay.addWidget(self.desc)
        lay.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._gen = 0
        self._est = _Estimator()
        self._est.done.connect(self._est_done)
        self._timer = QTimer(self, singleShot=True, interval=350, timeout=self._start_estimate)
        last = settings.get_raw('SaveAs', 'last_format', 'PNG')
        if entry and entry.fmt and entry.fmt.writable and not settings.get_raw('SaveAs', 'last_format'):
            last = entry.fmt.write
        i = self.fmt.findData(last)
        self.fmt.setCurrentIndex(max(0, i))
        self.fmt.currentIndexChanged.connect(self._fmt_changed)
        self.opts.changed.connect(self._timer.start)
        self.keep.toggled.connect(self._timer.start)
        self._fmt_changed()

    def _browse(self):
        p = QFileDialog.getExistingDirectory(self, 'Složka', self.folder.text())
        if p:
            self.folder.setText(os.path.normpath(p))

    def writer(self):
        return self.fmt.currentData()

    def _fmt_changed(self):
        w = self.writer()
        self.opts.set_writer(w, _load_opts(self.s, w))
        f = formatdb.by_writer(w)
        self.desc.setText(f.desc if f else '')
        self._pages_hint()
        self._timer.start()

    def _pages_hint(self):
        """Do TIFF a PDF jdou bez dalšího všechny strany; do JPEG nebo PNG jen ta, která je vidět, dokud se nezaškrtne víc."""
        one = self.writer() in saveimg.MULTIPAGE
        if not self._pages_chosen:
            self.all_pages.setChecked(one)
        self.all_pages.setText(f'Všechny strany ({self.pages}) ' + ('do jednoho souboru' if one else
                               'jako samostatné soubory jméno_s01, jméno_s02…'))

    def whole(self):
        return self.pages > 1 and self.all_pages.isChecked()

    def _start_estimate(self):
        self._gen += 1
        gen, w, o, keep = self._gen, self.writer(), self.opts.values(), self.keep.isChecked()
        self.estimate.setText('Odhad velikosti: počítám…')
        im = self.im

        def work():
            try:
                data = saveimg.encode(im, w, o, keep)
                n = len(data), '' if w != 'TIFF' or saveimg.compression_of(data) == o['compression'] else formatdb.SAVE_TIPS[w, 'compression']
            except Exception as e:   # noqa: BLE001
                n = e
            self._est.done.emit(gen, n)
        threading.Thread(target=work, daemon=True).start()

    def _est_done(self, gen, n):
        if gen != self._gen:
            return
        if isinstance(n, Exception):
            self.estimate.setText(f'Tento formát obrázek neuloží: {n}')
        else:
            size, note = n
            per_pixel = meta.num(size * 8 / (self.im.width * self.im.height), 2)
            self.estimate.setText(f'Odhad velikosti: <b>{meta.short_size(size)}</b> ({per_pixel} bitů/pixel)' + (f'<br>{note}' if note else ''))

    def path(self):
        f = formatdb.by_writer(self.writer())
        return os.path.join(self.folder.text().strip(), self.name.text().strip() + formatdb.default_ext(f))

    def _accept(self):
        from ..core.fileops import check_name
        err = check_name(self.name.text().strip() + '.x')
        if err:
            QMessageBox.warning(self, 'Jméno', err)
            return
        try:
            os.makedirs(self.folder.text().strip(), exist_ok=True)
        except OSError as ex:
            QMessageBox.warning(self, 'Složka', f'Složku nejde vytvořit: {ex.strerror or ex}')
            return
        p = self.path()
        if self.pages > 1 and self.entry is not None and not self.entry.inner and os.path.exists(p) \
                and safeio.same_file(p, self.entry.real):
            QMessageBox.warning(self, 'Uložit jako', f'„{self.entry.name}“ má {self.pages} stran nebo snímků a přepsáním '
                                'by se původní soubor nahradil jinou podobou. Zvolte jiné jméno.')
            return
        if self.whole() and self.writer() not in saveimg.MULTIPAGE:
            pass                                    # číslované soubory: existující jména dostanou (2)
        elif os.path.exists(p) and QMessageBox.question(self, 'Přepsat', f'Soubor existuje:\n{p}\n\nPřepsat?') \
                != QMessageBox.StandardButton.Yes:
            return
        self.s.set_raw('SaveAs', 'last_format', self.writer())
        self.s.set_raw('SaveAs', f'opts_{self.writer()}', json.dumps(self.opts.values()))
        self.accept()

    def values(self):
        return self.path(), self.writer(), self.opts.values(), self.keep.isChecked()


class BatchDialog(QDialog):
    def __init__(self, parent, entries, settings):
        super().__init__(parent)
        self.setWindowTitle('Dávkový převod a přejmenování')
        self.entries, self.s = entries, settings
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel(f'<b>Souborů: {len(entries)}</b> (vybrané v seznamu; bez výběru celá složka)'))
        form = QFormLayout()
        base = os.path.dirname(entries[0].real) if entries else ''
        row = QHBoxLayout()
        self.out = QLineEdit(settings.get_raw('Batch', 'out', '') or os.path.join(base, 'Prevedeno'))
        b = QPushButton('…')
        b.setFixedWidth(28)
        b.clicked.connect(lambda: self._browse())
        row.addWidget(self.out, 1)
        row.addWidget(b)
        form.addRow('Výstupní složka:', row)
        self.same = QCheckBox('do stejné složky jako zdroj')
        form.addRow('', self.same)
        self.r_conv = QRadioButton('Převést formát (a případně zmenšit)')
        self.r_ren = QRadioButton('Jen přejmenovat / kopírovat (bez převodu)')
        self.r_conv.setChecked(True)
        form.addRow('Akce:', self.r_conv)
        form.addRow('', self.r_ren)
        self.fmt = _format_combo()
        self.fmt.setCurrentIndex(max(0, self.fmt.findData(settings.get_raw('Batch', 'format', 'JPEG'))))
        form.addRow('Formát:', self.fmt)
        lay.addLayout(form)
        g1 = QGroupBox('Volby formátu')
        l1 = QVBoxLayout(g1)
        self.opts = OptionsPanel()
        l1.addWidget(self.opts)
        lay.addWidget(g1)
        self.g_resize = self._size_group()
        lay.addWidget(self.g_resize)
        lay.addWidget(self._names_group())
        self.keep = QCheckBox('Zachovat metadata (EXIF, ICC)')
        self.keep.setChecked(settings.get('files.keep_meta'))
        lay.addWidget(self.keep)
        self.pages = QCheckBox('PDF, TIFF a dokumenty: převést všechny strany (jinak jen první)')
        self.pages.setChecked(True)
        lay.addWidget(self.pages)
        self.warn = QLabel()
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet('color:#b26a00')
        outer = QVBoxLayout(self)
        outer.addWidget(Scrolled(body), 1)
        outer.addWidget(self.warn)
        bb = QDialogButtonBox()
        self.run_btn = bb.addButton('Spustit', QDialogButtonBox.ButtonRole.AcceptRole)
        bb.addButton(QDialogButtonBox.StandardButton.Close)
        bb.accepted.connect(self._run)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)
        self.fmt.currentIndexChanged.connect(self._fmt_changed)
        self.tpl.textChanged.connect(self._update_preview)
        self.start.valueChanged.connect(self._update_preview)
        self.r_ren.toggled.connect(self._mode_changed)
        self.rmode.currentIndexChanged.connect(lambda: self.rv2.setEnabled(self.rmode.currentData() == 'box'))
        self.rv2.setEnabled(False)
        self._fmt_changed()
        self._mode_changed()
        fit(self, 640, 700)

    def _size_group(self):
        g = QGroupBox('Změna velikosti')
        g.setCheckable(True)
        g.setChecked(False)
        row = QHBoxLayout(g)
        self.rmode = QComboBox()
        for k, t in (('long', 'Delší strana (px)'), ('percent', 'Procenta'), ('box', 'Do rámečku š × v')):
            self.rmode.addItem(t, k)
        self.rv1 = QSpinBox(minimum=1, maximum=65000, value=1920)
        self.rv2 = QSpinBox(minimum=1, maximum=65000, value=1080)
        self.shrink = QCheckBox('jen zmenšovat')
        self.shrink.setChecked(True)
        for w in (self.rmode, self.rv1, QLabel('×'), self.rv2, self.shrink):
            row.addWidget(w)
        return g

    def _names_group(self):
        g = QGroupBox('Jména souborů')
        form = QFormLayout(g)
        self.tpl = QLineEdit(self.s.get_raw('Batch', 'template', '{jmeno}'))
        form.addRow('Šablona:', self.tpl)
        form.addRow('', QLabel('{jmeno} původní jméno · {n} pořadí · {n:4} 4 číslice<br>'
                               '{porizeno} datum pořízení · {datum} dnes · {s}×{v} rozměry'))
        self.start = QSpinBox(minimum=0, maximum=999999, value=1)
        form.addRow('Číslovat od:', self.start)
        self.policy = QComboBox()
        for k, t in (('rename', 'přidat (2), (3)…'), ('overwrite', 'přepsat'), ('skip', 'přeskočit')):
            self.policy.addItem(t, k)
        form.addRow('Když soubor existuje:', self.policy)
        self.preview = QLabel()
        self.preview.setStyleSheet('color:#333')
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)     # dlouhá jména okno neroztáhnou
        form.addRow('Ukázka:', self.preview)
        return g

    def _browse(self):
        p = QFileDialog.getExistingDirectory(self, 'Výstupní složka', self.out.text())
        if p:
            self.out.setText(os.path.normpath(p))

    def _fmt_changed(self):
        w = self.fmt.currentData()
        self.opts.set_writer(w, _load_opts(self.s, w))
        self._update_preview()

    def _mode_changed(self):
        conv = self.r_conv.isChecked()
        for w in (self.fmt, self.opts, self.g_resize, self.keep, self.pages):
            w.setEnabled(conv)
        self._update_preview()

    def _update_preview(self):
        f = formatdb.by_writer(self.fmt.currentData())
        names = []
        for i, e in enumerate(self.entries[:3]):
            ext = formatdb.default_ext(f) if self.r_conv.isChecked() else os.path.splitext(e.name)[1]
            names.append(batch.expand_template(self.tpl.text() or '{jmeno}', e, self.start.value() + i,
                                               len(self.entries)) + ext)
        self.preview.setText(', '.join(names) + (' …' if len(self.entries) > 3 else ''))
        self.warn.setText('' if len(set(names)) == len(names) else
                          'Šablona dává víc souborům stejné jméno. Nic se nepřepíše, další dostanou (2), (3)… '
                          'Pořadové číslo přidá {n}.')

    def job(self):
        rs = None
        if self.g_resize.isChecked() and self.r_conv.isChecked():
            m = self.rmode.currentData()
            rs = {'mode': m, 'value': self.rv1.value(), 'w': self.rv1.value(), 'h': self.rv2.value(),
                  'shrink_only': self.shrink.isChecked()}
        return batch.BatchJob(self.entries, '' if self.same.isChecked() else self.out.text().strip(),
                              self.fmt.currentData() if self.r_conv.isChecked() else None, self.opts.values(),
                              self.tpl.text() or '{jmeno}', rs, self.keep.isChecked(),
                              self.s.get('view.exif_rotate'), self.policy.currentData(), self.start.value(),
                              self.pages.isChecked())

    def _run(self):
        job = self.job()
        self.s.set_raw('Batch', 'out', self.out.text().strip())
        self.s.set_raw('Batch', 'format', self.fmt.currentData())
        self.s.set_raw('Batch', 'template', self.tpl.text())
        prog = dialogs.Progress(self, 'Dávkové zpracování', len(job.entries))
        mk = getattr(self.parent(), 'rec', None)
        rec = mk('Dávkový převod' if job.writer else 'Dávkové přejmenování') if mk else None
        try:
            outputs, errors = batch.run(job, prog.step, rec)
        finally:
            if rec is not None:
                rec.commit()
        prog.close()
        errors += job.notes
        msg = (f'Hotovo: {len(outputs)} souborů' + (f', upozornění: {len(errors)}' if errors else '')
               + ('\nCelou dávku vrátí Ctrl+Z.' if outputs and getattr(self.parent(), 'journal', None) else ''))
        box = QMessageBox(self)
        box.setWindowTitle('Dávkové zpracování')
        box.setText(msg)
        if errors:
            box.setDetailedText('\n'.join(errors))
        open_btn = box.addButton('Otevřít výstupní složku', QMessageBox.ButtonRole.ActionRole) if outputs else None
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()
        if open_btn is not None and box.clickedButton() == open_btn:
            self.parent().navigate(os.path.dirname(outputs[0]))
            self.accept()

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not self.run_btn.hasFocus():
            return
        super().keyPressEvent(ev)
