"""Původ obrázku: stopy umělé inteligence v souboru (offline, bez sítě a bez rozboru pixelů).

Čte jen bloky metadat (JPEG segmenty do SOS, PNG/WebP bloky mimo obrazová data, hlavičku ostatních formátů):
  IPTC Digital Source Type (XMP i uvnitř C2PA) – doporučená značka AI (Google, Adobe, Meta, Midjourney…)
  C2PA / Content Credentials (JPEG APP11, PNG caBX, WebP C2PA) – generátor a akce; podpis se neověřuje
  parametry generátorů v PNG/EXIF (AUTOMATIC1111, ComfyUI, InvokeAI, NovelAI, Fooocus, SwarmUI, Midjourney)
  „Made / Edited with Google AI“, čínská značka AIGC, jméno generátoru v Software / CreatorTool
  slabé náznaky: jméno souboru typické pro generátor, rozměr typický pro generátor bez údajů fotoaparátu
Chybějící značka nic nedokazuje; neviditelné vodoznaky (SynthID apod.) offline zjistit nejde.
"""
import io
import json
import os
import re
import zlib
from dataclasses import dataclass, field

LEVELS = {4: 'Vytvořeno umělou inteligencí', 3: 'Upraveno pomocí AI', 2: 'Má záznam o původu (C2PA) bez značky AI',
          1: 'Možná AI – jen nepřímé náznaky', 0: 'Žádné stopy AI v souboru'}
DISCLAIMER = ('Hledám jen značky zapsané v souboru (IPTC/XMP, EXIF, C2PA, parametry generátorů). Neviditelné vodoznaky '
              '(např. Google SynthID) ani rozbor pixelů neumím. Chybějící značka nic nedokazuje: sociální sítě, '
              'snímky obrazovky a přeuložení metadata mažou a lze je i podvrhnout. Podpis C2PA tu neověřuji – '
              'ověření: contentcredentials.org/verify.')
VERIFY_URL = 'https://contentcredentials.org/verify'
HEAD_BYTES = 2 * 1024 * 1024

