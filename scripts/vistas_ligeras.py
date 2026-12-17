"""Derivados desechables de Pages. No alteran las bases ni el recibo."""
import gzip
import hashlib
import json
from pathlib import Path


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def build(root):
    data = root / 'data'
    world = root / 'downloads/mundial'
    source = json.loads((data / 'indicadores.json').read_bytes())
    manifest = json.loads((data / 'manifest.json').read_bytes())
    indicators = source['indicators']
    assert set(indicators) == {x['clave'] for x in manifest['indicadores']}
    for ind in indicators.values():
        ind['observations'] = ind.get('observations', [])[-72:]
        for key in ('observations_original', 'history', 'historico', 'observations_revised'):
            ind.pop(key, None)
    source['manifest_date'] = manifest['generated_at']
    (data / 'portada.json').write_bytes(compact(source))

    raw = (world / 'historial.json.gz').read_bytes()
    edition = json.loads((world / 'edicion.json').read_bytes())
    digest = hashlib.sha256(raw).hexdigest()
    if digest != edition['archivos']['historial.json.gz']:
        raise ValueError('Histórico de otra edición')
    trade = json.loads(gzip.decompress(raw))
    months = sorted(trade['total_mexico'])[-25:]
    for series in [trade['total_mexico'], *(x['mensual'] for x in trade['paises'].values())]:
        for month in set(series).difference(months):
            del series[month]
    trade['origen'] = digest
    (data / 'socios.json').write_bytes(compact(trade))


if __name__ == '__main__':
    build(Path(__file__).resolve().parents[1])
