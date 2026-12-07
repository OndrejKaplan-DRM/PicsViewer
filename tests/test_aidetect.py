"""Detekce stop AI v metadatech: každý zdroj značky zvlášť, protidůkaz fotoaparátu, slabé náznaky a odolnost."""
import io
import json
import os

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from picsviewer import samples
from picsviewer.core import aidetect


def png_bytes(texts=(), itxt=(), size=(64, 48)):
    info = PngInfo()
    for k, v in texts:
        info.add_text(k, v)
    for k, v in itxt:
        info.add_itxt(k, v, zip=True)
    buf = io.BytesIO()
    Image.new('RGB', size, 'navy').save(buf, 'PNG', pnginfo=info)
    return buf.getvalue()


def jpeg_bytes(exif=None, xmp=None, size=(64, 48)):
    buf = io.BytesIO()
    kw = {}
    if exif is not None:
        kw['exif'] = exif
    if xmp:
        kw['xmp'] = xmp.encode()
    Image.new('RGB', size, 'navy').save(buf, 'JPEG', **kw)
    return buf.getvalue()


def xmp_with(inner):
    return ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            f'<rdf:Description {inner}/></rdf:RDF></x:xmpmeta>')


def test_samples(samples_dir):
    r = aidetect.analyze(os.path.join(samples_dir, 'ai_parametry.png'), 'ai_parametry.png')
    assert r.level == 4 and 'Stable Diffusion' in r.generator and r.prompt.startswith('Kocka')
    r = aidetect.analyze(os.path.join(samples_dir, 'ai_c2pa.jpg'), 'ai_c2pa.jpg')
    assert r.level == 4 and 'ChatGPT' in r.generator and r.stars >= 4
    assert any('C2PA' in f.where for f in r.findings)
    r = aidetect.analyze(os.path.join(samples_dir, 'foto_exif.jpg'), 'foto_exif.jpg')
    assert r.level == 0 and r.camera and 'fotoaparát' in r.verdict


def test_comfyui_invoke_novelai_swarm():
    wf = json.dumps({'3': {'class_type': 'KSampler', 'inputs': {'seed': 1}}})
    assert aidetect.analyze(png_bytes([('prompt', wf)])).generator == 'ComfyUI'
    assert aidetect.analyze(png_bytes([('invokeai_metadata', '{}')])).level == 4
    nai = json.dumps({'prompt': 'liška', 'steps': 28, 'sampler': 'k_euler'})
    r = aidetect.analyze(png_bytes([('Software', 'NovelAI'), ('Comment', nai)]))
    assert r.level == 4 and r.generator == 'NovelAI' and r.prompt == 'liška'
    assert aidetect.analyze(png_bytes([('sui_image_params', '{}')])).generator == 'SwarmUI'


def test_midjourney_description_and_compressed_itxt_xmp():
    r = aidetect.analyze(png_bytes([('Description', 'a fox in snow --ar 16:9 --v 7 Job ID: 1234')]))
    assert r.level == 4 and 'Midjourney' in r.generator
    xmp = xmp_with('xmlns:I="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
                   'I:DigitalSourceType="http://cv.iptc.org/newscodes/digitalsourcetype/compositeWithTrainedAlgorithmicMedia"')
    r = aidetect.analyze(png_bytes(itxt=[('XML:com.adobe.xmp', xmp)]))
    assert r.level == 3 and r.verdict == aidetect.LEVELS[3]


def test_google_credit_and_aigc_in_jpeg():
    r = aidetect.analyze(jpeg_bytes(xmp=xmp_with('xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" '
                                                 'photoshop:Credit="Edited with Google AI"')))
    assert r.level == 3
    r = aidetect.analyze(jpeg_bytes(xmp=xmp_with('xmlns:tc260="http://www.tc260.org.cn/ns/AIGC/1.0/" '
                                                 'tc260:AIGC="{&quot;Label&quot;:&quot;1&quot;}"')))
    assert r.level == 4


def test_exif_usercomment_sd_and_software():
    ex = Image.Exif()
    ex[0x8769] = {0x9286: b'UNICODE\0' + samples.AI_PARAMS.encode('utf-16-be')}
    r = aidetect.analyze(jpeg_bytes(exif=ex.tobytes()))
    assert r.level == 4 and 'Kocka' in r.prompt
    ex = Image.Exif()
    ex[0x0131] = 'Adobe Firefly'
    r = aidetect.analyze(jpeg_bytes(exif=ex.tobytes()))
    assert r.level == 4 and 'Firefly' in r.generator


def test_camera_with_ai_edit_still_flags_edit():
    ex = Image.Exif()
    ex[0x010F], ex[0x0110] = 'Google', 'Pixel 9'
    ex[0x8769] = {0x829A: 0.01, 0x829D: 1.8, 0x8827: 100}
    data = jpeg_bytes(exif=ex.tobytes(), xmp=xmp_with('xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" '
                                                       'photoshop:Credit="Edited with Google AI"'))
    r = aidetect.analyze(data)
    assert r.level == 3 and 'Pixel 9' in r.camera


def test_c2pa_without_ai_and_webp():
    raw = jpeg_bytes()
    seg = samples.c2pa_segment('Adobe Lightroom', 'digitalCapture')
    r = aidetect.analyze(raw[:2] + seg + raw[2:])
    assert r.level == 2 and 'contentcredentials' in r.findings[0].text
    buf = io.BytesIO()
    xmp = xmp_with('xmlns:I="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
                   'I:DigitalSourceType="http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"')
    Image.new('RGB', (40, 30)).save(buf, 'WEBP', xmp=xmp.encode())
    assert aidetect.analyze(buf.getvalue()).level == 4


def test_weak_hints_and_camera_override():
    r = aidetect.analyze(png_bytes(size=(1024, 1024)), 'Gemini_Generated_Image_ab12.png')
    assert r.level == 1 and len(r.findings) == 2 and r.stars == 2
    r = aidetect.analyze(png_bytes(size=(300, 200)), 'dovolena.png')
    assert r.level == 0 and r.verdict.startswith('Bez metadat')
    assert aidetect.analyze(png_bytes(), 'user_a fox_0b8f3a1c-1d2e-4f5a-9b8c-7d6e5f4a3b2c_1.png').level == 1


def test_robust_on_garbage_and_rows():
    for data in (b'', b'\xff\xd8\xff\xe1\x00', b'\x89PNG\r\n\x1a\n' + b'\x00' * 30, os.urandom(4096)):
        r = aidetect.analyze(data)
        assert r.level == 0
    r = aidetect.analyze(png_bytes([('parameters', samples.AI_PARAMS)]))
    rows = dict(r.rows())
    assert rows['Verdikt'].startswith('★★★★★') and 'Zadání (prompt)' in rows
