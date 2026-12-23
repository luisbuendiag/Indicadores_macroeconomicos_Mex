"""Regresión de la narrativa ajustada del boletín 808/26, páginas 5 y 7."""
import pytest
from notas_bcmm import adjusted

EXPORTS = """
La balanza comercial registró un superávit de 783 mdd, monto que se compara con el superávit de 1 816 mdd de octubre.
Resultó de la disminución del superávit de la balanza de productos no petroleros pasó de 5 995 mdd a 4 339 mdd
y un descenso del déficit de la balanza de productos petroleros pasó de 4 180 mdd a 3 556 mdd.
Las exportaciones totales registraron un incremento mensual de 1.19 por ciento.
Este resultó de aumentos de 1.05 % en las no petroleras y de 7.89 % en las exportaciones petroleras.
En este grupo, las manufactureras presentaron un avance mensual de 0.75 por ciento.
Esta tasa derivó de un ascenso de 1.56 % en las manufactureras no automotrices
y de una disminución de 2.24 % en las exportaciones automotrices.
"""
IMPORTS = """
Las importaciones totales de mercancías mostraron un aumento mensual de 2.52 %,
producto de un alza de 3.39 % en las importaciones no petroleras y de una caída de 8.39 % en las petroleras.
Por uso se observaron incrementos mensuales de 2.49 % en las importaciones de bienes de consumo
(ascenso de 5.91 % en las de bienes de consumo no petroleros) y de 2.84 % en las de bienes de uso intermedio
(avance de 3.50 % en las de bienes de uso intermedio no petroleros).
Las de bienes de capital registraron una reducción de 1.44 por ciento.
"""


def test_noviembre():
    rates, balances, month = adjusted([''] * 4 + [EXPORTS, '', IMPORTS])
    assert month == 'octubre'
    assert {r['id']: r['value'] for r in rates} == {
        'exports': 1.19, 'exports_non_oil': 1.05, 'exports_oil': 7.89,
        'manufacturing': .75, 'non_automotive': 1.56, 'automotive': -2.24,
        'imports': 2.52, 'imports_non_oil': 3.39, 'imports_oil': -8.39,
        'consumption': 2.49, 'consumption_non_oil': 5.91, 'intermediate': 2.84,
        'intermediate_non_oil': 3.5, 'capital': -1.44,
    }
    assert {r['id']: (r['previous'], r['current']) for r in balances} == {
        'balance': (1816, 783), 'balance_non_oil': (5995, 4339), 'balance_oil': (-4180, -3556),
    }


@pytest.mark.parametrize('bad', ['aumentos de', 'ascenso de', '5 995 mdd'])
def test_no_inferir_signos_ni_saldos(bad):
    with pytest.raises(ValueError):
        adjusted([''] * 4 + [EXPORTS.replace(bad, 'sin dato'), '', IMPORTS])
