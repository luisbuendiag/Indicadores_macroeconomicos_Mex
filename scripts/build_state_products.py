"""Genera los productos estatales desde la misma edición que consume el mapa."""
import hashlib
import io
import json
import tempfile
import zipfile
from pathlib import Path

from matplotlib import font_manager, rc_context
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from openpyxl import Workbook
from openpyxl.drawing.image import Image as SheetImage
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GREEN = "10312B"
UNITS = {"pct": "%", "mdp": "mdp de 2018", "mdd": "mdd", "num": "puestos"}


def spreadsheet(path, entity, indicators, logo):
    book = Workbook()
    sheet = book.active
    sheet.title = "Indicadores"
    banner = SheetImage(io.BytesIO(logo))
    banner.width, banner.height = 410, 80
    sheet.add_image(banner, "A1")
    sheet.row_dimensions[1].height = 62
    sheet.append([None])
    sheet.append([entity["nombre"]])
    sheet.append(["Indicador", "Periodo", "Valor", "Unidad", "Medida", "Fuente", "Enlace oficial"])
    history = book.create_sheet("Series disponibles")
    history.append(["Indicador", "Periodo", "Valor", "Unidad"])
    for ind in indicators:
        record = entity["ind"].get(ind["clave"], {})
        unit = UNITS[ind["formato"]]
        sheet.append([ind["nombre"], ind["periodo"], record.get("valor"), unit,
                      ind["medida"], ind["fuente"], ind.get("url_fuente")])
        series = record.get("serie", [])
        for period, value in series if isinstance(series, list) else []:
            history.append([ind["nombre"], period, value, unit])
    layouts = [(sheet, 3, [38, 17, 20, 20, 76, 80, 90]), (history, 1, [38, 17, 20, 20])]
    prices = entity["ind"].get("INPC")
    if prices:
        meta = next(i for i in indicators if i["clave"] == "INPC")
        ws = book.create_sheet("Precios")
        ws.append(["Periodo", "Índice", "Variación mensual (%)", "Variación anual (%)", "Base", "Serie INEGI", "Fuente"])
        ws.append([meta["periodo"], prices["nivel_indice"], prices["variacion_mensual"], prices["valor"],
                   meta["base_indice"], prices["serie"], prices["url"]])
        layouts.append((ws, 1, [18, 16, 25, 23, 28, 19, 85]))
    for ws, header, widths in layouts:
        ws.freeze_panes = f"C{header + 1}"
        ws.auto_filter.ref = f"A{header}:{get_column_letter(len(widths))}{ws.max_row}"
        for col, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(col)].width = width
        for row in ws.iter_rows():
            for cell in row:
                heading = cell.row == header
                cell.font = Font(name="Noto Sans", size=10, bold=heading, color="FFFFFF" if heading else GREEN)
                if heading:
                    cell.fill = PatternFill("solid", fgColor=GREEN)
    book.save(path)


def visual(path, entity, indicators, logo, flyer):
    fig = Figure(figsize=(8, 10))
    header = fig.add_axes([.055, .835, .89, .155])
    header.imshow(logo)
    header.axis("off")
    def label(x, y, value, size, **kw):
        fig.text(x, y, value, fontsize=size, color=kw.pop("color", "#10312B"), **kw)
    label(.075, .815, "PANORAMA ESTATAL", 12, color="#716039")
    label(.075, .756, entity["nombre"], 31, weight="bold")
    chosen = [i for i in indicators if i["clave"] in {"ETEF", "IED", "IMSS"}] if flyer else indicators
    for index, ind in enumerate(chosen):
        y = .665 - index * (.165 if flyer else min(.080, .56 / len(chosen)))
        value = entity["ind"].get(ind["clave"], {}).get("valor")
        digits = 0 if ind["formato"] in {"num", "mdp"} else 2 if ind["clave"] == "INPC" else 1
        amount = "Sin dato" if value is None else f"{value:,.{digits}f} {UNITS[ind['formato']]}"
        name = {"ITAEE": "Actividad económica · variación anual real", "ENOE": "Tasa de desocupación"}.get(ind["clave"], ind["nombre"])
        label(.075, y, name, 15 if flyer else 12, weight="bold")
        label(.075, y-.026, ind["periodo"], 10, color="#545454")
        label(.925, y-(.067 if flyer else .013), amount, 24 if flyer else 15, ha="right")
        fig.add_artist(Line2D([.075,.925],[y-(.09 if flyer else .047)]*2,
                       transform=fig.transFigure, color="#CED8D2", linewidth=.7))
    label(.075, .073, "Fuentes: INEGI, Secretaría de Economía e IMSS." if flyer else
          "Fuentes: INEGI, Secretaría de Economía, IMSS y Banco de México.", 9)
    label(.075, .048, "mdd: millones de dólares. Cada indicador presenta su propio periodo.", 9)
    fig.savefig(path, dpi=135, metadata={"CreationDate": None} if not flyer else None)


def build(root=ROOT):
    snapshot = root / "data/estados.json"
    data = json.loads(snapshot.read_text())
    if data.get("estado") != "oficial" or sorted(e["clave"] for e in data["entidades"]) != [f"{i:02}" for i in range(1, 33)]:
        raise ValueError("Se requiere una edición oficial con las 32 entidades")
    with zipfile.ZipFile(root / "data/source/notas_machote/_PLANTILLA_MAESTRA.docx") as template:
        logo = template.read("word/media/image1.jpg")
    font = root / "assets/fonts/NotoSans.ttf"
    font_manager.fontManager.addfont(font)
    dependencies = hashlib.sha256(Path(__file__).read_bytes() + logo + font.read_bytes()).hexdigest()
    products = {}
    dest = root / "downloads/estados"
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp, rc_context({"font.family": "Noto Sans", "pdf.fonttype": 42}):
        stage = Path(tmp)
        for e in data["entidades"]:
            key = e["clave"]
            signature = hashlib.sha256(json.dumps([dependencies, e, data["indicadores"]], sort_keys=True).encode()).hexdigest()
            names = {ext: f"downloads/estados/ficha_{key}.{ext}" for ext in ("pdf", "xlsx", "png")}
            prior = data.get("descargas", {}).get(key, {})
            if prior.get("firma") != signature or not all((root / n).is_file() for n in names.values()):
                spreadsheet(stage / f"ficha_{key}.xlsx", e, data["indicadores"], logo)
                for ext in ("pdf", "png"):
                    visual(stage / f"ficha_{key}.{ext}", e, data["indicadores"], Image.open(io.BytesIO(logo)), ext == "png")
            products[key] = {**names, "firma": signature}
        for file in stage.iterdir():
            file.replace(dest / file.name)
    if data.get("descargas") != products:
        data["descargas"] = products
        tmp = snapshot.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
        tmp.replace(snapshot)


if __name__ == "__main__":
    build()
