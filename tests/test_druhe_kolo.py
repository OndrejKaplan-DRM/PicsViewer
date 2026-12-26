"""Druhé kolo prověrky PicsVieweru 1.7.1: Zpět, záloha smazaných souborů a zamčené soubory nesmějí nic ztratit."""
import os
import time

import pytest

from picsviewer.core import batch, fileops, vfs, xmpmeta
from picsviewer.core.filejournal import ConflictError, FileJournal

WIN = os.name == 'nt'


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as fh:
        fh.write(text)


def read(p):
    with open(p, encoding='utf-8') as fh:
        return fh.read()


def tree(folder):
    paths = [os.path.join(r, f) for r, _d, fs in os.walk(folder) for f in fs]
    return {os.path.relpath(p, folder): read(p) for p in paths}


def everywhere(tmp_path):
    """Obsah všech souborů v pracovní složce i v záloze programu."""
    return [read(os.path.join(r, f)) for r, _d, fs in os.walk(tmp_path) for f in fs if f != 'journal.json']


def files(folder):
    return sorted((e for e in vfs.list_dir(str(folder)) if e.kind == 'file'), key=lambda e: e.name)


def rename(j, folder, old, new):
    with j.record('Přejmenování') as rec:
        fileops.rename(vfs.entry_for(os.path.join(str(folder), old)), new, rec)


@pytest.fixture()
def data(tmp_path):
    (tmp_path / 'data').mkdir()
    return tmp_path / 'data'


@pytest.fixture()
def jr(tmp_path):
    return FileJournal(str(tmp_path / 'BackUp'))


@pytest.fixture()
def busy(monkeypatch):
    """`busy.add(cesta)`: soubor drží jiný program, nejde přejmenovat, nahradit ani smazat, a složka s ním taky ne.

    `busy.disks = True`: záloha programu je na jiném disku než data (přejmenování mezi nimi nejde, jen kopie).
    """
    class Busy(set):
        disks = False
        opened = []

        def add(self, p):
            super().add(os.path.realpath(p))
            if WIN:
                self.opened.append(open(p, encoding='utf-8'))    # noqa: SIM115 – ve Windows stačí mít soubor otevřený

        def clear(self):
            super().clear()
            while self.opened:
                self.opened.pop().close()

    b = Busy()

    def check(p):
        for x in b:
            full = os.path.realpath(p) if os.path.isabs(str(p)) else None      # rmtree v Linuxu maže jen jménem
            if x == full or (full and x.startswith(full + os.sep)) or (full is None and str(p) == os.path.basename(x)):
                raise PermissionError(13, 'Soubor používá jiný proces', str(p))

    def guard(name, two):
        real = getattr(os, name)

        def run(a, *rest, **kw):
            if not WIN:
                check(a)
                if two and name == 'replace':
                    check(rest[0])
            if two and b.disks and ('BackUp' in str(a)) != ('BackUp' in str(rest[0])):
                raise OSError(18, 'Jiný disk', str(a))
            return real(a, *rest, **kw)
        monkeypatch.setattr(os, name, run)

    for name, two in (('rename', True), ('replace', True), ('unlink', False), ('remove', False)):
        guard(name, two)
    yield b
    b.clear()


# ---------- 1. smazání složky, ve které je jeden soubor otevřený (disk bez Koše) ----------
@pytest.mark.parametrize('disks', [False, True], ids=['tyz_disk', 'jiny_disk'])
def test_smazani_slozky_s_otevrenym_souborem_nic_neztrati(data, jr, busy, disks):
    busy.disks = disks
    for i in range(6):
        write(str(data / 'dovolena' / f'f{i}.txt'), f'obsah {i}')
    before = tree(data)
    busy.add(str(data / 'dovolena' / 'f3.txt'))
    with jr.record('Smazání') as rec:
        done, errors = fileops.delete([vfs.entry_for(str(data / 'dovolena'))], 'zaloha', rec)
    assert not done and errors
    busy.clear()
    if jr.last_done():
        jr.undo()
    assert tree(data) == before


