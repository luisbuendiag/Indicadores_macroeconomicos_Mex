"""La lectura ejecutiva conserva tipo de serie, horizonte y umbral del boletín."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document
import pytest

import notas_encuestas as source
import notas_encuestas_word as note


ROOT = Path(__file__).resolve().parents[1]


def survey(key):
    pages = json.loads((ROOT / f'tests/fixtures/{key.lower()}2026_10_pages.json').read_text())
    with patch.object(source.pdfplumber, 'open') as opener:
        opener.return_value.__enter__.return_value.pages = [
            SimpleNamespace(extract_text=lambda s=s: s) for s in pages]
        return source.extract(b'fixture', key)


def test_verified_igoec_streak_is_global_and_period_specific():
    f = survey('EMOE')
    streak = f['igoec_streak']
    assert (streak['months'], streak['side']) == (19, 'debajo')
    assert 'IGOEC' in streak['evidence'] and '48.4 puntos' in streak['evidence']
    page = f['pages'][0]
    assert not source.igoec_streak(page, '2026-08', 48.4)
    assert not source.igoec_streak(page, '2026-09', 48.5)
    above = page.replace('48.4', '51.0').replace('debajo', 'arriba')
    assert source.igoec_streak(above, '2026-09', 51)['side'] == 'arriba'


@pytest.mark.parametrize('original,replacement', [
    ('el IGOEC', 'el ICE'), ('19 meses', 'varios meses'),
    ('debajo', 'arriba'), ('50 puntos', '49 puntos'), ('Con esta última', 'Sin esta última'),
    ('19 meses', '19 meses seguidos por debajo y 20 meses'),
])
def test_streak_rejected_if_not_explicit_and_consistent(original, replacement):
    page = ' '.join(survey('EMOE')['pages'][0].split())
    assert original in page
    assert source.igoec_streak(page.replace(original, replacement), '2026-09', 48.4) is None


def test_threshold_and_ties_do_not_create_false_leaders():
    assert note.scope(4) == 'en los cuatro sectores'
    assert note.scope(1) == 'en un sector'
    assert note.movement(-1, points=True).endswith('punto')
    assert note.movement(0) == 'se mantuvo sin cambio'
    rows = [{'label': name, 'mom': v} for name, v in zip('abcd', [-1, -1, -.2, -.1])]
    assert note.confidence_change(rows) == 'Frente al mes anterior, la confianza bajó en los cuatro sectores.'
    rows[-1]['mom'] = 0
    assert 'sin cambio en un sector' in note.confidence_change(rows)


@pytest.mark.parametrize('key', ['EMIM', 'EMOE'])
def test_survey_docx_preserves_numeric_tables_and_facts(tmp_path, key):
    f = survey(key)
    out = tmp_path / (key + '.docx')
    note.build(f, 'https://www.inegi.org.mx/', ROOT / 'data/source/notas_machote/_PLANTILLA_NOTAS_VISUAL.docx', out)
    doc = Document(out)
    note.validate(f, doc)
    paragraphs = ' '.join(p.text for p in doc.paragraphs).replace('\u00a0', ' ')
    if key == 'EMIM':
        assert 'producción subió 4.1 % y el empleo bajó 1.0 %' in paragraphs
        assert '10 de los 21 subsectores. En 5 de ellos' in paragraphs
        assert 'sin ponderar' in paragraphs
    else:
        assert '19 meses consecutivos por debajo de 50 puntos' in paragraphs
        assert 'de cuatro' not in paragraphs