DST = {   # IPTC Digital Source Type → (úroveň, popis)
    'trainedalgorithmicmedia': (4, 'vytvořeno trénovaným modelem AI'),
    'compositewithtrainedalgorithmicmedia': (3, 'složeno s výstupem AI (inpainting, outpainting, generativní výplň)'),
    'algorithmicmedia': (3, 'vytvořeno algoritmem (bez snímku z fotoaparátu)'),
    'compositesynthetic': (3, 'syntetická koláž (může obsahovat AI)'),
    'algorithmicallyenhanced': (2, 'vylepšeno algoritmem'),
    'digitalcapture': (0, 'pořízeno fotoaparátem'),
    'computationalcapture': (0, 'výpočetní fotografie (telefon)'),
    'negativefilm': (0, 'sken negativu'), 'positivefilm': (0, 'sken diapozitivu'), 'print': (0, 'sken tisku'),
    'humanedits': (0, 'upraveno člověkem'), 'minorhumanedits': (0, 'drobné úpravy člověkem'),
    'digitalart': (0, 'digitální kresba člověkem'), 'compositecapture': (0, 'koláž z fotografií'),
}
GENERATORS = [   # (regulární výraz, jméno); hledá se v Software, CreatorTool, C2PA a textových blocích
    (r'chatgpt|gpt-image|gpt-4o', 'ChatGPT (OpenAI)'), (r'dall[\s·\-_.]?e', 'DALL·E (OpenAI)'), (r'openai', 'OpenAI'),
    (r'firefly', 'Adobe Firefly'), (r'midjourney', 'Midjourney'), (r'stable[\s_-]?diffusion|sdxl', 'Stable Diffusion'),
    (r'stability\s?ai', 'Stability AI'), (r'gemini|\bimagen\b|nano[\s-]?banana', 'Google Gemini / Imagen'),
    (r'google\s+ai', 'Google AI'), (r'bing image creator|image creator from (microsoft )?designer', 'Bing Image Creator'),
    (r'microsoft designer|copilot', 'Microsoft Designer / Copilot'), (r'meta ai|imagine with meta', 'Meta AI'),
    (r'ideogram', 'Ideogram'), (r'leonardo\.?ai', 'Leonardo.ai'), (r'novelai', 'NovelAI'), (r'comfyui', 'ComfyUI'),
    (r'automatic1111|stable-diffusion-webui|sd\.next|sd[-_ ]?webui[-_ ]?forge', 'AUTOMATIC1111 / Forge'), (r'invokeai', 'InvokeAI'),
    (r'fooocus', 'Fooocus'), (r'swarmui', 'SwarmUI'), (r'black forest labs|\bflux(\.1|\s?pro|\s?dev|\s?schnell)\b', 'FLUX'),
    (r'\bgrok\b|\bxai\b', 'Grok (xAI)'), (r'runway', 'Runway'), (r'\bsora\b', 'Sora (OpenAI)'),
    (r'krea\.ai|\bkrea\b', 'Krea'), (r'recraft', 'Recraft'), (r'kling', 'Kling'), (r'seedream|jimeng|doubao', 'Seedream'),
    (r'hunyuan', 'Hunyuan'), (r'qwen[\s-]?image', 'Qwen-Image'), (r'draw things', 'Draw Things'),
    (r'upscayl|topaz|gigapixel', 'AI zvětšení (Upscayl / Topaz)'), (r'galaxy ai', 'Samsung Galaxy AI'),
]
NAME_HINTS = [
    (r'^dall[·\-_ ]?e[ _-]', 'DALL·E'), (r'^chatgpt image', 'ChatGPT'), (r'^gemini_generated_image', 'Gemini'),
    (r'^firefly[ _-]', 'Adobe Firefly'), (r'^comfyui_\d+', 'ComfyUI'), (r'^\d{5}-\d{6,}', 'Stable Diffusion (A1111)'),
    (r'^[\w.]+_.+_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(_\d)?$', 'Midjourney'),
    (r'^(leonardo|ideogram|grok|image_fx|imagen|midjourney|stable[-_ ]?diffusion|flux|sdxl|novelai|nai|sora|'
     r'krea|recraft|kling)[-_ ]', 'jméno generátoru'), (r'upscayl|gigapixel', 'AI zvětšení'),
]
AI_SIZES = {(1024, 1024), (1792, 1024), (1024, 1792), (1536, 1024), (1024, 1536), (832, 1216), (1216, 832),
            (896, 1152), (1152, 896), (1344, 768), (768, 1344), (1456, 816), (816, 1456), (1232, 928), (928, 1232),
            (2048, 2048), (2912, 1632), (1632, 2912), (512, 512), (768, 768), (512, 768), (768, 512), (1248, 832),
            (832, 1248), (1184, 864), (864, 1184), (1392, 752), (752, 1392)}
STARS = {5: '★★★★★', 4: '★★★★☆', 3: '★★★☆☆', 2: '★★☆☆☆', 1: '★☆☆☆☆'}


@dataclass
class Finding:
    level: int          # 4 AI, 3 úprava AI, 2 C2PA/vylepšení, 1 náznak, 0 proti AI (fotoaparát)
    stars: int          # spolehlivost 1–5
    text: str
    where: str = ''


@dataclass
class Report:
    level: int = 0
    verdict: str = LEVELS[0]
    stars: int = 0
    generator: str = ''
    prompt: str = ''
    camera: str = ''
    findings: list = field(default_factory=list)
    has_meta: bool = False

    def rows(self):
        out = [('Verdikt', (STARS.get(self.stars, '') + '  ' if self.stars else '') + self.verdict)]
        if self.generator:
            out.append(('Generátor', self.generator))
        if self.camera:
            out.append(('Fotoaparát', self.camera))
        for f in self.findings:
            out.append((f.where or 'Zjištění', f'{STARS.get(f.stars, "")}  {f.text}'))
        if self.prompt:
            out.append(('Zadání (prompt)', self.prompt[:400]))
        out.append(('Pozor', 'Jen značky v souboru; chybějící značka nic nedokazuje.'))
        return out


# ---------- čtení bloků metadat ----------
class Blocks:
    def __init__(self):
        self.xmp, self.exif, self.c2pa, self.comments = [], [], [], []
        self.text = {}       # PNG tEXt/iTXt/zTXt
        self.size = None


