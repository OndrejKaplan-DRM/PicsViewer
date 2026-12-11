"""Generátor vzorků všech podporovaných formátů (pro testy a samotest programu ve Windows).

python -m picsviewer.samples <složka>   – vytvoří vzorky do složky
"""
import io
import os
import sys
import tarfile
import zipfile

from PIL import Image, ImageDraw


def base_image(w=320, h=200, alpha=False):
    mode = 'RGBA' if alpha else 'RGB'
    im = Image.new(mode, (w, h), (30, 60, 120, 255) if alpha else (30, 60, 120))
    d = ImageDraw.Draw(im)
    for i in range(0, w, 20):
        d.line([(i, 0), (w - i, h)], fill=(255, 200 - i % 200, i % 255, 255 if not alpha else 200), width=3)
    d.ellipse([w * 0.3, h * 0.2, w * 0.7, h * 0.8], fill=(250, 220, 40, 255 if not alpha else 128))
    d.rectangle([5, 5, 60, 40], fill=(220, 30, 30, 255))   # značka levý horní roh (test orientace)
    return im


def jpeg_with_exif(path, orientation=6):
    im = base_image(400, 300)
    ex = Image.Exif()
    ex[0x010F] = 'TestCam'
    ex[0x0110] = 'Model X'
    ex[0x0112] = orientation
    ex[0x0131] = 'PicsViewer test'
    sub = ex.get_ifd(0x8769)
    sub[0x9003] = '2024:05:17 14:33:21'
    sub[0x829A] = 0.008
    sub[0x829D] = 2.8
    sub[0x8827] = 200
    sub[0x920A] = 35.0
    gps = ex.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = 'N', (50.0, 5.0, 15.0), 'E', (14.0, 25.0, 10.0)
    im.save(path, 'JPEG', quality=87, exif=ex.tobytes(), dpi=(300, 300))


def make_all(root):
    try:   # registrace HEIF/JXL (při běhu v programu už jsou registrované)
        import pillow_heif
        import pillow_jxl  # noqa: F401  (registruje JXL)
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    os.makedirs(root, exist_ok=True)
    p = lambda n: os.path.join(root, n)   # noqa: E731
    rgb, rgba = base_image(), base_image(alpha=True)
    jpeg_with_exif(p('foto_exif.jpg'))
    rgb.save(p('obyc.jpg'), quality=95, subsampling=0, progressive=True)
    rgb.convert('CMYK').save(p('cmyk.jpg'), quality=90)
    rgba.save(p('alfa.png'))
    Image.new('I;16', (64, 64), 40000).save(p('sede16.png'))
    frames = [base_image(120, 80).rotate(a) for a in (0, 30, 60, 90)]
    frames[0].save(p('anim.gif'), save_all=True, append_images=frames[1:], duration=120, loop=0)
    frames[0].save(p('anim.png'), save_all=True, append_images=frames[1:], duration=120, loop=0)
    frames[0].save(p('anim.webp'), save_all=True, append_images=frames[1:], duration=120, loop=0)
    rgb.save(p('bitmapa.bmp'))
    rgb.save(p('dve_strany.tif'), save_all=True, append_images=[rgb.rotate(180)], compression='tiff_lzw')
    rgb.save(p('foto.webp'), quality=80)
    rgba.save(p('foto.avif'), quality=70)
    rgb.save(p('foto.heic'), quality=80)
    rgb.save(p('foto.jxl'))
    rgb.save(p('foto.jp2'))
    rgba.save(p('ikona.ico'), sizes=[(16, 16), (32, 32), (48, 48)])
    rgba.resize((128, 128)).save(p('ikona.icns'))
    rgb.save(p('textura.tga'))
    rgb.save(p('stary.pcx'))
    rgb.save(p('netpbm.ppm'))
    rgb.convert('L').save(p('netpbm.pgm'))
    rgb.convert('1').save(p('netpbm.pbm'))
    rgba.save(p('rychly.qoi'))
    rgba.save(p('textura.dds'))
    rgb.save(p('sgi.sgi'))
    rgb.convert('1').save(p('bitmapa.xbm'))
    rgb.convert('1').save(p('paint.msp'))
    rgb.save(p('dokument.pdf'), save_all=True, append_images=[rgb.rotate(90, expand=True)], resolution=72)
    rgb.save(p('postscript.eps'))
    with open(p('vektor.svg'), 'w', encoding='utf-8') as fh:
        fh.write('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="120" viewBox="0 0 200 120">'
                 '<rect width="200" height="120" fill="#2a6"/><circle cx="100" cy="60" r="40" fill="#fd0"/>'
                 '<text x="10" y="110" font-size="16">Žluťoučký kůň</text></svg>')
    _dicom(p('ct.dcm'))
    _docx(p('dopis.docx'))
    _xlsx(p('tabulka.xlsx'))
    _pptx(p('prezentace.pptx'))
    _odt(p('text.odt'))
    _epub(p('kniha.epub'))
    with open(p('data.csv'), 'w', encoding='utf-8') as fh:
        fh.write('Jméno;Věk;Město\nJan;34;Praha\nEva;29;Brno\n')
    with open(p('poznamka.txt'), 'wb') as fh:
        fh.write('Příliš žluťoučký kůň úpěl ďábelské ódy.\n'.encode('cp1250') * 20)
    with open(p('readme.md'), 'w', encoding='utf-8') as fh:
        fh.write('# Nadpis\n\n- bod **tučně**\n- bod *kurzíva*\n\n| a | b |\n|---|---|\n| 1 | 2 |\n')
    with open(p('format.rtf'), 'w', encoding='ascii') as fh:
        fh.write(r"{\rtf1\ansi\ansicpg1250{\fonttbl{\f0 Arial;}}\f0 P\'f8\'edli\'9a \b tu\'e8n\'fd\b0 text\par Druh\'fd \u345? \'f8\'e1dek}")
    _archives(root, rgb)
    _ai_samples(p, rgb)
    return sorted(os.listdir(root))


