"""Společné jádro tutoriálů řady Boy (PicsViewer, PDF-boy, OCR-boy): jeviště, titulky, přehrávač a výběr dílu.

Jádro nic neimportuje z programu, ve kterém běží; program dodá podtřídu `host.Host` a vlastní díly. Ve všech třech repech
je stejné, změna patří do všech (zkouška porovnává otisk v `CORE.txt`).

    pict      kreslené piktogramy (žádné znaky z písma)
    bar       pruh s titulkem, časem a ovládáním
    stage     jeviště: ukazatel, zvýraznění, obrázky nabídek
    acts, gestures   co smí scénář dílu (titulek, kliknutí, nabídka, psaní, tažení, kulisa)
    boxes     dialogy a nabídky programu vložené do jeviště
    player    čas, pauza, kapitoly
    chooser, theatre, host   výběr dílu, karta po dílu, spojení s programem
"""
