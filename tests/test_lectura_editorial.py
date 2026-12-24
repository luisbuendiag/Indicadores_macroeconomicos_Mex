"""Casos de lectura, identificación y descarga de notas del INEGI."""
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from docx import Document
from lxml import etree


from notas_bcmm_word import saldos_originales
from notas_layout import acumulado, cambio, diferencia
from notas_sic_word import lectura
from notas_word import fecha_boletin


URL = "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/2026/igae/igae2026_12.pdf"


def test_periodos_y_cambios():
    assert fecha_boletin("2027-01-04") == "4 de enero de 2027"
    assert acumulado("2026-01") == "enero"
    assert acumulado("2026-09", True) == "ene–sep"
    assert acumulado("2026-10") == "enero a octubre"
    assert diferencia(-0.0, 2) == "0.00"
    assert diferencia(0.001, 2) == "0.00"
    assert diferencia(0.07, 2) == "+0.07"
    assert cambio(0) == "se mantuvo sin cambio"


@pytest.mark.parametrize("tasa", [0.0, -0.0, 0.04, -0.04, 0.049, -0.049])
def test_cambio_sin_direccion_si_redondea_a_cero(tasa):
    assert cambio(tasa) == "se mantuvo sin cambio"


@pytest.mark.parametrize("tasa, esperado", [
    (0.05, "aumentó 0.1%"),
    (-0.05, "disminuyó 0.1%"),
    (0.051, "aumentó 0.1%"),
    (-0.051, "disminuyó 0.1%"),
    (1.2, "aumentó 1.2%"),
    (-1.2, "disminuyó 1.2%"),
])
def test_cambio_conserva_direccion_y_precision(tasa, esperado):
    assert cambio(tasa) == esperado


def test_ciclo_detiene_racha_en_cero():
    group = dict(name="Coincidente", ym="2026-09", delta=-0.02, level=99.9,
                 history=[dict(values=[d]) for d in [-0.03, 0, -0.01, -0.02]])
    assert "2 descensos mensuales consecutivos" in lectura(group)
    group["delta"] = 0.01
    assert "consecutivos" not in lectura(group)


def test_saldo_de_enero_se_compara_con_diciembre_sin_tomar_el_acumulado():
    f = dict(ym="2026-01", history=[dict(id=name, values=[0, 0, 0, pre, post, 999])
                                   for name, pre, post in [
                                       ("balance", 20, -10), ("balance_oil", -30, -40),
                                       ("balance_non_oil", 50, 30)]])
    text = saldos_originales(f)
    assert text.startswith("De diciembre a enero")
    assert all(x in text for x in ("20 a -10", "-30 a -40", "50 a 30"))
    assert "999" not in text



def test_componentes_sin_dato(tmp_path):
    from notas_layout import tasa_cuadro, Layout
    from notas_demanda_word import tables, CORE
    assert cambio(None) == 'no tiene dato comparable'
    for key in ('CONSUMO', 'IMFBCF'):
        rows = [dict(id=i, label=i, mom=0., yoy=1., original=1., ytd=2.)
                for i in CORE[key] + ['total_privada', 'total_publica']]
        f = dict(indicator=key, rows=rows, originals=rows, index=110.,
                 ym='2026-09', publication_date='2026-11-01')
        rows[1]['mom'] = None
        assert tables(f)[1][2][1] == 'Sin dato'
        assert tables(f)[1][1][1] == '0.0'
    with pytest.raises(ValueError):
        tasa_cuadro(dict(id='total', yoy=None), 'yoy')
    x = SimpleNamespace(doc=Document(),out=tmp_path/'prueba.docx')
    Layout.bars(x,'serie',['A','B'],[None,0.0],'Comparación','%',other=[1.0,None])
    assert len(x.doc.inline_shapes)==1