AI_PARAMS = ('Kocka v klobouku, akvarel\nNegative prompt: rozmazane\nSteps: 28, Sampler: DPM++ 2M Karras, CFG scale: 6, '
             'Seed: 1234567890, Size: 832x1216, Model: sdxl_base_1.0')
AI_XMP = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
          '<rdf:Description xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
          'Iptc4xmpExt:DigitalSourceType="http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"/>'
          '</rdf:RDF></x:xmpmeta>')


def c2pa_segment(generator='ChatGPT', dst='trainedAlgorithmicMedia'):
    """Zjednodušený blok JUMBF/C2PA (APP11) pro testy: struktura a klíče jako ve skutečném manifestu, bez podpisu."""
    gen = generator.encode()
    cbor = (b'\xa2\x6fclaim_generator' + bytes([0x60 + len(gen)]) + gen + b'\x67actions\x81\xa2\x66action\x6bc2pa.created'
            + b'\x71digitalSourceType\x78' + bytes([45 + len(dst)])
            + b'http://cv.iptc.org/newscodes/digitalsourcetype/' + dst.encode())
    box = b'jumb' + b'\x00' * 4 + b'jumdc2pa\x00\x11\x00\x10\x80\x00\xaa\x008\x9bq' + b'c2pa\x00' + cbor
    payload = b'JP\x00\x00\x00\x00\x00\x01' + len(box).to_bytes(4, 'big') + box
    return b'\xff\xeb' + (len(payload) + 2).to_bytes(2, 'big') + payload


def _ai_samples(p, rgb):
    """Vzorky pro detekci AI: parametry Stable Diffusion v PNG a JPEG se značkou IPTC + C2PA."""
    from PIL.PngImagePlugin import PngInfo
    info = PngInfo()
    info.add_text('parameters', AI_PARAMS)
    rgb.save(p('ai_parametry.png'), pnginfo=info)
    import io
    buf = io.BytesIO()
    rgb.save(buf, 'JPEG', quality=90, xmp=AI_XMP.encode())
    data = buf.getvalue()
    with open(p('ai_c2pa.jpg'), 'wb') as fh:
        fh.write(data[:2] + c2pa_segment() + data[2:])