def test_presun_slozky_mezi_disky_s_otevrenym_souborem(data, tmp_path, jr, busy):
    busy.disks = True
    target = tmp_path / 'BackUp_jiny_disk'
    target.mkdir()
    for i in range(6):
        write(str(data / 'dovolena' / f'f{i}.txt'), f'obsah {i}')
    before = tree(data)
    busy.add(str(data / 'dovolena' / 'f3.txt'))
    with jr.record('Přesun') as rec:
        done, _skipped, errors = fileops.transfer([vfs.entry_for(str(data / 'dovolena'))], str(target), True, rec=rec)
    assert not done and errors
    busy.clear()
    if jr.last_done():
        jr.undo()
    assert tree(data) == before
    assert not tree(target), 'v cíli zůstala napůl přesunutá složka'


# ---------- 2. záloha je jediné místo, kde smazaný soubor z disku bez Koše ještě je ----------
def test_smazany_soubor_prezije_sto_dalsich_akci(data, tmp_path, jr):
    write(str(data / 'smazany.txt'), 'SMAZANÝ')
    write(str(data / 'x0.txt'), 'x')
    with jr.record('Smazání') as rec:
        fileops.delete([vfs.entry_for(str(data / 'smazany.txt'))], 'zaloha', rec)
    for i in range(110):
        rename(jr, data, f'x{i}.txt', f'x{i + 1}.txt')
    assert 'SMAZANÝ' in everywhere(tmp_path)
    assert len(jr.entries) <= 101


def test_smazane_soubory_nezmizi_kvuli_limitu_mista(data, tmp_path):
    j = FileJournal(str(tmp_path / 'BackUp'), max_mb=1)
    for i in range(4):
        write(str(data / f'video{i}.txt'), str(i) * 400_000)
        with j.record('Smazání') as rec:
            fileops.delete([vfs.entry_for(str(data / f'video{i}.txt'))], 'zaloha', rec)
    assert sorted(x[0] for x in everywhere(tmp_path)) == ['0', '1', '2', '3']


def test_plna_zaloha_se_pred_mazanim_ohlasi(win, tmp_path, monkeypatch):
    from picsviewer.core import trash
    from picsviewer.ui import deleting
    monkeypatch.setattr(trash, 'available', lambda p: False)
    win.s.set('files.journal_mb', 50)                    # smazaným souborům patří polovina, tedy 25 MB
    folder = tmp_path / 'karta'
    for i in range(3):
        write(str(folder / f'v{i}.txt'), 'x' * 10 * 2**20)
    how = []
    for e in files(folder):
        groups = deleting.plan(win, [e])
        how.append(next(k for k, v in groups.items() if v))
        with win.rec('Smazání') as rec:
            fileops.delete(groups['zaloha'], 'zaloha', rec)
    assert how == ['zaloha', 'zaloha', 'natrvalo'], 'třetí soubor se do zálohy nevejde, program to musí říct předem'


# ---------- 3. Zpět nesmí odnést cizí práci ----------
def test_zpet_u_nove_slozky_se_zepta_na_cizi_soubor(data, tmp_path, jr):
    with jr.record('Nová složka') as rec:
        fileops.new_folder(str(data), 'Vybrané', rec)
    write(str(data / 'Vybrané' / 'cizi.txt'), 'CIZÍ PRÁCE')          # nakopíroval Průzkumník
    write(str(data / 'a.txt'), 'a')
    with pytest.raises(ConflictError, match='ve složce'):
        jr.undo()
    jr.undo(force=True)                                              # i přes „pokračovat přesto“ musí zůstat v záloze
    rename(jr, data, 'a.txt', 'b.txt')
    assert 'CIZÍ PRÁCE' in everywhere(tmp_path)


def test_zpet_u_kopie_slozky_se_zepta_na_upravenou_kopii(data, tmp_path, jr):
    write(str(data / 'zdroj' / 'x.txt'), 'původní')
    (data / 'cil').mkdir()
    with jr.record('Kopie') as rec:
        fileops.transfer([vfs.entry_for(str(data / 'zdroj'))], str(data / 'cil'), rec=rec)
    write(str(data / 'cil' / 'zdroj' / 'x.txt'), 'UPRAVENÁ KOPIE')
    with pytest.raises(ConflictError, match='ve složce'):
        jr.undo()
    assert read(str(data / 'cil' / 'zdroj' / 'x.txt')) == 'UPRAVENÁ KOPIE'