def _jpeg(f, b):
    f.seek(2)
    ext_xmp = []
    while True:
        c = f.read(1)
        if not c:
            break
        if c != b'\xff':
            continue
        m = f.read(1)
        while m == b'\xff':
            m = f.read(1)
        if not m or m in (b'\xda', b'\xd9'):
            break
        mk = m[0]
        if mk == 0x01 or 0xd0 <= mk <= 0xd8:
            continue
        ln = int.from_bytes(f.read(2), 'big')
        if ln < 2:
            break
        if mk in (0xe1, 0xeb, 0xfe, 0xed):
            data = f.read(ln - 2)
            if mk == 0xe1 and data.startswith(b'Exif\0\0'):
                b.exif.append(data[6:])
            elif mk == 0xe1 and data.startswith(b'http://ns.adobe.com/xap/1.0/\0'):
                b.xmp.append(data[29:])
            elif mk == 0xe1 and data.startswith(b'http://ns.adobe.com/xmp/extension/\0'):
                ext_xmp.append(data[35 + 32 + 8:])
            elif mk == 0xeb:
                b.c2pa.append(data)
            elif mk == 0xfe:
                b.comments.append(data.decode('utf-8', 'replace'))
            elif mk == 0xed:
                b.comments.append(data.decode('latin-1'))
        elif mk in (0xc0, 0xc1, 0xc2) and b.size is None:
            data = f.read(ln - 2)
            b.size = (int.from_bytes(data[3:5], 'big'), int.from_bytes(data[1:3], 'big'))
        else:
            f.seek(ln - 2, 1)
    if ext_xmp:
        b.xmp.append(b''.join(ext_xmp))


def _png(f, b):
    f.seek(8)
    while True:
        head = f.read(8)
        if len(head) < 8:
            break
        ln, typ = int.from_bytes(head[:4], 'big'), head[4:]
        if typ == b'IEND':
            break
        if typ in (b'tEXt', b'zTXt', b'iTXt', b'eXIf', b'caBX', b'IHDR') and ln < 64 * 1024 * 1024:
            data = f.read(ln)
            f.seek(4, 1)
            try:
                _png_chunk(b, typ, data)
            except (ValueError, zlib.error, IndexError):
                pass
        else:
            f.seek(ln + 4, 1)


def _png_chunk(b, typ, data):
    if typ == b'IHDR':
        b.size = (int.from_bytes(data[0:4], 'big'), int.from_bytes(data[4:8], 'big'))
    elif typ == b'eXIf':
        b.exif.append(data[6:] if data.startswith(b'Exif\0\0') else data)
    elif typ == b'caBX':
        b.c2pa.append(data)
    else:
        key, _, rest = data.partition(b'\0')
        k = key.decode('latin-1')
        if typ == b'tEXt':
            val = rest.decode('latin-1')
        elif typ == b'zTXt':
            val = zlib.decompress(rest[1:]).decode('latin-1')
        else:
            comp, rest = rest[0], rest[2:]
            _, _, rest = rest.partition(b'\0')
            _, _, rest = rest.partition(b'\0')
            val = (zlib.decompress(rest) if comp else rest).decode('utf-8', 'replace')
        if k == 'XML:com.adobe.xmp':
            b.xmp.append(val.encode('utf-8'))
        else:
            b.text[k] = val


def _webp(f, b):
    f.seek(12)
    while True:
        head = f.read(8)
        if len(head) < 8:
            break
        typ, ln = head[:4], int.from_bytes(head[4:], 'little')
        if typ in (b'EXIF', b'XMP ', b'C2PA', b'VP8X'):
            data = f.read(ln)
            if typ == b'EXIF':
                b.exif.append(data[6:] if data.startswith(b'Exif\0\0') else data)
            elif typ == b'XMP ':
                b.xmp.append(data)
            elif typ == b'C2PA':
                b.c2pa.append(data)
            elif typ == b'VP8X' and len(data) >= 10:
                b.size = (int.from_bytes(data[4:7], 'little') + 1, int.from_bytes(data[7:10], 'little') + 1)
        else:
            f.seek(ln, 1)
        if ln % 2:
            f.seek(1, 1)


