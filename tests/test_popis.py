"""Popis a datum fotky: rozpoznání českých zápisů data, co se zapíše do souboru a co se z něj zase přečte."""
import datetime
import io
import os

import pytest
from PIL import Image

from picsviewer.core import meta, oldphoto, photoinfo, popis

DNES = datetime.date(2026, 12, 25)


@pytest.mark.parametrize('text, iso, place', [
    ('1974', '1974', '1. 1. 1974'), ('asi 1950', '1950', '1. 1. 1950'), ('1974?', '1974', '1. 1. 1974'), ('kolem r. 1932', '1932', '1. 1. 1932'),
    ('24. 12. 1968', '1968-12-24', '24. 12. 1968'), ('24.12.1968', '1968-12-24', '24. 12. 1968'), ('24/12/1968', '1968-12-24', '24. 12. 1968'),
    ('24.12.68', '1968-12-24', '24. 12. 1968'), ('1968-12-24', '1968-12-24', '24. 12. 1968'), ('24. prosince 1968', '1968-12-24', '24. 12. 1968'),
    ('Štědrý den 24. 12. 1968', '1968-12-24', '24. 12. 1968'), ('5. července 74', '1974-07-05', '5. 7. 1974'),
    ('15 července 74', '1974-07-15', '15. 7. 1974'), ('neděle 7. 7. 1974', '1974-07-07', '7. 7. 1974'),
    ('červenec 1974', '1974-07', '1. 7. 1974'), ('v červenci 1974', '1974-07', '1. 7. 1974'), ('červen 1974', '1974-06', '1. 6. 1974'),
    ('ČERVNA 1974', '1974-06', '1. 6. 1974'), ('září 1939', '1939-09', '1. 9. 1939'), ('1974 květen', '1974-05', '1. 5. 1974'),
    ('7/1974', '1974-07', '1. 7. 1974'), ('7. 1974', '1974-07', '1. 7. 1974'), ('07.1974', '1974-07', '1. 7. 1974'), ('7/74', '1974-07', '1. 7. 1974'),
    ('1974-07', '1974-07', '1. 7. 1974'), ('léto 1974', '1974', '1. 7. 1974'), ('v létě 1974', '1974', '1. 7. 1974'), ('léto 74', '1974', '1. 7. 1974'),
    ("léto '74", '1974', '1. 7. 1974'), ('jaro 1950', '1950', '1. 4. 1950'), ('na podzim 1950', '1950', '1. 10. 1950'), ('zima 1950', '1950', '1. 1. 1950'),
    ('prázdniny 1981', '1981', '1. 7. 1981'), ('Vánoce 1968', '1968-12', '24. 12. 1968'), ('o Vánocích 1968', '1968-12', '24. 12. 1968'),
    ('Silvestr 1970', '1970-12', '31. 12. 1970'), ('50. léta', '1950', '1. 1. 1950'), ('padesátá léta', '1950', '1. 1. 1950'),
    ('léta padesátá', '1950', '1. 1. 1950'), ('v 30. letech', '1930', '1. 1. 1930'), ('začátek 60. let', '1960', '1. 1. 1960'),
    ('konec šedesátých let', '1968', '1. 1. 1968'), ('polovina 80. let', '1985', '1. 1. 1985'), ('50. léta, asi 1955', '1955', '1. 1. 1955'),
    ('1950-55', '1950', '1. 1. 1950'), ('1950–1955', '1950', '1. 1. 1950'), ('mezi 1950 a 1955', '1950', '1. 1. 1950'), ('před 1914', '1914', '1. 1. 1914'),
    ('1.–15. 7. 1974', '1974-07', '1. 7. 1974'), ('30. 6. - 14. 7. 1974', '1974', '30. 6. 1974'), ('30. 12. 1973 - 2. 1. 1974', '1973', '30. 12. 1973'),
    ('oslava 40 let 1988', '1988', '1. 1. 1988'), ('letadlo 1974', '1974', '1. 1. 1974'), ('29. 2. 1968', '1968-02-29', '29. 2. 1968'),
])
def test_datum(text, iso, place):
    w, why = popis.when(text, DNES)
    assert w is not None, why
    assert (w.iso, w.czech) == (iso, place)
    assert w.exif == datetime.datetime.strptime(place, '%d. %m. %Y').strftime('%Y:%m:%d 12:00:00')


@pytest.mark.parametrize('text, why', [
    ('', ''), ('   ', ''), ('babička', 'Rok z toho není poznat.'), ('léto', 'Rok z toho není poznat.'), ('24. 12.', 'Rok z toho není poznat.'),
    ('31. 2. 1970', 'Takové datum v kalendáři není.'), ('29. 2. 1970', 'Takové datum v kalendáři není.'), ('24. 13. 1970', 'Takové datum v kalendáři není.'),
    ('24. 12. 2030', 'To datum teprve bude.'), ('2031', 'To datum teprve bude.'), ('1803', 'Tehdy ještě fotky nebyly.'),
    ('léto 05', 'Rok napište čtyřmi číslicemi.'), ('24.12.05', 'Rok napište čtyřmi číslicemi.'),
])
def test_nerozpoznane_datum(text, why):
    assert popis.when(text, DNES) == (None, why)


@pytest.mark.parametrize('who, text, out', [
    ('Děda Karel u řeky', '', 'Děda Karel u řeky'), ('', 'léto 1974', 'léto 1974'), ('Děda', 'léto 1974', 'Děda, léto 1974'),
    ('Děda', '24. 12. 1968', 'Děda'), ('Děda', 'Štědrý den 24. 12. 1968', 'Děda, Štědrý den 24. 12. 1968'), ('Děda', 'nevím', 'Děda, nevím'),
    ('Děda', '1974', 'Děda, 1974'), ('Vánoce 1968 u babičky', '1968', 'Vánoce 1968 u babičky'), ('  Děda\tKarel\n', ' asi  1950 ', 'Děda Karel, asi 1950'),
    ('', '24. 12. 1968', ''), ('', '', ''),
])
def test_popis_do_souboru(who, text, out):
    assert popis.caption(who, text) == out