def test_zpet_u_nedotcene_slozky_se_nepta(data, jr):
    write(str(data / 'zdroj' / 'x.txt'), 'původní')
    (data / 'cil').mkdir()
    with jr.record('Kopie') as rec:
        fileops.transfer([vfs.entry_for(str(data / 'zdroj'))], str(data / 'cil'), rec=rec)
    write(str(data / 'cil' / 'zdroj' / 'Thumbs.db'), 'zakládá Průzkumník sám')
    jr.undo()
    assert not (data / 'cil' / 'zdroj').exists()
    jr.redo()
    assert read(str(data / 'cil' / 'zdroj' / 'x.txt')) == 'původní'


# ---------- 4. „Pokračovat přesto“: slib dialogu, že se současná podoba neztratí ----------
def test_presto_neprepise_cizi_soubor_na_puvodnim_miste(data, tmp_path, jr):
    write(str(data / 'a.txt'), 'moje')
    rename(jr, data, 'a.txt', 'b.txt')
    write(str(data / 'a.txt'), 'CIZÍ NOVÝ')
    with pytest.raises(ConflictError):
        jr.undo()
    jr.undo(force=True)
    assert read(str(data / 'a.txt')) == 'moje'
    assert 'CIZÍ NOVÝ' in everywhere(tmp_path)


def test_presto_odlozena_verze_prezije_dalsi_akci(data, tmp_path, jr):
    write(str(data / 'a.txt'), 'v1')
    write(str(data / 'c.txt'), 'c')
    with jr.record('Uložení') as rec:
        rec.will_write(str(data / 'a.txt'))
        write(str(data / 'a.txt'), 'v2')
    write(str(data / 'a.txt'), 'CIZÍ ÚPRAVA')
    with pytest.raises(ConflictError):
        jr.undo()
    jr.undo(force=True)
    assert read(str(data / 'a.txt')) == 'v1'
    rename(jr, data, 'c.txt', 'd.txt')                               # nová akce zahodí vrácené záznamy
    assert 'CIZÍ ÚPRAVA' in everywhere(tmp_path)


# ---------- 5. Zpět je všechno, nebo nic ----------
@pytest.mark.parametrize('kind', ['prejmenovani', 'prepsani'])
def test_zpet_se_zamcenym_souborem_je_vsechno_nebo_nic(data, jr, busy, kind):
    for i in range(5):
        write(str(data / f'f{i}.txt'), f'obsah {i}')
    before = tree(data)
    with jr.record('Dávka') as rec:
        if kind == 'prejmenovani':
            batch.run(batch.BatchJob(files(data), writer=None, template='nove_{n}'), rec=rec)
        else:
            for i in range(5):
                rec.will_write(str(data / f'f{i}.txt'))
                write(str(data / f'f{i}.txt'), f'NOVÝ {i}')
    after = tree(data)
    busy.add(str(data / ('nove_03.txt' if kind == 'prejmenovani' else 'f2.txt')))
    with pytest.raises(OSError):
        jr.undo()
    assert tree(data) == after, 'nepovedené Zpět nechalo dávku napůl vrácenou'
    busy.clear()
    jr.undo()                                                        # podruhé bez dotazu a celé
    assert tree(data) == before


# ---------- 6. dotaz „od té doby se změnilo“ jen tehdy, když je to pravda ----------
def test_zpet_se_po_vraceni_stitku_zbytecne_nepta(data, jr):
    from PIL import Image
    p = str(data / 'a.jpg')
    Image.new('RGB', (60, 40), 'red').save(p, quality=95)
    with jr.record('Přejmenování') as rec:
        fileops.rename(vfs.entry_for(p), 'b.jpg', rec)
    p = str(data / 'b.jpg')
    time.sleep(0.01)
    with jr.record('Štítky') as rec:
        xmpmeta.write(p, rating=4, keywords=['moře'], mode='embed', rec=rec)
    jr.undo()
    jr.undo()                                 # dřív: „b.jpg: od té doby změněn“, i když ho měnil jen program sám
    assert os.path.exists(str(data / 'a.jpg'))


