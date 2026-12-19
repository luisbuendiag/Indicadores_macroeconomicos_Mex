"""Derivados desechables de Pages. No alteran las bases ni el recibo."""
import gzip
import hashlib
import json
from pathlib import Path


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def daily_snapshot(root, indicators):
    """Publicar solo datos del mismo recibo. No altera la edición fuente."""
    data = root / "data"
    receipt = json.loads((data / "release_receipt.json").read_bytes())
    hashes = receipt["sha256"]
    def verified(name):
        raw = (data / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != hashes.get("data/" + name):
            raise ValueError("El recibo no corresponde a " + name)
        return raw
    verified("indicadores.json")
    calendar = json.loads(verified("calendario.json"))
    revisions = json.loads(verified("revisiones.json"))
    day = calendar["as_of"]
    events = [e for e in calendar["events"] if e.get("publication_date") == day]
    keys = {e["indicator"] for e in events if e.get("indicator")}
    subset = {k: {} for k in revisions.get("ultimas", {}) if k in indicators}
    for key, ind in indicators.items():
        if key not in keys:
            continue
        item = {k: ind.get(k) for k in (
            "fecha_ultima_observacion", "fecha_publicacion_oficial",
            "periodo_referencia_oficial", "estado", "url_boletin_oficial",
            "url_nota_individual", "url_fuente_oficial", "numero_boletin")}
        kpi = (ind.get("metrics") or {}).get("kpi") or {}
        item["metrics"] = {"kpi": {k: kpi.get(k) for k in ("ultimoRaw", "ultimoFmt", "ultimoP")}}
        note = ind.get("nota") or {}
        path = note.get("path")
        if path and path in hashes and path.startswith(f"downloads/indicadores/{key}/nota/"):
            item["nota"] = {**note, "sha256": hashes[path]}
        subset[key] = item
    changes = {k: {"edicion": v.get("edicion"), "n": v.get("n")}
               for k, v in revisions.get("ultimas", {}).items()}
    return {"day": day, "edition": receipt["generated_at"], "data": {"indicators": subset},
            "calendario": {"events": events}, "revisiones": {"ultimas": changes}}


def build(root):
    data = root / 'data'
    world = root / 'downloads/mundial'
    source = json.loads((data / 'indicadores.json').read_bytes())
    manifest = json.loads((data / 'manifest.json').read_bytes())
    indicators = source['indicators']
    assert set(indicators) == {x['clave'] for x in manifest['indicadores']}
    for ind in indicators.values():
        ind['observations'] = ind.get('observations', [])[-72:]
        for key in ('observations_original', 'history', 'historico', 'observations_revised', 'imcp_history', 'estimaciones_previas', 'tasas_derivadas_cr376', 'remuneraciones_previas'):
            ind.pop(key, None)
    source['manifest_date'] = manifest['generated_at']
    (data / 'portada.json').write_bytes(compact(source))

    if (data / "release_receipt.json").exists():
        try:
            snapshot = daily_snapshot(root, indicators)
        except (KeyError, ValueError, OSError) as error:
            print(f"Aviso de publicaciones: {error}")
        else:
            (data / "publicaciones_se.json").write_bytes(compact(snapshot))

    raw = (world / 'historial.json.gz').read_bytes()
    edition = json.loads((world / 'edicion.json').read_bytes())
    digest = hashlib.sha256(raw).hexdigest()
    if digest != edition['archivos']['historial.json.gz']:
        raise ValueError('Histórico de otra edición')
    trade = json.loads(gzip.decompress(raw))
    months = sorted(trade['total_mexico'])[-36:]
    for series in [trade['total_mexico'], *(x['mensual'] for x in trade['paises'].values())]:
        for month in set(series).difference(months):
            del series[month]
    trade['origen'] = digest
    (data / 'socios.json').write_bytes(compact(trade))


if __name__ == '__main__':
    build(Path(__file__).resolve().parents[1])
