"""Cvičné výkresy pro testy převodu na čáry: kreslí se čtyřikrát větší a zmenší, takže čáry mají přesnou polohu i měkký okraj."""
import math

from PIL import Image, ImageDraw, ImageFont

UP = 4


class Papir:
    def __init__(self, w=1200, h=900, color=255):
        self.size = (w, h)
        self.im = Image.new('L' if isinstance(color, int) else 'RGB', (w * UP, h * UP), color)
        self.q = ImageDraw.Draw(self.im)

    def cara(self, *pts, w=5, ink=20):
        p = [(x * UP, y * UP) for x, y in pts]
        self.q.line(p, fill=ink, width=round(w * UP), joint='curve')
        return self

    def carkovana(self, a, b, on=22, off=12, w=5):
        ln = math.dist(a, b)
        at = 0.0
        while at < ln:
            p, q = (tuple(u + (v - u) * min(t, ln) / ln for u, v in zip(a, b)) for t in (at, at + on))
            self.cara(p, q, w=w)
            at += on + off
        return self

    def kruh(self, x, y, r, w=5, od=0, do=360):
        r += w / 2
        self.q.arc([v * UP for v in (x - r, y - r, x + r, y + r)], od, do, fill=20, width=round(w * UP))
        return self

    def text(self, x, y, t, size=30, svisle=False):
        """Text od levého horního rohu; `svisle` = psaný zdola nahoru, jako kóta svislé zdi (roh je zase levý horní)."""
        font = ImageFont.load_default(size * UP)
        if not svisle:
            self.q.text((x * UP, y * UP), t, fill=20, font=font)
            return self
        x0, y0, x1, y1 = font.getbbox(t)
        g = Image.new('L', (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(g).text((-x0, -y0), t, fill=255, font=font)
        g = g.rotate(90, expand=True)
        self.im.paste(20, (x * UP, y * UP), g)
        return self

    def odpor(self, x, y, zubu=6, w=5, krok=14, vyska=16):
        """Zubatá značka odporu na vodorovném drátu; vrací její konec."""
        pts = [(x, y)] + [(x + krok * (i + .5), y + (vyska if i % 2 else -vyska)) for i in range(zubu)] + [(x + krok * zubu, y)]
        self.cara(*pts, w=w)
        return pts[-1]

    def hotovo(self, otocit=0.0):
        im = self.im.resize(self.size, Image.Resampling.BOX)
        return im.rotate(otocit, Image.Resampling.BICUBIC, fillcolor=255 if im.mode == 'L' else (255, 255, 255)) if otocit else im


def plan():
    """Půdorys s kótami: tři vodorovné a dvě svislé, nahoře dlouhý nadpis těsně nad kótami. Vrací (papír, vodorovné, svislé)."""
    p = Papir(1400, 1000)
    p.cara((260, 260), (1260, 260), (1260, 880), (260, 880), (260, 260), w=9).cara((700, 260), (700, 880), w=9)
    p.cara((260, 200), (1260, 200), w=2).cara((190, 260), (190, 880), w=2)
    p.text(260, 62, 'Pudorys prizemi domu c. 1203 merene na miste 14. brezna', 34)
    p.text(430, 150, '4 400', 30).text(930, 150, '5 600', 30).text(900, 560, 'KUCHYN', 32)
    p.text(140, 380, '3 150', 30, svisle=True).text(140, 690, '2 050', 30, svisle=True)
    return p, 4, 2


def schema():
    """Obvod s dvěma stejnými proměnnými odpory, jeden je na výšku (otočený o 90°); vrací (papír, jejich středy)."""
    p = Papir()
    p.cara((200, 200), (400, 200)).cara((520, 200), (1000, 200), (1000, 380)).cara((1000, 500), (1000, 700), (200, 700), (200, 200))
    p.cara((400, 180), (520, 180), (520, 220), (400, 220), (400, 180)).cara((420, 250), (490, 150), w=3)
    p.cara((980, 380), (1020, 380), (1020, 500), (980, 500), (980, 380)).cara((1050, 480), (950, 410), w=3)
    p.kruh(600, 700, 45)
    p.text(420, 270, 'R1 470').text(830, 470, 'R2 1k')
    return p, [(460, 200), (1000, 440)]