def _generic(f, b):
    """TIFF, HEIC, AVIF, JXL, GIF…: XMP a C2PA hledané v hlavičce, EXIF přes Pillow."""
    f.seek(0)
    raw = f.read(HEAD_BYTES)
    i = raw.find(b'<x:xmpmeta')
    if i >= 0:
        j = raw.find(b'</x:xmpmeta>', i)
        b.xmp.append(raw[i:j + 12] if j > 0 else raw[i:i + 65536])
    if b'c2pa' in raw and b'jumb' in raw:
        k = raw.find(b'jumb')
        b.c2pa.append(raw[max(0, k - 64):k + 1024 * 1024])
    try:
        from PIL import Image
        from . import imageio
        imageio.ensure_plugins()
        f.seek(0)
        with Image.open(f) as im:
            b.size = im.size
            ex = im.getexif()
            if ex:
                b.exif.append(ex)
            packet = im.info.get('xmp')
            if packet:                            # sbalený TIFF má údaje až za obrazem, hledání v hlavičce je mine
                b.xmp[:] = [packet if isinstance(packet, bytes) else str(packet).encode('utf-8')]
            for k, v in im.info.items():
                if isinstance(v, str) and k not in ('icc_profile',):
                    b.text[k] = v
    except Exception:   # noqa: BLE001 – neznámý formát: zůstane jen surové hledání
        pass


def read_blocks(source):
    """source: cesta nebo bajty. Vrátí Blocks."""
    b = Blocks()
    f = open(source, 'rb') if isinstance(source, (str, os.PathLike)) else io.BytesIO(source)
    with f:
        sig = f.read(16)
        try:
            if sig[:2] == b'\xff\xd8':
                _jpeg(f, b)
            elif sig[:8] == b'\x89PNG\r\n\x1a\n':
                _png(f, b)
            elif sig[:4] == b'RIFF' and sig[8:12] == b'WEBP':
                _webp(f, b)
            else:
                _generic(f, b)
        except (OSError, ValueError):
            pass
    return b


# ---------- rozbor ----------
def _exif_fields(raw):
    from PIL import Image
    if isinstance(raw, Image.Exif):
        ex = raw
    else:
        ex = Image.Exif()
        try:
            ex.load(b'Exif\0\0' + raw)
        except Exception:   # noqa: BLE001
            return {}
    sub = ex.get_ifd(0x8769)
    out = {k: ex.get(t) for k, t in (('make', 0x010F), ('model', 0x0110), ('software', 0x0131),
                                      ('desc', 0x010E), ('artist', 0x013B))}
    out.update({k: sub.get(t) for k, t in (('exposure', 0x829A), ('fnumber', 0x829D), ('iso', 0x8827),
                                            ('focal', 0x920A), ('comment', 0x9286), ('lens', 0xA434))})
    c = out.get('comment')
    if isinstance(c, bytes):
        enc = 'utf-16-be' if c[:8] == b'UNICODE\0' and c[8:9] == b'\0' else 'utf-16-le' if c[:8] == b'UNICODE\0' else 'utf-8'
        out['comment'] = c[8:].decode(enc, 'replace').strip('\0 ')
    return {k: (v.strip('\0 ') if isinstance(v, str) else v) for k, v in out.items() if v not in (None, '', b'')}


def _cbor_text_after(buf, key):
    """Najde textový klíč v CBOR a vrátí následující textovou hodnotu (claim_generator, name…)."""
    i = buf.find(key)
    while i >= 0:
        j = i + len(key)
        if j < len(buf):
            h = buf[j]
            n, s = (h - 0x60, j + 1) if 0x60 <= h <= 0x77 else (buf[j + 1], j + 2) if h == 0x78 else \
                (int.from_bytes(buf[j + 1:j + 3], 'big'), j + 3) if h == 0x79 else (-1, 0)
            if 0 < n < 400:
                return buf[s:s + n].decode('utf-8', 'replace')
        i = buf.find(key, i + 1)
    return ''


def _generators(text):
    t = text.lower()
    return [name for rx, name in GENERATORS if re.search(rx, t)]


