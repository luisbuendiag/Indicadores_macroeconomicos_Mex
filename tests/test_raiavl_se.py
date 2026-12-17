import csv
import json
import hashlib
import openpyxl
import pytest
from raiavl_se import ROOT, rows


def test_reporte_vehiculos():
    data = json.loads((ROOT/'data/raiavl.json').read_text())
    table = rows(data)
    dest = ROOT/'downloads/raiavl'
    meta = json.loads((dest/'edicion.json').read_text())
    assert meta['filas'] == table[-24:]
    assert meta['periodo'] == table[-1][0]
    for ext in ('pdf','xlsx','csv'):
        assert hashlib.sha256((dest/('RAIAVL.'+ext)).read_bytes()).hexdigest() == meta['sha256'][ext]
    book = openpyxl.load_workbook(dest/'RAIAVL.xlsx')
    assert len(book.active._charts)==2
    with (dest/'RAIAVL.csv').open(encoding='utf-8-sig') as f:
        csv_rows = list(csv.reader(f))[1:]
    for model, excel, text in zip(table,list(book.active.values)[1:],csv_rows,strict=True):
        assert model[:4] == list(excel[:4])
        assert [str(n) for n in model[:4]] == text[:4]
        for i in range(4,7):
            if model[i] is None:
                assert excel[i] is None and not text[i]
            else:
                assert model[i]*100 == pytest.approx(excel[i],abs=1e-8)
                assert model[i]*100 == pytest.approx(float(text[i]),abs=1e-8)
    data['meses'][table[-1][0]] = {'venta':1}
    with pytest.raises(ValueError):
        rows(data)