def save_rename_tag(folder, jr, between=lambda p: None):
    """Uložit a.jpg → přejmenovat na b.jpg → dát hvězdičky; `between` smí mezitím do souboru sáhnout."""
    from PIL import Image
    p = str(folder / 'a.jpg')
    Image.new('RGB', (60, 40), 'red').save(p, quality=95)
    with jr.record('Uložení') as rec:
        rec.will_write(p)
        Image.new('RGB', (61, 40), 'blue').save(p, quality=95)
    with jr.record('Přejmenování') as rec:
        fileops.rename(vfs.entry_for(p), 'b.jpg', rec)
    p = str(folder / 'b.jpg')
    between(p)
    with jr.record('Štítky') as rec:
        xmpmeta.write(p, rating=4, keywords=['moře'], mode='embed', rec=rec)
    return p


def test_zpet_se_po_stitcich_nepta_ani_pres_prejmenovani(data, jr):
    from PIL import Image
    save_rename_tag(data, jr)
    for _round in range(2):
        for _step in range(3):
            jr.undo()                         # dřív: „a.jpg: od té doby změněn“
        assert Image.open(data / 'a.jpg').size == (60, 40)
        for _step in range(3):
            jr.redo()
        assert xmpmeta.read_embedded(str(data / 'b.jpg')).rating == 4


def test_zpet_po_stitcich_pozna_upravu_z_jineho_programu(data, jr):
    from PIL import Image

    def other_program(p):
        time.sleep(0.01)
        Image.new('RGB', (62, 40), 'green').save(p, quality=95)
    p = save_rename_tag(data, jr, other_program)
    jr.undo()                                 # štítky pryč, cizí úprava zůstala
    assert Image.open(p).size == (62, 40)
    with pytest.raises(ConflictError):
        jr.undo()                             # dřív: bez dotazu, a po další akci byla cizí úprava pryč


@pytest.mark.skipif(os.name != 'nt', reason='jen ve Windows je Foto.txt a foto.txt tentýž soubor')
def test_zpet_vrati_i_velikost_pismen_ve_jmene(data, jr):
    write(str(data / 'Foto.txt'), 'původní')
    before = sorted(os.listdir(data))
    with jr.record('Uložení') as rec:
        rec.will_write(str(data / 'foto.txt'))
        os.remove(data / 'Foto.txt')
        write(str(data / 'foto.txt'), 'nový')
    after = sorted(os.listdir(data))
    assert 'foto.txt' in after
    for _round in range(2):
        jr.undo()
        assert sorted(os.listdir(data)) == before          # dřív zůstalo malé f
        jr.redo()
        assert sorted(os.listdir(data)) == after


CARRY = {'presun': lambda es, dst, rec: fileops.transfer(es, dst, move=True, rec=rec), 'smazani': lambda es, dst, rec: fileops.delete(es, 'zaloha', rec),
         'prejmenovani': lambda es, dst, rec: fileops.rename(es[0], 'jina.gif', rec)}


@pytest.mark.parametrize('what', CARRY)
def test_zpet_vrati_jmeno_souboru_s_hodnocenim(jr, tmp_path, monkeypatch, what):
    """Fotka Foto.gif a její hodnocení ve foto.xmp: ve Windows patří k sobě a Zpět je musí vrátit pod stejnými jmény."""
    folder, there, asked = tmp_path / 'fotky', tmp_path / 'jinam', []
    there.mkdir()
    write(str(folder / 'Foto.gif'), 'fotka')
    write(str(folder / ('foto.xmp' if WIN else 'Foto.xmp')), 'hodnocení')
    if not WIN:                                          # Linux jména rozlišuje; stačí, že se program ptá, jak se soubor opravdu jmenuje
        monkeypatch.setattr(xmpmeta.safeio, 'true_name', lambda p: asked.append(os.path.basename(p)) or os.path.basename(p))
    before = tree(folder)
    with jr.record(what) as rec:
        CARRY[what](files(folder)[:1], str(there), rec)
    assert not {'Foto.gif', 'Foto.xmp', 'foto.xmp'} & set(tree(folder))
    jr.undo()
    assert tree(folder) == before and not tree(there)    # dřív se vrátilo Foto.xmp
    assert WIN or 'Foto.xmp' in asked


def test_vymazani_historie_rekne_o_smazanych_souborech(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    folder = tmp_path / 'karta'
    write(str(folder / 'jediny.txt'), 'x')
    with win.rec('Smazání') as rec:
        fileops.delete(files(folder), 'zaloha', rec)
    asked = []
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: asked.append(a) or QMessageBox.StandardButton.No)
    win.act_journal_clear()
    assert 'natrvalo' in asked[0][2]
    assert win.journal.entries
