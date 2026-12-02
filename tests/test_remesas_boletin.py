import copy
from datetime import date

import pytest

import build_data

OLD_URL = 'https://www.banxico.org.mx/publicaciones-y-prensa/remesas/{29952C3D-1F6B-1CF3-9AD6-0DC1B3912796}.pdf'
NEW_URL = 'https://www.banxico.org.mx/publicaciones-y-prensa/remesas/{FF43A2D7-52B6-3024-8A37-2649704DE7C0}.pdf'
SIE = 'https://www.banxico.org.mx/SieInternet/consultarDirectorioInternetAction.do?accion=consultarCuadro&idCuadro=CE81'
SEPTEMBER = {'clave': 'REMESAS', 'estatus': 'publicado', 'fecha_iso': '2026-11-03',
             'fecha_publicacion': '3 de noviembre de 2026', 'periodo_referencia': 'Septiembre 2026',
             'url_boletin': OLD_URL}
OCTOBER = {'clave': 'REMESAS', 'estatus': 'publicado', 'fecha_iso': '2026-12-01',
           'fecha_publicacion': '1 de diciembre de 2026', 'periodo_referencia': 'Octubre 2026',
           'url_boletin': NEW_URL}


@pytest.mark.parametrize('last,events,expected_date,expected_url', [
    ('Oct 26', [SEPTEMBER, OCTOBER], '1 de diciembre de 2026', NEW_URL),
    ('Sep 26', [SEPTEMBER, OCTOBER], '3 de noviembre de 2026', OLD_URL),
    ('Oct 26', [SEPTEMBER], None, SIE),
    ('Oct 26', [], None, SIE),
    ('Oct 26', [{**OCTOBER, 'estatus': 'próximo'}], None, SIE),
    ('Oct 26', [{**OCTOBER, 'fecha_iso': '2026-12-02'}], None, SIE),
    ('Oct 26', [{**OCTOBER, 'url_boletin': 'https://www.banxico.org.mx/publicaciones-y-prensa/remesas/'}], '1 de diciembre de 2026', SIE),
    ('Oct 26', [SEPTEMBER, {**OCTOBER, 'url_boletin': None}], '1 de diciembre de 2026', SIE),
])
def test_remesas_metadata_matches_published_observation(monkeypatch, tmp_path, last, events,
                                                       expected_date, expected_url):
    observations = [{'period': 'Sep 26', 'values': [5373.4019, 0.01554, 47186.6261, 0.021228]}]
    if last == 'Oct 26':
        observations.append({'period': 'Oct 26', 'values': [6068.6605, 0.062769, 53255.2866, 0.026235]})
    ind = {'last_observation': last, 'observations': observations, 'frecuencia': 'Mensual',
           'fuente': {'nombre': 'Banco de México', 'link': SIE},
           'fecha_publicacion': SEPTEMBER['fecha_publicacion'], 'url_boletin_oficial': OLD_URL}
    payload = {'indicators': {'REMESAS': ind}}
    expected_obs = copy.deepcopy(observations)
    monkeypatch.setattr(build_data.L, 'DATA_DIR', tmp_path)
    monkeypatch.setattr(build_data.build_calendar, 'build', lambda **_: {'items': events})
    monkeypatch.setattr(build_data.lib_kpicfg, 'get_cfg', lambda *args: {})
    monkeypatch.setattr(build_data.lib_kpicfg, 'build_cfg', lambda **_: None)
    monkeypatch.setattr(build_data.lib_metrics, 'compute_all_metrics', lambda _: {})

    build_data.apply_freshness_and_meta(payload, {'warnings': []}, as_of=date(2026, 12, 1), offline=True)

    assert ind['fecha_publicacion'] == expected_date
    assert ind['fecha_publicacion_oficial'] == expected_date
    assert ind['fecha_ultima_publicacion'] == expected_date
    assert ind['url_boletin_oficial'] == expected_url
    assert ind['observations'] == expected_obs