def _archives(root, rgb):
    buf = io.BytesIO()
    rgb.save(buf, 'JPEG')
    jpg = buf.getvalue()
    with zipfile.ZipFile(os.path.join(root, 'fotky.zip'), 'w') as z:
        z.writestr('den1/IMG_001.jpg', jpg)
        z.writestr('den1/IMG_002.jpg', jpg)
        z.writestr('titulni.jpg', jpg)
        z.writestr('Zlutoucky.jpg', jpg)
    # jméno v kódování CP852 bez příznaku UTF-8 – přesně jako zip z českých Windows
    zp = os.path.join(root, 'fotky.zip')
    with open(zp, 'rb') as fh:
        raw = fh.read()
    with open(zp, 'wb') as fh:
        fh.write(raw.replace(b'Zlutoucky.jpg', 'Žluťoučký.jpg'.encode('cp852')))
    with zipfile.ZipFile(os.path.join(root, 'komiks.cbz'), 'w') as z:
        for i in range(3):
            z.writestr(f'strana_{i + 1:02d}.jpg', jpg)
    with tarfile.open(os.path.join(root, 'archiv.tar.gz'), 'w:gz') as t:
        ti = tarfile.TarInfo('obr/a.jpg')
        ti.size = len(jpg)
        t.addfile(ti, io.BytesIO(jpg))
    try:
        import py7zr
        with py7zr.SevenZipFile(os.path.join(root, 'archiv.7z'), 'w') as z:
            z.writestr(jpg, 'sedm/foto.jpg')
    except Exception:   # noqa: BLE001
        pass
    with open(os.path.join(root, 'komiks.cbr'), 'wb') as fh:
        fh.write(rar4_stored([('strana_01.jpg', jpg), ('strana_02.jpg', jpg), ('bonus/obalka.jpg', jpg)]))


