"""Genera copias con nombre público solo en el área de preparación de Pages."""
import hashlib
import json
import re
import shutil
import unicodedata
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

MONTHS = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def period(label):
    label = (label or "").strip().lower()
    if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", label):
        date.fromisoformat(label + "-01" if len(label) == 7 else label)
        return label
    match = re.fullmatch(r"([1-4])t-(\d{2})(?: [pr])?", label)
    if match:
        return f"20{match[2]}-T{match[1]}"
    match = re.fullmatch(r"(?:semana al (\d{1,2}) )?([a-z]{3}) (\d{2})", label)
    if match and match[2] in MONTHS:
        month = f"20{match[3]}-{MONTHS.index(match[2])+1:02}"
        return month if not match[1] else date.fromisoformat(f"{month}-{int(match[1]):02}").isoformat()
    return ""


def version(path, *, full=False):
    # Excluir las fechas de Office y los metadatos del contenedor ZIP.
    if path.suffix not in (".xlsx", ".docx"):
        return hashlib.sha256(path.read_bytes()).hexdigest()[:8]
    digest = hashlib.sha256()
    with zipfile.ZipFile(path) as book:
        for name in sorted(book.namelist()):
            data = book.read(name)
            if name == "docProps/core.xml":
                root = ET.fromstring(data)
                for item in root:
                    if item.tag.split("}")[-1] in ("created", "modified"):
                        item.text = ""
                data = ET.tostring(root)
            digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest() if full else digest.hexdigest()[:8]


def products(root):
    def read(file):
        return json.loads((root / file).read_bytes())

    yield "downloads/Indicadores_Macroeconomicos_Mexico_Actualizado.xlsx", "General", ""
    for key, ind in read("data/indicadores.json")["indicators"].items():
        current = period(ind.get("last_observation"))
        yield f"data/csv/{key}.csv", key, current
        yield f"downloads/indicadores/{key}/{key}_datos.xlsx", key, current
        note = ind.get("nota") or {}
        if note.get("status") == "vigente":
            yield f"downloads/indicadores/{key}/nota/{key}_nota.docx", key, period(note.get("periodo"))
    for entry in read("data/estados.json")["entidades"]:
        name = unicodedata.normalize("NFKD", entry["nombre"]).encode("ascii", "ignore").decode()
        tag = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")
        for ext in ("xlsx", "pdf", "png"):
            yield f"downloads/estados/ficha_{entry['clave']}.{ext}", tag, ""
    world = read("downloads/mundial/edicion.json")
    end = period(world["periodo"])
    yield "downloads/mundial/base_mundial.xlsx", "Mundial", end
    for path in world["archivos"]:
        if re.fullmatch(r"[A-Z]{3}/(base[.]xlsx|ficha[.]pdf|tarjeta[.]png)", path):
            yield "downloads/mundial/" + path, path[:3], end
    for key, source, stem in (("ENCO", "data/enco_se.json", "enco/ICC"),
                              ("RAIAVL", "downloads/raiavl/edicion.json", "raiavl/RAIAVL")):
        if (root / source).is_file():
            for ext in ("csv", "pdf", "xlsx"):
                yield f"downloads/{stem}.{ext}", key, period(read(source)["periodo"])


def build(root):
    root = root.resolve()
    dest = root / "downloads/SE"
    dest.mkdir(exist_ok=True)
    used = set()
    catalog = {}
    for key, tag, stamp in products(root):
        path = root / key
        if not path.is_file():
            continue
        if path.resolve() != path or not re.fullmatch(r"[A-Za-z0-9_]+", tag):
            raise ValueError(key)
        name = "_".join(filter(None, ("SE", tag, stamp, version(path)))) + path.suffix
        if name.casefold() in used:
            raise ValueError(f"Nombre repetido {name}")
        used.add(name.casefold())
        shutil.copyfile(path, dest / name)
        catalog[key] = name
    (dest / "catalogo.json").write_text(json.dumps(catalog, sort_keys=True), encoding="utf-8")
    return catalog


if __name__ == "__main__":
    print(len(build(Path(__file__).resolve().parents[1])), "descargas SE")
