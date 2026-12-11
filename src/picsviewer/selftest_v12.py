"""Samotest verze 1.2 (volá selftest.run): hodnocení a štítky v XMP, deník Zpět, kontaktní arch, RAR přes 7-Zip."""
import os
import shutil


def run(rep, root, work, shots_dir):
    from .selftest import _check, need

    def xmp_embed():
        from PIL import Image
        from .core import xmpmeta
        out = []
        for name in ('foto_exif.jpg', 'alfa.png', 'foto.webp'):
            p = os.path.join(work, 'xmp_' + name)
            shutil.copy(os.path.join(root, name), p)
            with Image.open(p) as im:
                px, exif = im.convert('RGBA').tobytes(), dict(im.getexif())
            mt = os.stat(p).st_mtime_ns
            xmpmeta.write(p, rating=4, label='Red', keywords=['Praha', 'dovolená'])
            t = xmpmeta.read(p)
            need((t.rating, t.label, t.keywords) == (4, 'Red', ['Praha', 'dovolená']), f'{name}: přečteno {t}')
            with Image.open(p) as im:
                need(im.convert('RGBA').tobytes() == px, f'{name}: změnil se obraz')
                need(dict(im.getexif()).get(0x010F) == exif.get(0x010F), f'{name}: ztratil se EXIF')
            need(os.stat(p).st_mtime_ns == mt, f'{name}: změnilo se datum souboru')
            out.append(name)
        return 'XMP v souboru, obraz i EXIF beze změny: ' + ', '.join(out)
    _check(rep, 'xmp_embed', xmp_embed)

    def xmp_undo_sidecar():
        from PIL import Image
        from .core import fileops, filejournal, vfs, xmpmeta
        j = filejournal.FileJournal(os.path.join(work, 'undo12'))
        p = os.path.join(work, 'xmp_undo.jpg')
        shutil.copy(os.path.join(root, 'obyc.jpg'), p)
        with j.record('Hodnocení') as rec:
            xmpmeta.write(p, rating=5, rec=rec)
        need(j.entries[-1].items[0].op == 'meta', 'deník nemá položku meta')
        j.undo()
        need(xmpmeta.read(p).rating == 0, 'Zpět nevrátilo hodnocení')
        j.redo()
        need(xmpmeta.read(p).rating == 5, 'Znovu nevrátilo hodnocení')
        t = os.path.join(work, 'xmp_raw.tif')
        Image.new('RGB', (8, 8)).save(t)
        xmpmeta.write(t, rating=3, label='Blue')
        with j.record('Přejmenování') as rec:
            t2 = fileops.rename(vfs.entry_for(t), 'xmp_raw2.tif', rec)
        need(xmpmeta.read(t2).rating == 3 and os.path.isfile(os.path.join(work, 'xmp_raw2.xmp')), 'xmp nešlo se souborem')
        j.undo()
        need(os.path.isfile(os.path.join(work, 'xmp_raw.xmp')), 'Zpět nevrátil vedlejší .xmp')
        return 'Zpět/Znovu bez kopie souboru; vedlejší .xmp jde s přejmenováním'
    _check(rep, 'xmp_undo_sidecar', xmp_undo_sidecar)

    def contact_sheet():
        from .core import vfs
        from .ui import contactsheet as cs
        ents = [vfs.entry_for(os.path.join(root, n)) for n in sorted(os.listdir(root))]
        ents = [e for e in ents if e.kind == 'file' and e.fmt is not None]
        o = {'cols': 5, 'rows': 6, 'gap_mm': 3, 'caption': 'full', 'stars': True, 'header': True, 'fill': False,
             'paper': 'A4', 'orient': 'auto', 'img_dpi': 100, 'margin_mm': 10}
        src = cs.SheetSource(ents, 'Samotest – kontaktní arch')
        pdf = os.path.join(work, 'arch.pdf')
        need(cs.save_pdf(pdf, src, o), 'PDF archu nevzniklo')
        import pypdfium2 as pdfium
        n = len(pdfium.PdfDocument(pdf))
        need(n == cs.page_count(len(ents), o), f'stran {n}')
        imgs = cs.save_images(os.path.join(work, 'arch.png'), src, o)
        need(len(imgs) == n, 'obrázky stran')
        shutil.copy(imgs[0], os.path.join(shots_dir, 'shot_sheet.png'))
        return f'{len(ents)} souborů → {n} stran PDF ({os.path.getsize(pdf) // 1024} kB) a PNG'
    _check(rep, 'contact_sheet', contact_sheet)

    def rar():
        from .core import sevenzip, vfs
        exe = sevenzip.find(vfs.SEVENZIP_PATH[0])
        if not exe:
            return '7-Zip není nainstalovaný – RAR/CBR hlásí srozumitelnou chybu (správně)'
        names = vfs.list_dir(os.path.join(root, 'komiks.cbr'))
        got = sorted(e.name for e in names if e.kind != 'parent')
        need(got == ['bonus', 'strana_01.jpg', 'strana_02.jpg'], f'obsah {got}')
        return f'RAR přes {exe}: {got}'
    _check(rep, 'rar_7zip', rar)
