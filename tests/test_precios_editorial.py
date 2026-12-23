"""F-079. El contexto histórico es opcional y nunca sustituye al boletín."""
from copy import deepcopy

import pytest

import notas_precios as N
import notas_precios_word as V


def sample():
    facts = dict(indicator='INPC', ym='2026-11', period='Nov 26', index=148.176,
                 rows=[], generics=[])
    cols = [{} for _ in range(12)]
    cols[0] = dict(index=0, fmt='idx', label='INPC (índice)')
    for ident, title, col, prior, latest, old_month, month in [
        ('total', 'INPC', 2, 3.80, 3.88, .66, .78),
        ('subyacente', 'Subyacente', 5, 4.43, 3.65, .19, .04),
        ('no_subyacente', 'No subyacente', 11, 1.73, 4.65, 2.28, 3.33),
    ]:
        cols[col-1] = dict(index=col-1, fmt='pct-raw', label=title+' var. mensual (%)')
        cols[col] = dict(index=col, fmt='pct-raw', label=title+' inflación anual (%)')
        facts['rows'].append(dict(id=ident, yoy=latest, prior_yoy=prior, mom=month,
                                  values=[None, old_month, month]))
    facts['rows'][0]['incidence'] = .782
    for label, inc in [('Electricidad', .283), ('Jitomate', .258), ('Tomate verde', .088),
                       ('Cebolla', -.088), ('Transporte aéreo', -.017), ('Naranja', -.011)]:
        facts['generics'].append(dict(label=label, incidence=inc))
    obs = []
    for ym, general, core, other in [
        ('Nov 25', 3.80, 4.43, 1.73), ('Dic 25', 3.69, 4.33, 1.61),
        ('Ene 26', 3.79, 4.52, 1.39), ('Feb 26', 4.02, 4.50, 2.44),
        ('Mar 26', 4.59, 4.45, 5.05), ('Abr 26', 4.45, 4.26, 4.94),
        ('May 26', 3.94, 4.19, 3.10), ('Jun 26', 3.37, 4.03, 1.11),
        ('Jul 26', 3.12, 3.95, .39), ('Ago 26', 3.26, 3.80, 1.50),
        ('Sep 26', 3.45, 3.81, 2.25), ('Oct 26', 3.75, 3.80, 3.59),
        ('Nov 26', 3.88, 3.65, 4.65),
    ]:
        values = [None]*12
        values[2], values[5], values[11] = general, core, other
        obs.append(dict(period=ym, values=values))
    obs[0]['values'][1::3] = [.66, .19, None, 2.28]
    obs[-1]['values'][1::3] = [.78, .04, None, 3.33]
    obs[-1]['values'][0] = 148.176
    ind = dict(key='INPC', frecuencia='Mensual', ajuste_estacional='Cifras originales',
               last_observation='Nov 26', observations=obs, columns=cols)
    return facts, ind


def test_history_does_not_confuse_year_and_month_or_mutate_source():
    f, ind = sample()
    original = deepcopy(ind)
    f['history'] = N.price_history(f, ind)
    assert ind == original
    assert f['history'][0]['general'] == 3.80
    assert f['history'][-2]['general'] == 3.75
    assert len(N.history_evidence(f)) == 39
    assert 'subió a 3.88 % y la subyacente bajó a 3.65 %' in V.headline(f)
    assert '4 meses consecutivos' in V.trend_title(f['history'])
    f['history'][-1]['general'] = 3.75
    assert 'se mantuvo' in V.headline(f)
    assert 'consecutivos' not in V.trend_title(f['history'])


@pytest.mark.parametrize('mutate', [
    lambda i: i.update(frecuencia='Quincenal'),
    lambda i: i.update(ajuste_estacional='Desestacionalizada'),
    lambda i: i['columns'][2].update(fmt='pct-frac'),
    lambda i: i['columns'][5].update(label='Otra serie'),
    lambda i: i['observations'].pop(4),
    lambda i: i['observations'][2].update(period='Dic 25'),
    lambda i: i['observations'][4]['values'].__setitem__(5, float('nan')),
    lambda i: i['observations'][6]['values'].__setitem__(11, None),
    lambda i: i['observations'][0]['values'].__setitem__(2, 3.75),
    lambda i: i['observations'][-1]['values'].__setitem__(0, 147.026),
    lambda i: i['observations'][-1]['values'].__setitem__(5, 3.80),
    lambda i: i['observations'][-1]['values'].__setitem__(1, .0078),
])
def test_unverified_history_falls_back_to_same_edition(mutate):
    f, ind = sample()
    mutate(ind)
    assert N.price_history(f, ind) == []
    assert V.headline(f) == 'La inflación anual fue de 3.88 %'


def test_incidence_uses_official_thousandths_and_safe_denominator():
    f, ind = sample()
    assert V.contributions(f)[2:] == (.541, 69)
    f['rows'][0].update(mom=.10, incidence=.104)
    assert V.contributions(f)[3] is None  # fuertes compensaciones
    f['rows'][0].update(mom=0, incidence=0)
    assert V.contributions(f) is None
    assert 'no cambió' in V.movement(0, 'mes')
    f['rows'][0].update(mom=-.20, incidence=-.20)
    assert V.contributions(f)[2] == -.105
    assert 'restaron' in V.contribution_text(f)
    f['indicator'] = 'INPP'
    assert N.price_history(f, ind) == []
    assert V.contributions(f)[3] is None
    assert 'bajó 0.20 % mensual' in V.headline(f)


def test_tariff_requires_matching_footnote_month_and_city_count():
    products = [dict(source_label='Electricidad2/')]
    pages = ['tarifas eléctricas de temporada de cálida en 2 ciudades', '', '',
             '2/ El programa de tarifas eléctricas de temporada cálida terminó su periodo de vigencia '
             'durante noviembre en las siguientes ciudades: Colima y Hermosillo. Fuente: INEGI.']
    assert '2 ciudades' in N.tariff_context(pages, 'noviembre', products)
    assert N.tariff_context(pages, 'octubre', products) is None
    pages[0] = pages[0].replace('2 ciudades', '3 ciudades')
    assert N.tariff_context(pages, 'noviembre', products) is None
