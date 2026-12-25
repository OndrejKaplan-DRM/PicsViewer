"""Samotest verzí 1.6 a 1.7 (volá selftest._ui): zobrazený soubor není zamčený, ukázky se dohrají, druh obsahu se pozná."""
import os
import time
import zipfile


def _samples(folder):
    from PIL import Image
    pages = [Image.new('RGB', (300, 200), c) for c in ('red', 'green', 'blue')]
    at = lambda n: os.path.join(folder, n)      # noqa: E731
    pages[0].save(at('strany.tif'), save_all=True, append_images=pages[1:])
    pages[0].save(at('strany.pdf'), save_all=True, append_images=pages[1:])
    pages[0].save(at('animace.gif'), save_all=True, append_images=pages[1:], duration=60, loop=0)
    Image.new('L', (400, 300), 90).save(at('seda.tif'))
    Image.new('RGBA', (64, 64), 'navy').save(at('ikona.ico'), sizes=[(16, 16), (64, 64)])
    pages[1].save(at('fotka.jpg'))
    with zipfile.ZipFile(at('album.zip'), 'w') as z:
        z.write(at('fotka.jpg'), 'fotka.jpg')
    return ['strany.tif', 'strany.pdf', 'animace.gif', 'seda.tif', 'ikona.ico', 'fotka.jpg', 'album.zip']


def run_ui(rep, app, w, shots_dir):
    from .selftest import _check, _pump, need

    def locks():
        """Co je na obrazovce (u ZIPu obálka v seznamu), musí jít hned přejmenovat a smazat."""
        folder = os.path.join(str(w.paths.home), 'zamky16')
        os.makedirs(folder, exist_ok=True)
        names, bad = _samples(folder), []
        w.navigate(folder)
        _pump(app, 1.2)
        for n in names:
            p = os.path.join(folder, n)
            if not n.endswith('.zip'):
                w.open_path(p)
                if w.mode != 'viewer':
                    w.enter_viewer()
                _pump(app, 0.7)
            try:
                os.rename(p, p + '.nove')
                os.remove(p + '.nove')
            except OSError as e:
                bad.append(f'{n}: {e}')
            if w.mode == 'viewer':
                w.back_to_list()
        need(not bad, 'zamčené soubory: ' + '; '.join(bad))
        return f'{len(names)} druhů souborů jde při zobrazení přejmenovat i smazat'

    def tours():
        from .ui.ukazky import tour, tourtips
        from .ui.ukazky.tourstage import Player
        done, played, t = [], 0, time.perf_counter()
        for topic in ('zaklady', 'bezpeci', 'stare'):
            d = tour.show(w, topic)
            need(isinstance(d.player, Player), 'ukázka se neotevřela')
            d.end_card = lambda: done.append(1)
            d.player.strict = True
            d.player.speed = d.stage.speed = 30
            played += len(d.player.tips)
            want, end, shot = len(done) + 1, time.time() + 60, False
            while len(done) < want and time.time() < end:
                _pump(app, 0.02)
                if d.player is not None and d.player.i >= 2 and d.stage.bubble.text.text() and not shot:   # až s větou
                    d.grab().save(os.path.join(shots_dir, f'shot_tour_{topic}.png'))
                    shot = True
            need(len(done) == want, f'ukázka {topic} se nedohrála')
            d.close()
            _pump(app, 0.3)
        total = sum(len(x[4]) for x in tourtips.TOPICS)
        return f'{played} tipů ze {total} dohráno za {time.perf_counter() - t:.1f} s (30× zrychleně)'

    def kinds():
        """Tabulka nakreslená linkami a čísly: poznat na pozadí a ukázat ve stavovém řádku."""
        from PIL import Image, ImageDraw, ImageFont
        im = Image.new('RGB', (1000, 1400), '#f6f4ee')
        d, f = ImageDraw.Draw(im), ImageFont.load_default(size=20)
        for r in range(31):
            d.line((80, 100 + r * 38, 920, 100 + r * 38), fill='#222', width=2)
        for x in (80, 420, 590, 760, 920):
            d.line((x, 100, x, 1240), fill='#222', width=2)
        for r in range(30):
            for x in (92, 450, 620, 790):
                d.text((x, 108 + r * 38), f'{(r + 3) * x % 97531} Kc', font=f, fill='#222')
        p = os.path.join(str(w.paths.home), 'tabulka17.png')
        im.save(p)
        w.open_path(p)
        end = time.time() + 20
        while w.kind_hint.last is None and time.time() < end:
            _pump(app, 0.05)
        k = w.kind_hint.last
        need(k is not None and k.id == 'tabulka', f'druh obsahu: {k}')
        need(w.status.labels['kind'].text(), 've stavovém řádku chybí nápověda')
        w.grab().save(os.path.join(shots_dir, 'shot_druh.png'))
        w.back_to_list()
        return f'{k.id}, jistota {k.sure:.2f}, {k.why}'
    _check(rep, 'ui_locks_16', locks)
    _check(rep, 'ui_tours_16', tours)
    _check(rep, 'ui_kind_17', kinds)
