"""Acquire monthly state CPI from the public INEGI price tree and the official PDF."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from hashlib import sha256
from json import dumps
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from build_estados_inpc import BASE, GROUP, NATIONAL, read_bulletin, read_export
from build_estados_inpc_bie import (
    SERIE_NACIONAL, SERIES_ESTATALES, _ym_shift, build_inpc_bie, fecha_publicacion, periodo_nacional,
)

WEB = 'https://www.inegi.org.mx/app/indicesdepreciosv2/'
EXPORT = WEB+'Exportacion.aspx?INPtipoExporta=CSV'
MAX_CSV = 2 * 1024 * 1024
MAX_PDF = 20 * 1024 * 1024
INEGI_NAMES = {'05': 'Coahuila de Zaragoza', '15': 'México'}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _read(url, media_type, size, payload=None, referer=None):
    headers = {'Accept': media_type, 'User-Agent': 'Mozilla/5.0'}
    if referer:
        headers['Referer'] = referer
    req = Request(url, data=payload, headers=headers)
    with build_opener(NoRedirect()).open(req, timeout=20) as resp:
        if resp.status != 200 or resp.headers.get_content_type() != media_type:
            raise ValueError('La respuesta de INEGI no tiene el tipo esperado')
        raw = resp.read(size+1)
        if not 0 < len(raw) <= size:
            raise ValueError('La descarga de INEGI está vacía o supera el límite')
        return raw


def _download_csv(group, year, transport):
    selection = SERIES_ESTATALES.values() if group == GROUP else [SERIE_NACIONAL]
    payload = urlencode(
        dict(idEstructura=group, _formato='CSV', _anioI=year-1, _anioF=year, _meta='1',
             _tipo='BIE', _info='Índices', _orient='vertical', esquema='', cvEstructura=group,
             pf='', cuadro=group, _series='c|'+','.join(selection)+',')
    ).encode('ascii')
    return transport(EXPORT, 'text/csv', MAX_CSV, payload, BASE+group)


def _targets(catalog):
    entities = catalog['entidades']
    if len(entities) != 32 or {e['clave'] for e in entities} != set(SERIES_ESTATALES):
        raise ValueError('El catálogo no tiene las 32 entidades esperadas')
    return {e['clave']: {'nombre': INEGI_NAMES.get(e['clave'], e['nombre']),
                         'url': BASE+GROUP+'0'+e['clave']+'0'} for e in entities}


def matches_verified_export(edition, indicadores):
    """Reuse a verified identical edition; raw INEGI CSV metadata has changing download timestamps."""
    if edition is None:
        return False
    try:
        ym, nivel, mensual, anual = periodo_nacional(indicadores)
        published, url = fecha_publicacion(indicadores, ym)
        meta = edition['indicadores'][0]
        bulletin = meta['boletin_mensual']
        national = edition['nacional']['INPC']
        entities = edition['entidades']
        state_series = {e['clave']: e['ind']['INPC']['serie'] for e in entities}
        digests = [bulletin.get('sha256'), national.get('sha256_csv'),
                   *(e['ind']['INPC'].get('sha256_csv') for e in entities)]
        return (
            meta['periodo'] == ym and bulletin['url'] == url
            and bulletin['publicado_en'] == published.isoformat() and (len(entities) == 32)
            and state_series == SERIES_ESTATALES and national['serie'] == SERIE_NACIONAL
            and all(re.fullmatch(r'[a-f0-9]{64}', value or '') for value in digests)
            and tuple(Decimal(str(national[k])) for k in ('nivel_indice','variacion_mensual','valor'))
            == (nivel,mensual,anual)
        )
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError):
        return False


def build_inpc_export(catalog, indicadores, now, previo_periodo=None, transport=_read):
    ym, nivel, mensual, anual = periodo_nacional(indicadores)
    if previo_periodo and previo_periodo > ym:
        raise ValueError('El periodo INPC estatal retrocede')
    published, url = fecha_publicacion(indicadores, ym)
    if now.utcoffset() is None or published > now.astimezone(ZoneInfo("America/Mexico_City")).date():
        raise ValueError('Fecha oficial INPC futura o sin zona horaria')
    reference = date.fromisoformat(ym+'-01')
    targets = _targets(catalog)
    with ThreadPoolExecutor(max_workers=3) as pool:
        states = pool.submit(_download_csv, GROUP, reference.year, transport)
        national = pool.submit(_download_csv, NATIONAL, reference.year, transport)
        document = pool.submit(transport, url, 'application/pdf', MAX_PDF)
        state_csv, national_csv, pdf = states.result(), national.result(), document.result()
    with TemporaryDirectory(prefix='inpc-mensual-') as temp:
        root = Path(temp)
        (root/'states.csv').write_bytes(state_csv)
        (root/'national.csv').write_bytes(national_csv)
        (root/'boletin-inpc-mensual.pdf').write_bytes(pdf)
        (root/'boletin-inpc-mensual.json').write_text(dumps({'url':url,'sha256':sha256(pdf).hexdigest()}))
        rows = read_export(root/'states.csv', targets, ym)
        rows.update(read_export(root/'national.csv', {'00':{'nombre':'Nacional','url':BASE+NATIONAL}}, ym))
        expected = {'00':SERIE_NACIONAL, **SERIES_ESTATALES}
        if {code: row['serie'] for code,row in rows.items()} != expected:
            raise ValueError('La descarga no trae exactamente las 32 series oficiales y el total nacional')
        bulletin, figures = read_bulletin(root, reference, published)
    if figures != (nivel, mensual, anual):
        raise ValueError('Las cifras nacionales del boletín INPC no coinciden con la ficha del corte')
    by_series = {row['serie']:row for row in rows.values()}
    dates = (ym,_ym_shift(ym,-1),_ym_shift(ym,-12))

    def observations(series):
        row=by_series[series]
        return [{'ym':month,'value':Decimal(row[key])}
                for month,key in zip(dates, ('indice','indice_mes_previo','indice_anio_previo'))]

    edition=build_inpc_bie(catalog, indicadores, observations, now, previo_periodo)
    for entity in edition['entidades']:
        evidence = rows[entity['clave']]
        entity['ind']['INPC'].update(url=evidence['url'], sha256_csv=evidence['sha256_csv'])
    edition['nacional']['INPC'].update(url=rows['00']['url'], sha256_csv=rows['00']['sha256_csv'])
    bulletin['cotejo']='Nivel y tasas nacionales iguales en el CSV, el boletín mensual y la ficha del sitio.'
    edition['indicadores'][0]['boletin_mensual']=bulletin
    return edition
