import csv
import json
from datetime import date
from io import BytesIO
from pathlib import Path

import openpyxl
import pytest
import enco_se as icc


def test_months_and_products(monkeypatch, tmp_path):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = 'SIEC-ENCO-ICC'
    sheet['B3'] = 'Series desestacionalizadas del Indicador de confianza del consumidor'
    sheet['B4'] = 'Puntos'
    sheet['B11'] = 'Indicador de confianza del consumidor'
    for i in range(13):
        sheet.cell(9,4+i,2025 if i<2 else 2026)
        sheet.cell(10,4+i,icc.MONTHS[(10+i)%12])
        sheet.cell(11,4+i,40+i/10)
    buf = BytesIO()
    book.save(buf)
    monkeypatch.setattr(icc, 'urlopen', lambda url, timeout: BytesIO(buf.getvalue()))
    data = icc.read_edition(date(2026,12,15))
    assert data['periodo'] == '2026-11'
    assert data['mensual'] == 0.1 and data['anual'] == 1.2
    with pytest.raises(ValueError):
        icc.read_edition(date(2026,11,15))
    icc.products(data,tmp_path,Path(icc.__file__).parents[1]/'assets/fonts/NotoSans.ttf')
    rows = list(csv.reader((tmp_path/'ICC.csv').read_text('utf-8-sig').splitlines()))
    assert len(rows) == 14 and rows[-1][0]=='2026-11'
    assert (tmp_path/'ICC.pdf').read_bytes().startswith(b'%PDF')
    wb = openpyxl.load_workbook(tmp_path/'ICC.xlsx')
    assert wb.active['B14'].value == float(rows[-1][1]) == data['nivel']


def test_preserve_valid_edition(monkeypatch,tmp_path):
    (tmp_path/'data').mkdir()
    target = tmp_path/'data/enco_se.json'
    target.write_text(json.dumps({'periodo':'2026-11'}))
    def unavailable(day):
        raise TimeoutError
    monkeypatch.setattr(icc,'read_edition',unavailable)
    with pytest.raises(TimeoutError):
        icc.refresh(tmp_path,date(2027,1,2))
    assert json.loads(target.read_text()) == {'periodo':'2026-11'}


def test_isolated_font_cache(monkeypatch, tmp_path):
    (tmp_path/'data').mkdir()
    shared = str(tmp_path/'shared')
    monkeypatch.setenv('MPLCONFIGDIR', shared)
    monkeypatch.setattr(icc, 'read_edition', lambda day: {'periodo': '2026-11'})
    def render(data, folder, font):
        cache = Path(icc.os.environ['MPLCONFIGDIR'])
        assert str(cache) != shared
        (cache/'fontlist.json').write_text('[]')
        raise RuntimeError('render')
    monkeypatch.setattr(icc, 'products', render)
    with pytest.raises(RuntimeError, match='render'):
        icc.refresh(tmp_path, date(2026, 12, 15))
    assert icc.os.environ['MPLCONFIGDIR'] == shared
    assert not (tmp_path/'data/enco_se.json').exists()
