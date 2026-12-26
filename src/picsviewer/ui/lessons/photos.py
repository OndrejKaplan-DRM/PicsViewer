"""Díly 1–5: listování, hledání, prohlížení zblízka, výběr ze série a popis fotek."""


def browse(s):
    """1. Otevřít složku a listovat."""
    w = s.win
    yield s.chapter('Kde co je')
    yield s.say('Fotky z dovolené leží ve složce. Vlevo jsou složky, uprostřed miniatury toho, co je uvnitř.', 'folder', '→', 'photos')
    yield s.frame('@tree', 'složky')
    yield s.frame('@list', 'fotky')
    yield s.rest()
    s.unframe()
    yield s.say('Jedno kliknutí fotku vybere: vpravo se ukáže větší náhled a pod ním údaje o souboru.', 'click', 'photo')
    yield s.click('file:Smrky.jpg')
    yield s.frame('@preview', 'náhled')
    yield s.frame('@info', 'údaje')
    yield s.rest()
    s.unframe()
    yield s.chapter('Listování')
    yield s.say('Dvojklik nebo F3 otevře fotku přes celé okno.', 'click', 'view')
    yield s.click('file:Louka_01.jpg', double=True)
    yield s.until(lambda: w.mode == 'viewer' and w.viewer.ready(0), what='fotka se neotevřela')
    yield s.say('Na další fotku se jde kolečkem myši, šipkou vpravo nebo tlačítkem nahoře.', 'wheel', 'photos')
    yield s.wheel('@image', -2)
    yield s.press('next')
    yield s.click('next')
    yield s.say('Šipka vlevo se vrací. Dole je vidět jméno, pořadí a rozměry.', 'photo')
    yield s.press('prev')
    yield s.frame('@status')
    yield s.rest()
    s.unframe()
    yield s.say('Esc vrátí na seznam a fotka, u které se skončilo, zůstane vybraná.', 'photos')
    yield s.press('back_to_list')
    s.need(w.mode == 'browser', 'Esc nevrátil na seznam')
