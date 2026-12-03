import csv
import io
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs

import pytest

import test_estados_inpc_bie as support
from build_estados import assemble_estados
from build_estados_inpc import BASE, GROUP, NATIONAL, TAIL, TITLE
from build_estados_inpc_bie import SERIE_NACIONAL, SERIES_ESTATALES
from build_estados_inpc_export import EXPORT, INEGI_NAMES, build_inpc_export, matches_verified_export
import build_estados_inpc_export as exporter
from refresh_estados import inpc_edition

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT/'config/estados.json').read_text(encoding='utf-8'))
ENTITIES = {e['clave']:INEGI_NAMES.get(e['clave'],e['nombre']) for e in CATALOG['entidades']}
PUBLISHED = support.indicadores()
NOW = support.NOW


def sample(codes, *, duplicate=False, quincenal=False, missing=False, disagree=False):
    names=['Nacional' if x=='00' else f'por entidad federativa, {x} {ENTITIES[x]}' for x in codes]
    ids=[SERIE_NACIONAL if x=='00' else SERIES_ESTATALES[x] for x in codes]
    if duplicate:
        ids[-1]=ids[-2]
    out=io.StringIO(newline='')
    table=csv.writer(out)
    table.writerow(['Instituto Nacional de Estadística y Geografía'])
    table.writerow(['Título',*(TITLE+x+TAIL for x in names)])
    table.writerow(['Periodicidad',*(['Quincenal' if quincenal else 'Mensual']*len(codes))])
    table.writerow(['Unidad',*(['Índice base segunda quincena de julio 2018 = 100']*len(codes))])
    table.writerow(['Fuente',*(['INEGI. Índices de precios.']*len(codes))])
    table.writerow(['Periodo disponible',*(['Oct 2025-Oct 2026']*len(codes))])
    table.writerow(['Fecha',*ids])
    if not missing:
        table.writerow(['Oct 2025',*(['141.708']*len(codes))])
    table.writerow(['Sep 2026',*(['146.075']*len(codes))])
    table.writerow(['Oct 2026',*(['147.126' if disagree else '147.026']*len(codes))])
    return out.getvalue().encode('cp1252')


@pytest.fixture
def transport(monkeypatch):
    calls=[]
    def bulletin(root, reference, published):
        assert (root/'boletin-inpc-mensual.pdf').read_bytes()==b'%PDF-test'
        assert reference.isoformat()=='2026-10-01' and published.isoformat()=='2026-11-09'
        return {'url':'https://www.inegi.org.mx/contenidos/saladeprensa/boletines/2026/inpc/inpc_2q2026_11.pdf',
                'sha256':'1'*64,'numero':'684/26','publicado_en':'2026-11-09'}, tuple(map(Decimal,('147.026','0.65','3.75')))
    monkeypatch.setattr(exporter,'read_bulletin',bulletin)
    def download(url, media, limit, body=None, referer=None, fault=None):
        calls.append((url, media))
        if media=='application/pdf':
            assert url.startswith('https://www.inegi.org.mx/') and body is None and referer is None
            return b'%PDF-test'
        assert media=='text/csv' and url==EXPORT and limit==exporter.MAX_CSV
        args=parse_qs(body.decode('ascii'))
        group,=args['idEstructura']
        assert referer==BASE+group
        assert args['_anioI']==['2025'] and args['_anioF']==['2026']
        assert group in {GROUP,NATIONAL}
        if group==NATIONAL:
            assert args['_series']==[f'c|{SERIE_NACIONAL},']
            return sample(['00'],disagree=fault=='disagree')
        assert args['_series']==['c|'+','.join(SERIES_ESTATALES.values())+',']
        return sample(list(SERIES_ESTATALES)[:-1] if fault=='partial' else list(SERIES_ESTATALES),
                      duplicate=fault=='duplicate', quincenal=fault=='quincenal', missing=fault=='missing')
    return download,calls


def test_snapshot_incluye_32_series_y_evidencia(transport):
    download,calls=transport
    e=build_inpc_export(CATALOG,PUBLISHED,NOW,transport=download)
    s=assemble_estados(CATALOG,[e])
    assert len(calls)==3 and s['nacional']['INPC']['valor']==3.75
    assert s['indicadores'][0]['boletin_mensual']['numero']=='684/26'
    assert len({r['ind']['INPC']['url'] for r in s['entidades']})==32
    assert matches_verified_export(e,PUBLISHED)


@pytest.mark.parametrize(('fault','reason'), [
    ('partial','32 series'),('duplicate','duplicados'),('quincenal','Periodicidad'),
    ('missing','comparables'),('disagree','no coincide con la ficha')
])
def test_no_se_admite_edición_inválida(transport,fault,reason):
    download,_=transport
    with pytest.raises(ValueError,match=reason):
        build_inpc_export(CATALOG,PUBLISHED,NOW,transport=lambda *args:download(*args,fault=fault))


def test_nacional_distinto_del_pdf(transport,monkeypatch):
    download,_=transport
    monkeypatch.setattr(exporter,'read_bulletin',lambda *args: ({},(Decimal('1'),Decimal(0),Decimal(0))))
    with pytest.raises(ValueError,match='las cifras nacionales|Las cifras nacionales'):
        build_inpc_export(CATALOG,PUBLISHED,NOW,transport=download)


def test_no_consulta_si_retrocede_o_es_futuro(transport):
    download,calls=transport
    with pytest.raises(ValueError,match='retrocede'):
        build_inpc_export(CATALOG,PUBLISHED,NOW,'2026-11',download)
    with pytest.raises(ValueError,match='futura'):
        build_inpc_export(CATALOG,PUBLISHED,datetime(2026,11,8,tzinfo=timezone.utc),transport=download)
    assert not calls


def test_entrada_reutiliza_publicada_y_conserva_si_falla(transport,tmp_path,monkeypatch):
    download,calls=transport
    e=build_inpc_export(CATALOG,PUBLISHED,NOW,transport=download)
    path=tmp_path/'estados.json'
    path.write_text(json.dumps(e))
    p=tmp_path/'indicadores.json'
    p.write_text(json.dumps(PUBLISHED))
    invocations=[]
    def unavailable(*args):
        invocations.append(True)
        raise OSError('fuente no disponible')
    monkeypatch.setattr(exporter,'build_inpc_export',unavailable)
    assert inpc_edition(CATALOG,tmp_path,NOW)==e
    assert not invocations and len(calls)==3
    corrected=support.indicadores(last=('Oct 26',[147.027,.65,3.75]))
    p.write_text(json.dumps(corrected))
    assert inpc_edition(CATALOG,tmp_path,NOW)==e
    assert len(invocations)==1 and json.loads(path.read_text())==e
    path.unlink()
    assert inpc_edition(CATALOG,tmp_path,NOW) is None