def rar4_stored(files, mtime=1765000000):
    """Archiv RAR 4 bez komprese (metoda „store“) – formát je volně popsaný, ke čtení stačí 7-Zip."""
    import struct
    import time
    import zlib

    def hdr(htype, flags, body):
        rest = struct.pack('<BHH', htype, flags, 7 + len(body)) + body
        return struct.pack('<H', zlib.crc32(rest) & 0xFFFF) + rest
    lt = time.localtime(mtime)
    dos = ((lt.tm_year - 1980) << 25) | (lt.tm_mon << 21) | (lt.tm_mday << 16) | (lt.tm_hour << 11) \
        | (lt.tm_min << 5) | (lt.tm_sec // 2)
    out = b'Rar!\x1a\x07\x00' + hdr(0x73, 0, struct.pack('<HI', 0, 0))
    for name, data in files:
        nb = name.replace('/', '\\').encode('ascii')
        body = struct.pack('<IIBIIBBHI', len(data), len(data), 2, zlib.crc32(data) & 0xFFFFFFFF, dos, 20, 0x30,
                           len(nb), 0x20) + nb
        out += hdr(0x74, 0x8000, body) + data
    return out + hdr(0x7B, 0x4000, b'')


def _dicom(path):
    try:
        import numpy as np
        from pydicom.dataset import Dataset, FileMetaDataset
        from pydicom.uid import ExplicitVRLittleEndian, generate_uid
    except ImportError:
        return   # bez pydicom vzorek nevznikne; samotest to zachytí jako chybějící vzorek
    meta = FileMetaDataset()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.MediaStorageSOPClassUID = '1.2.840.10008.5.1.4.1.1.2'
    meta.MediaStorageSOPInstanceUID = generate_uid()
    ds = Dataset()
    ds.file_meta = meta
    ds.PatientName = 'Test^Pacient'
    ds.Modality = 'CT'
    ds.Rows, ds.Columns = 64, 96
    ds.BitsAllocated, ds.BitsStored, ds.HighBit = 16, 12, 11
    ds.PixelRepresentation, ds.SamplesPerPixel = 0, 1
    ds.PhotometricInterpretation = 'MONOCHROME2'
    arr = (np.arange(64 * 96).reshape(64, 96) % 4096).astype('uint16')
    ds.PixelData = arr.tobytes()
    ds.save_as(path, enforce_file_format=True)


W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
CT = '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'


def _docx(path):
    body = ('<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Nadpis dokumentu</w:t></w:r></w:p>'
            '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Tučný začátek</w:t></w:r><w:r><w:t xml:space="preserve"> a běžný text '
            'Příliš žluťoučký kůň úpěl ďábelské ódy.</w:t></w:r></w:p>'
            '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>A1</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>B1</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', CT)
        z.writestr('word/document.xml', f'<w:document {W_NS}><w:body>{body}</w:body></w:document>')
        z.writestr('docProps/core.xml', '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                   'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Testovací dopis</dc:title><dc:creator>Ondřej</dc:creator></cp:coreProperties>')


def _xlsx(path):
    S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', CT)
        z.writestr('xl/workbook.xml', f'<workbook {S} {R}><sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="x" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr('xl/sharedStrings.xml', f'<sst {S}><si><t>Položka</t></si><si><t>Cena</t></si><si><t>Kůň</t></si></sst>')
        z.writestr('xl/styles.xml', f'<styleSheet {S}><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>')
        z.writestr('xl/worksheets/sheet1.xml', f'<worksheet {S}><sheetData>'
                   '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                   '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>1234.5</v></c><c r="C2" s="1"><v>45000</v></c></row>'
                   '</sheetData></worksheet>')


def _pptx(path):
    P = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
         'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    sp = ('<p:sp><p:spPr><a:xfrm><a:off x="914400" y="914400"/><a:ext cx="7315200" cy="1371600"/></a:xfrm></p:spPr>'
          '<p:txBody><a:p><a:r><a:rPr sz="4000" b="1"/><a:t>Titulek snímku</a:t></a:r></a:p></p:txBody></p:sp>')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', CT)
        z.writestr('ppt/presentation.xml', f'<p:presentation {P}><p:sldIdLst><p:sldId id="256" r:id="rId2"/></p:sldIdLst>'
                   '<p:sldSz cx="12192000" cy="6858000"/></p:presentation>')
        z.writestr('ppt/_rels/presentation.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId2" Type="x" Target="slides/slide1.xml"/></Relationships>')
        z.writestr('ppt/slides/slide1.xml', f'<p:sld {P}><p:cSld><p:spTree>{sp}</p:spTree></p:cSld></p:sld>')


def _odt(path):
    O = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
         'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('mimetype', 'application/vnd.oasis.opendocument.text')
        z.writestr('content.xml', f'<office:document-content {O}><office:body><office:text>'
                   '<text:h text:outline-level="1">Kapitola</text:h><text:p>Odstavec textu ODT.</text:p>'
                   '</office:text></office:body></office:document-content>')
        buf = io.BytesIO()
        base_image(120, 160).save(buf, 'PNG')
        z.writestr('Thumbnails/thumbnail.png', buf.getvalue())


def _epub(path):
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('mimetype', 'application/epub+zip')
        z.writestr('META-INF/container.xml', '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                   '<rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
        z.writestr('OEBPS/content.opf', '<package xmlns="http://www.idpf.org/2007/opf"><manifest>'
                   '<item id="c" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>'
                   '<item id="t" href="text.xhtml" media-type="application/xhtml+xml"/></manifest>'
                   '<spine><itemref idref="t"/></spine></package>')
        buf = io.BytesIO()
        base_image(200, 300).save(buf, 'JPEG')
        z.writestr('OEBPS/cover.jpg', buf.getvalue())
        z.writestr('OEBPS/text.xhtml', '<html><body><h1>Kapitola 1</h1><p>Text knihy.</p></body></html>')


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else 'samples'
    print('\n'.join(make_all(out)))