def analyze(source, name=''):
    """Rozbor souboru (cesta nebo bajty). name = jméno souboru pro slabé náznaky."""
    b = read_blocks(source)
    rep = Report()
    fs = rep.findings
    gens = []
    xmp = b'\n'.join(b.xmp).decode('utf-8', 'replace')
    c2 = b''.join(b.c2pa)
    rep.has_meta = bool(xmp or b.exif or c2 or b.text or b.comments)
    for m in sorted(set(re.findall(r'digitalsourcetype/(\w+)', xmp, re.I))):
        lv, desc = DST.get(m.lower(), (0, m))
        fs.append(Finding(lv, 4 if lv else 3, f'IPTC Digital Source Type: {m} – {desc}', 'IPTC (XMP)'))
    cm = re.search(r'(made|edited|generated|created) (with|by|using) (google )?ai', xmp + ' '.join(b.text.values()), re.I)
    if cm:
        fs.append(Finding(3 if cm.group(1).lower() == 'edited' else 4, 4, f'Značka „{cm.group(0)}“', 'XMP / IPTC'))
    if re.search(r'\bAIGC\b', xmp + json.dumps(b.text, ensure_ascii=False)) and re.search(r'Label', xmp + str(b.text)):
        fs.append(Finding(4, 4, 'Čínská povinná značka obsahu AI (AIGC)', 'XMP'))
    tool = ' '.join(re.findall(r'(?:CreatorTool|Software|softwareAgent)[^>]*?>([^<]{2,120})<', xmp)
                    + re.findall(r'(?:CreatorTool|Software)="([^"]{2,120})"', xmp))
    if c2:
        _c2pa(c2, fs, gens)
    for raw in b.exif:
        ex = _exif_fields(raw)
        sw = ' '.join(str(ex.get(k, '')) for k in ('software', 'artist'))
        tool += ' ' + sw
        txt = ' '.join(str(ex.get(k, '')) for k in ('desc', 'comment'))
        _params_text(txt, 'EXIF', fs, gens, rep)
        cam = [ex.get('make'), ex.get('model')]
        shot = [k for k in ('exposure', 'fnumber', 'iso', 'focal') if ex.get(k)]
        if (cam[0] or cam[1]) and len(shot) >= 2:
            rep.camera = ' '.join(str(x) for x in cam if x) + _shot_desc(ex)
    _png_params(b.text, fs, gens, rep)
    for c in b.comments:
        _params_text(c, 'komentář', fs, gens, rep)
    desc = re.search(r'<dc:description>.*?<rdf:li[^>]*>(.*?)</rdf:li>', xmp, re.S)
    if desc:
        _params_text(desc.group(1), 'XMP popis', fs, gens, rep)
    tg = _generators(tool)
    if tg:
        gens += tg
        lv = 3 if all('zvětšení' in g or 'Galaxy' in g for g in tg) else 4
        fs.append(Finding(lv, 3, f'Program uvedený v metadatech: {tool.strip()[:120]}', 'Software'))
    _weak(b, name, rep, fs)
    rep.generator = ', '.join(dict.fromkeys(gens))
    _verdict(rep)
    return rep


def _shot_desc(ex):
    parts = []
    e = ex.get('exposure')
    try:
        if e:
            parts.append(f'1/{round(1 / float(e))} s' if float(e) < 1 else f'{float(e):g} s')
        if ex.get('fnumber'):
            parts.append(f'f/{float(ex["fnumber"]):g}')
    except (ValueError, ZeroDivisionError, TypeError):
        pass
    if ex.get('iso'):
        parts.append(f'ISO {ex["iso"]}')
    return (', ' + ', '.join(parts)) if parts else ''


def _c2pa(c2, fs, gens):
    txt = c2.decode('latin-1')
    gen = _cbor_text_after(c2, b'claim_generator') or _cbor_text_after(c2, b'name')
    found = _generators(txt)
    gens += found
    dst = sorted(set(re.findall(r'digitalsourcetype/(\w+)', txt, re.I)))
    ai = [d for d in dst if DST.get(d.lower(), (0,))[0] >= 3]
    label = 'C2PA (Content Credentials)'
    if ai:
        lv = max(DST[d.lower()][0] for d in ai)
        fs.append(Finding(lv, 4, f'Záznam původu C2PA: {", ".join(ai)}' + (f' (vytvořil {gen})' if gen else ''), label))
    elif found and re.search(r'c2pa\.(created|placed|opened|edited)', txt):
        fs.append(Finding(3, 3, f'Záznam původu C2PA od nástroje AI: {", ".join(found)}', label))
    else:
        fs.append(Finding(2, 3, 'Soubor nese záznam původu C2PA' + (f' (vytvořil {gen})' if gen else '')
                          + ' – ověřte na contentcredentials.org/verify', label))


def _params_text(txt, where, fs, gens, rep):
    if not txt or len(txt) < 8:
        return
    if 'Steps:' in txt and ('Sampler:' in txt or 'CFG scale:' in txt or 'Seed:' in txt):
        gens.append('Stable Diffusion (AUTOMATIC1111 / Forge)')
        model = re.search(r'Model: ([^,\n]+)', txt)
        fs.append(Finding(4, 5, 'Parametry generátoru Stable Diffusion (kroky, sampler, seed)'
                          + (f', model {model.group(1)}' if model else ''), where))
        rep.prompt = rep.prompt or txt.split('Negative prompt:')[0].split('\nSteps:')[0].strip()
    elif re.search(r'--(ar|v|stylize|chaos|niji|sref)\b', txt) or 'Job ID:' in txt:
        gens.append('Midjourney')
        fs.append(Finding(4, 4, 'Zadání a parametry Midjourney (--ar, --v, Job ID)', where))
        rep.prompt = rep.prompt or txt.strip()


