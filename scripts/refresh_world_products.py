"""Prepara y sustituye la edición mundial después de verificar ambas fuentes oficiales."""
import hashlib
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from build_world_products import build
from sources.base import http_get_bytes
from verify_world_sources import verify


def official_url(code):
    zone = ZoneInfo("America/Mexico_City")
    now = datetime.now(zone)
    query = {"accion": "consultarCuadro", "idCuadro": code, "formatoXLS.x": 1,
             "fechaInicio": int(datetime(1993, 1, 1, tzinfo=zone).timestamp()*1000),
             "fechaFin": int(now.timestamp()*1000)}
    return "https://www.banxico.org.mx/SieInternet/consultarDirectorioInternetAction.do?" + urlencode(query)


def refresh(root):
    target = root/"downloads/mundial"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        work = Path(tmp)
        sources = {"snapshot": "https://macromexico.com/data/mundial.json",
                   "catalog": "https://macromexico.com/config/mundial_paises.json",
                   "CE85": official_url("CE85"), "CE86": official_url("CE86")}
        for key, url in sources.items():
            (work/key).write_bytes(http_get_bytes(url, timeout=60))
        snapshot, catalog = work/"snapshot", work/"catalog"
        period = json.loads(snapshot.read_text())["comercio"]["periodo_ultimo"]
        date.fromisoformat(period+"-01")
        files = [snapshot, catalog, Path(__file__), root/"scripts/build_world_products.py",
                 root/"scripts/build_world_workbook.py", root/"scripts/verify_world_sources.py",
                 root/"scripts/world_partner.py", root/"data/mundial_ied.json", root/"assets/mundial/acuerdos.json",
                 root/"data/source/notas_machote/_PLANTILLA_MAESTRA.docx", root/"assets/fonts/NotoSans.ttf"]
        # La fecha de consulta del productor no modifica los productos si los datos son idénticos.
        # El libro maestro imprime la edición: regenerarla solo para una edición materialmente nueva.
        material = json.loads(snapshot.read_text())["comercio"].copy()
        material.pop("sha256_xlsx", None)  # Los XLSX oficiales incluyen la hora de consulta.
        digests = [hashlib.sha256(json.dumps(material, sort_keys=True).encode()).digest()]
        digests.extend(hashlib.sha256(p.read_bytes()).digest() for p in files[1:])
        signature = hashlib.sha256(b"".join(digests)).hexdigest()
        receipt = target/"edicion.json"
        prior = json.loads(receipt.read_text()) if receipt.exists() else {}
        if prior.get("periodo", "") > period:
            raise ValueError("El insumo compartido retrocedió de periodo")
        if prior.get("firma") == signature and isinstance(prior.get("archivos"), dict) and prior["archivos"] and all(
                (target/name).is_file() and hashlib.sha256((target/name).read_bytes()).hexdigest() == digest
                for name, digest in prior["archivos"].items()):
            verify(snapshot, work/"CE86", work/"CE85")
            print(f"Edición mundial de {period} corroborada con Banxico.")
            return
        staged = work/"nueva"
        count = build(snapshot, catalog, work/"CE86", work/"CE85", staged)
        manifest = {"periodo": period, "socios_con_ficha": count, "firma": signature,
                    "socios_con_excel": len(list(staged.glob("*/base.xlsx"))),
                    "archivos": {str(p.relative_to(staged)): hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in sorted(staged.rglob("*")) if p.is_file()}}
        (staged/"edicion.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
        backup = work/"anterior"
        if target.exists():
            os.replace(target, backup)
        try:
            os.replace(staged, target)
        except OSError:
            if backup.exists():
                os.replace(backup, target)
            raise


if __name__ == "__main__":
    refresh(Path(__file__).resolve().parents[1])
