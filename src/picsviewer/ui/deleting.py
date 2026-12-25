"""Mazání na jednom místě: do Koše, na disku bez Koše do zálohy programu, natrvalo jen po výslovném souhlasu.

Koš nemá flashka, paměťová karta, síťový disk ani svazek s vypnutým Košem; Windows by tam soubor smazaly natrvalo a bez
varování. Program proto soubor přesune do své zálohy (složka BackUp) a Ctrl+Z ho vrátí stejně jako z Koše.
"""
import os

from PySide6.QtWidgets import QMessageBox

from ..core import fileops, trash
from ..core.meta import short_size

B = QMessageBox.StandardButton


def _size(path, stop):
    """Velikost souboru nebo složky; počítá jen do hranice `stop`, aby velká složka nezdržela otázku."""
    if not os.path.isdir(path):
        return os.path.getsize(path) if os.path.exists(path) else 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
        if total > stop:
            break
    return total


def plan(win, entries, recycle=True):
    """Rozdělí položky podle toho, kam půjdou: {'kos': [...], 'zaloha': [...], 'natrvalo': [...]}."""
    out = {'kos': [], 'zaloha': [], 'natrvalo': []}
    limit = win.s.get('files.journal_mb') * 2**20 // 2 if win.journal else 0
    room = limit
    for e in entries:
        if not recycle:
            out['natrvalo'].append(e)
        elif trash.available(e.real):
            out['kos'].append(e)
        else:
            size = _size(e.real, room)
            how = 'zaloha' if limit and size <= room else 'natrvalo'
            room -= size if how == 'zaloha' else 0
            out[how].append(e)
    return out


def _names(entries):
    return f'„{entries[0].name}“' if len(entries) == 1 else f'{len(entries)} položek'


def confirm(parent, win, groups, recycle):
    """Otázka před smazáním. Koš se smí v nastavení nechat bez otázky, všechno ostatní se ptá vždycky."""
    kos, zaloha, natrvalo = groups['kos'], groups['zaloha'], groups['natrvalo']
    if not zaloha and not natrvalo:
        if not win.s.get('files.confirm_delete'):
            return True
        return QMessageBox.question(parent, 'Smazat', f'Přesunout {_names(kos)} do Koše?', B.Yes | B.No, B.Yes) == B.Yes
    lines = [f'Do Koše: {_names(kos)}.'] if kos else []
    if zaloha:
        lines.append(f'{_names(zaloha)}: tento disk nemá Koš. Program soubory přesune do své zálohy (složka BackUp) '
                     'a Ctrl+Z je vrátí.')
    if natrvalo:
        why = '' if not recycle else (' Disk nemá Koš a záloha změn je vypnutá.' if not win.journal else
                                      f' Disk nemá Koš a do zálohy se to nevejde (limit {short_size(win.s.get("files.journal_mb") * 2**20)}).')
        lines.append(f'{_names(natrvalo)}: smazat NATRVALO, nepůjde vrátit.{why}')
    return QMessageBox.question(parent, 'Smazat', '\n\n'.join(lines) + '\n\nPokračovat?', B.Yes | B.No,
                                B.No if natrvalo else B.Yes) == B.Yes


def run(win, entries, recycle=True, label='Smazání', parent=None, before=None):
    """Zeptá se a smaže. Vrátí (smazané cesty, chyby, věta pro stavový řádek), po odmítnutí None."""
    groups = plan(win, entries, recycle)
    if not entries or not confirm(parent or win, win, groups, recycle):
        return None
    if before is not None:
        before()
    done, errors = [], []
    with win.rec(label) as rec:
        for how in ('kos', 'zaloha', 'natrvalo'):
            if groups[how]:
                d, err = fileops.delete(groups[how], how, None if how == 'natrvalo' else rec)
                done += d
                errors += err
    for e in entries:
        win.viewer.decoder.invalidate(e.vpath)
    back = win.journal and any(os.path.normcase(e.real) in {os.path.normcase(p) for p in done}
                               for e in groups['kos'] + groups['zaloha'])
    text = (f'Smazáno: {entries[0].name if len(done) == 1 and len(entries) == 1 else len(done)}'
            + (f', chyby: {len(errors)}' if errors else '') + ('  (Ctrl+Z vrátí)' if back else ''))
    return done, errors, text
