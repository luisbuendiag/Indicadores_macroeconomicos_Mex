"""Cobertura de la nota comercial con los boletines de agosto de 2026."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from docx import Document

import notas_actividad as source
import notas_actividad_word as note
from build_activity_notes import validate_tables


ROOT = Path(__file__).resolve().parents[1]


def facts(key, replace=None):
    pages = json.loads((ROOT / f'tests/fixtures/{key.lower()}2026_10_pages.json').read_text())
    if replace:
        before, after = replace
        i = 1 if key == 'IGAE' else 3
        assert before in pages[i]
        pages[i] = pages[i].replace(before, after)
    with patch.object(source.pdfplumber, 'open') as opener:
        opener.return_value.__enter__.return_value.pages = [
            SimpleNamespace(extract_text=lambda s=s: s) for s in pages]
        return source.extract(b'fixture', key)


def test_igae_sector_universe_and_adjusted_series():
    sectors = facts('IGAE')['sectors']
    assert len(sectors) == 18
    assert all(r['original'] is None and r['ytd'] is None for r in sectors)
    assert sum(r['mom'] < 0 for r in sectors) == 6
    rows = {r['code']: r for r in sectors}
    assert rows['22']['mom'] == 1.2 and rows['22']['yoy'] == 1.4
    assert rows['23']['mom'] == 0
    assert rows['53']['index'] == 115.4


def test_imai_manufacturing_only_original_series():
    sectors = facts('IMAI')['sectors']
    assert len(sectors) == 21
    assert all(r['mom'] is None and r['yoy'] is None and r['index'] is None for r in sectors)
    rows = {r['code']: r for r in sectors}
    assert rows['334']['original'] == 12.2 and rows['334']['ytd'] == 3.1
    assert rows['316']['original'] == -4.0 and '31-33' not in rows


@pytest.mark.parametrize('key,before,after', [
    ('IGAE', '43 Comercio', '46 Comercio'),
    ('IGAE', '123.3 0.3 2.4', '123.3 ND 2.4'),
    ('IGAE', '115.4 0.1 0.7', '115.4 0.1 0.7 5.1'),
    ('IMAI', '334 12.2 3.1', '334 12.2'),
])
def test_ambiguous_detail_is_omitted_without_changing_aggregates(key, before, after):
    f = facts(key, (before, after))
    assert f['sectors'] == []
    assert f['rows'] == facts(key)['rows']


def test_narrative_handles_zero_ties_and_accumulation():
    assert 'cayó 0.7' in note.headline({'mom': -.7, 'yoy': 3}, True)
    assert 'sin cambio' in note.headline({'mom': 0, 'yoy': 0}, False)
    assert note.accumulated('2026-01') == 'Enero'
    assert note.accumulated('2026-09') == 'Enero a septiembre'
    parts = facts('IGAE')['rows'][1:]
    for part, v in zip(parts, [-.5, -1.4, -.2]):
        part['mom'] = v
    assert 'La industria registró la mayor caída' in note.balance(parts, 'mom')
    parts[0]['mom'] = -1.4
    assert 'mayor' not in note.balance(parts, 'mom')


@pytest.mark.parametrize('key,detail', [('IGAE', True), ('IMAI', True), ('IGAE', False)])
def test_layout_keeps_tables_and_two_charts(tmp_path, key, detail):
    f = facts(key)
    if not detail:
        f['sectors'] = []
    out = tmp_path / f'{key}.docx'
    template = ROOT / 'data/source/notas_machote/_PLANTILLA_NOTAS_VISUAL.docx'
    note.build(f, 'https://www.inegi.org.mx/', template, out)
    doc = Document(out)
    validate_tables(f, doc)
    assert 'Enero a agosto' in doc.tables[2].cell(0, 2).text
    assert sum(bool(p.paragraph_format.page_break_before) for p in doc.paragraphs) == 1
    assert all('Enero–mes' not in p.text for p in doc.paragraphs)
    if detail:
        assert all(r['label'] in doc.inline_shapes[-1]._inline.docPr.get('descr') for r in f['sectors'])