def _png_params(text, fs, gens, rep):
    keys = {k.lower(): k for k in text}
    if 'parameters' in keys:
        v = text[keys['parameters']]
        if 'fooocus' in v.lower():
            gens.append('Fooocus')
            fs.append(Finding(4, 5, 'Parametry generátoru Fooocus', 'PNG text'))
        else:
            _params_text(v, 'PNG text „parameters“', fs, gens, rep)
    if 'prompt' in keys and 'class_type' in text[keys['prompt']] or 'workflow' in keys:
        gens.append('ComfyUI')
        fs.append(Finding(4, 5, 'Pracovní postup ComfyUI uložený v PNG', 'PNG text'))
    if any(k in keys for k in ('invokeai_metadata', 'invokeai_graph', 'sd-metadata', 'dream')):
        gens.append('InvokeAI')
        fs.append(Finding(4, 5, 'Metadata InvokeAI', 'PNG text'))
    if 'sui_image_params' in keys:
        gens.append('SwarmUI')
        fs.append(Finding(4, 5, 'Parametry SwarmUI', 'PNG text'))
    src = ' '.join(text.get(keys[k], '') for k in ('software', 'source') if k in keys)
    com = text.get(keys['comment'], '') if 'comment' in keys else ''
    if 'novelai' in src.lower() or ('"steps"' in com and '"sampler"' in com):
        gens.append('NovelAI')
        fs.append(Finding(4, 5, 'Metadata NovelAI', 'PNG text'))
        try:
            rep.prompt = rep.prompt or json.loads(com).get('prompt', '')
        except ValueError:
            pass
    elif _generators(src):
        gens += _generators(src)
        fs.append(Finding(4, 3, f'Program v PNG: {src[:100]}', 'PNG text'))
    if 'description' in keys:
        _params_text(text[keys['description']], 'PNG popis', fs, gens, rep)
    if 'prompt' in keys and not rep.prompt and 'class_type' not in text[keys['prompt']]:
        rep.prompt = text[keys['prompt']]


def _weak(b, name, rep, fs):
    stem = os.path.splitext(os.path.basename(name))[0] if name else ''
    for rx, what in NAME_HINTS:
        if stem and re.search(rx, stem, re.I):
            fs.append(Finding(1, 2, f'Jméno souboru odpovídá výstupu generátoru ({what})', 'Jméno'))
            break
    strong = any(f.level >= 2 for f in fs)
    if b.size in AI_SIZES and not rep.camera and not strong:
        fs.append(Finding(1, 1, f'Rozměr {b.size[0]} × {b.size[1]} px je typický pro generátory AI '
                          '(sám o sobě nic neznamená)', 'Rozměr'))


def _verdict(rep):
    fs = rep.findings
    lv = max((f.level for f in fs), default=0)
    if rep.camera and lv <= 1:
        lv = 0
    rep.level = lv
    if lv == 0:
        rep.verdict = 'Bez stop AI; údaje ukazují fotoaparát' if rep.camera else (
            LEVELS[0] if rep.has_meta else 'Bez metadat – nelze určit')
        rep.stars = 3 if rep.camera else 0
    else:
        rep.verdict = LEVELS[lv]
        rep.stars = max(f.stars for f in fs if f.level == lv)
    fs.sort(key=lambda f: (-f.level, -f.stars))


def level_for(entry):
    """Rychlá úroveň pro odznak miniatury (0–4). Nikdy nevyhodí výjimku."""
    try:
        if entry.fmt is None or entry.fmt.cat != 'image':
            return 0
        if entry.inner:
            from . import vfs
            return analyze(vfs.read_bytes(entry)[:HEAD_BYTES * 8], entry.name).level
        return analyze(entry.real, entry.name).level
    except Exception:   # noqa: BLE001
        return 0


def analyze_entry(entry):
    if entry.inner:
        from . import vfs
        return analyze(vfs.read_bytes(entry), entry.name)
    return analyze(entry.real, entry.name)
