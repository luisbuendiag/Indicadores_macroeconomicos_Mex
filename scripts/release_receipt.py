"""Genera la relación pública de huellas. Usar --verify para cotejar la edición local."""
import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

RECEIPT = "data/release_receipt.json"
REQUIRED = ("index.html", "assets/js/app.js", "data/indicadores.json", "data/update_health.json",
            "data/calendario.json", "data/estados.json", "downloads/mundial/edicion.json")
PUBLIC = ("data/notas_se.json", "downloads/historial-se/SE_*.pdf", "assets/js/*.js", "assets/js/*.mjs", "assets/css/*.css", "data/calendario.ics",
          "data/revisiones.json", "data/enco_se.json", "data/manifest.json",
          "downloads/Indicadores_Macroeconomicos_Mexico_Actualizado.xlsx",
          "downloads/estados/ficha_??.*", "downloads/indicadores/*/*.xlsx",
          "downloads/indicadores/*/nota/*.docx", "downloads/mundial/???/base.xlsx",
          "downloads/mundial/???/ficha.pdf", "downloads/mundial/???/tarjeta.png",
          "downloads/mundial/mapa.json", "downloads/mundial/ied.json", "downloads/mundial/index.html",
          "downloads/mundial/encabezado.jpg", "downloads/mundial/base_mundial.xlsx", "downloads/mundial/historial.json.gz")
RUN = re.compile(r"https://github\.com/luisbuendiag/Indicadores_macroeconomicos_Mex/actions/runs/[0-9]+")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(root):
    root = root.resolve()
    paths = {root / name for name in REQUIRED}
    for pattern in PUBLIC:
        paths.update(root.glob(pattern))
    files = {}
    for path in sorted(paths):
        name = path.relative_to(root).as_posix()
        if path.resolve() != path or not path.is_file():
            raise ValueError("Recurso público ausente o indirecto")
        if name.startswith("downloads/estados/") and not re.fullmatch(
                r"downloads/estados/ficha_(?:0[1-9]|[12][0-9]|3[0-2])\.(?:pdf|xlsx|png)", name):
            continue
        if name.startswith("downloads/indicadores/") and not re.fullmatch(
                r"downloads/indicadores/([A-Z0-9_]+)/(?:\1_datos\.xlsx|nota/\1_nota\.docx)", name):
            continue
        if name.startswith("downloads/mundial/") and len(path.relative_to(root).parts) == 4:
            if not re.fullmatch(r"[A-Z]{3}", path.parent.name):
                continue
        files[name] = digest(path)
    states = json.loads((root / "data/estados.json").read_text())
    for product in states.get("descargas", {}).values():
        for ext, expected in product.get("sha256", {}).items():
            if files.get(product.get(ext)) != expected:
                raise ValueError("Una descarga estatal no corresponde a la ficha")
    health = json.loads((root / "data/update_health.json").read_text())
    url = health["run_url"]
    if not RUN.fullmatch(url or ""):
        raise ValueError("Ejecución institucional no identificada")
    edition = json.loads((root / "data/indicadores.json").read_text())["meta"]["generated_at"]
    stamp = datetime.fromisoformat(edition)
    if stamp.utcoffset() is None:
        raise ValueError("Fecha de datos sin zona horaria")
    return {"version": 1, "run_url": url, "generated_at": stamp.isoformat(), "sha256": files}


def verify(root, expected):
    if build(root) != expected:
        raise ValueError("Cambió la ejecución, la fecha o el contenido de la edición")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    target = root / RECEIPT
    if not args.verify:
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(build(root), ensure_ascii=False, indent=2) + "\n")
        tmp.replace(target)
    expected = json.loads(target.read_text())
    verify(root, expected)
    print(f"Edición cotejada con {len(expected['sha256'])} huellas SHA-256")


if __name__ == "__main__":
    main()
