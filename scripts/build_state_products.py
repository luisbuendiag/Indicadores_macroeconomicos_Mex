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
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image as SheetImage
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GREEN = "10312B"
UNITS = {"pct": "%", "mdp": "mdp de 2018", "mdd": "mdd", "num": "puestos"}


def spreadsheet_rows(entity, indicators):
    summary, history, prices = [], [], []
    for indicator in indicators:
        key = indicator["clave"]
        record = entity["ind"].get(key, {})
        name, period = indicator["nombre"], indicator["periodo"]
        unit = UNITS[indicator["formato"]]
        summary.append([name, period, record.get("valor"), unit, indicator["medida"],
                        indicator["fuente"], indicator.get("url_fuente")])
        series = record.get("serie")
        if isinstance(series, list):
            history.extend([name, date, value, unit] for date, value in series)
        if key == "INPC" and record:
            prices = [period, record["nivel_indice"], record["variacion_mensual"], record["valor"],
                      indicator["base_indice"], record["serie"], record["url"]]
    return summary, history, prices


def spreadsheet(path, name, rows, logo, panel, entity, national, etef=None):
    summary, series_rows, price_row = rows
    book = Workbook()
    sheet = book.active
    sheet.title = "Indicadores"
    banner = SheetImage(io.BytesIO(logo))
    banner.width, banner.height = 410, 80
    sheet.add_image(banner, "A1")
    sheet.row_dimensions[1].height = 62
    sheet.append([None])
    sheet.append([name])
    sheet.append(["Indicador", "Periodo", "Valor", "Unidad", "Medida", "Fuente", "Enlace oficial"])
    history = book.create_sheet("Series disponibles")
    history.append(["Indicador", "Periodo", "Valor", "Unidad"])
    for row in summary:
        sheet.append(row)
    for row in series_rows:
        history.append(row)
        if etef and etef.get("aviso") and row[0] == etef["nombre"]:
            note = Comment(etef["aviso"], "Secretaría de Economía")
            note.width, note.height = 270, 84
            history.cell(history.max_row, 3).comment = note
    layouts = [(sheet, 3, [38, 17, 20, 20, 76, 80, 90]), (history, 1, [38, 17, 20, 20])]
    if price_row:
        ws = book.create_sheet("Precios")
        ws.append(["Periodo", "Índice", "Variación mensual (%)", "Variación anual (%)", "Base", "Serie INEGI", "Fuente"])
        ws.append(price_row)
        layouts.append((ws, 1, [18, 16, 25, 23, 28, 19, 85]))
    if panel:
        from estados_inegi_panel import hojas_excel
        compare = book.create_sheet("Comparativo")
        compare.append(["Indicador", "Periodo", "Entidad", "México", "Unidad", "Lugar estatal"])
        for (key, mx), row in zip(national.items(), summary, strict=True):
            compare.append([row[0], row[1], row[2], mx, row[3], entity["ind"][key].get("lugar")])
        layouts.append((compare, 1, [40, 18, 22, 22, 22, 20]))
        hojas_excel(book, panel, entity, lambda ws, widths: layouts.append((ws, 1, widths)))
    for ws, header, widths in layouts:
        ws.freeze_panes = ws.freeze_panes or f"C{header + 1}"
        ws.auto_filter.ref = f"A{header}:{get_column_letter(ws.max_column)}{ws.max_row}"
        for col, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(col)].width = width
        for row in ws.iter_rows():
            for cell in row:
                heading = cell.row == header
                cell.font = Font(name="Noto Sans", size=10, bold=heading, color="FFFFFF" if heading else GREEN)
                if heading:
                    cell.fill = PatternFill("solid", fgColor=GREEN)
    book.save(path)


def visual_rows(entity, indicators, flyer):
    chosen = [i for i in indicators if i["clave"] in {"ETEF", "IED", "IMSS"}] if flyer else indicators
    for ind in chosen:
        value = entity["ind"].get(ind["clave"], {}).get("valor")
        digits = 0 if ind["formato"] in {"num", "mdp"} else 2 if ind["clave"] == "INPC" else 1
        amount = "Sin dato" if value is None else f"{value:,.{digits}f} {UNITS[ind['formato']]}"
        name = {"ITAEE": "Actividad económica · variación anual real", "ENOE": "Tasa de desocupación"}.get(ind["clave"], ind["nombre"])
        yield name, ind["periodo"], amount


def visual(path, entity, rows, logo, flyer, extra):
    fig = Figure(figsize=(8, 10))
    header = fig.add_axes([.055, .835, .89, .155])
    header.imshow(logo)
    header.axis("off")
    def label(x, y, value, size, **kw):
        fig.text(x, y, value, fontsize=size, color=kw.pop("color", "#10312B"), **kw)
    label(.075, .815, "PANORAMA ESTATAL", 12, color="#716039")
    label(.075, .756, entity["nombre"], 31, weight="bold")
    for index, (name, period, amount) in enumerate(rows):
        y = .665 - index * (.165 if flyer else min(.080, .56 / len(rows)))
        label(.075, y, name, 15 if flyer else 12, weight="bold")
        label(.075, y-.026, period, 10, color="#545454")
        label(.925, y-(.067 if flyer else .013), amount, 24 if flyer else 15, ha="right")
        fig.add_artist(Line2D([.075,.925],[y-(.09 if flyer else .047)]*2,
                       transform=fig.transFigure, color="#CED8D2", linewidth=.7))
    label(.075, .073, "Fuentes: INEGI, Secretaría de Economía e IMSS." if flyer else
          "Fuentes: INEGI, Secretaría de Economía, IMSS y Banco de México.", 9)
    label(.075, .048, "mdd: millones de dólares. Cada indicador presenta su propio periodo.", 9)
    if extra:
        from matplotlib.backends.backend_pdf import PdfPages
        from estados_inegi_panel import PROCEDIMIENTOS, porcentaje

        meta, mx, level = extra
        obs = entity["ind"]["MEITEF"]
        with PdfPages(path, metadata={"CreationDate": None}) as pdf:
            pdf.savefig(fig)
            fig = Figure(figsize=(8, 10))
            head = fig.add_axes([.055, .85, .89, .145])
            head.imshow(logo)
            head.axis("off")
            label(.075, .827, entity["nombre"], 19, weight="bold")
            label(.075, .787, f"Economía informal · {meta['periodo']}", 13, weight="bold")
            label(.075, .757, f"El VAB informal varió {obs['valor']:+.1f}% real anual frente a {mx:+.1f}% nacional. "
                  f"Lugar {obs['lugar']} de 32 por crecimiento.", 9)
            label(.075, .736, f"VAB de {level:,.1f} millones de pesos anualizados de 2018 y {obs['puestos']:,} puestos remunerados.", 9)
            def row(y, cells, bold=False):
                for j, (x, value) in enumerate(zip((.075, .755, .925), cells)):
                    label(x, y, value, 8.5, ha="right" if j else "left",
                          weight="bold" if bold else "normal", color="#10312B" if bold else "#30383A")
            row(.699, ["Sector SCIAN", "VAB (mdp de 2018)", "Puestos"], True)
            for j, (code, name, value, jobs) in enumerate(obs["sectores"]):
                row(.677-j*.019, [f"{code}  {name}", "—" if value is None else f"{value:,.1f}",
                                   "—" if jobs is None else f"{jobs:,}"])
            label(.075, .312, f"Contrataciones del gobierno estatal · {meta['ejercicio_contratos']}", 13, weight="bold")
            row(.281, ["Procedimiento", "Contratos (%)", "Monto en mdp (%)"], True)
            def share(values, idx, scale):
                v = values[idx]
                if v is None:
                    return "—"
                pct = porcentaje(v, values[0])
                number = f"{v:,}" if scale == 1 else f"{v/scale:,.1f}"
                return number + (f" ({pct:.1f}%)" if pct is not None else "")
            for j, name in enumerate(PROCEDIMIENTOS):
                row(.255-j*.023, [name, share(obs["contratos"]["contratos"], j, 1),
                                  share(obs["contratos"]["pesos"], j, 1e6)], j == 0)
            label(.075, .119, "Cada porcentaje usa su propio total. Los montos del CNGE se expresan en pesos corrientes.", 8)
            label(.075, .098, "Los puestos remunerados no equivalen al número de personas. El guion indica un dato no disponible.", 8)
            label(.075, .06, "Fuente INEGI · MEITEF" + (" (preliminar)" if meta["preliminar"] else "") +
                  f" y CNGE {meta['ejercicio_contratos']+1}.", 9)
            label(.925, .06, "2 / 2", 9, ha="right")
            pdf.savefig(fig)
        return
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
    meta = next((m for m in data["indicadores"] if m["clave"] == "MEITEF"), None)
    etef = next((m for m in data["indicadores"] if m["clave"] == "ETEF"), None)
    panel = None
    national = {}
    if meta:
        from estados_inegi_panel import edicion
        panel = json.loads((root / "data/source/n039/panel.json").read_text())
        source = edicion(panel)
        if (source["indicadores"][0] != meta or source["nacional"]["MEITEF"] != data["nacional"]["MEITEF"]
                or {e["clave"]: e["ind"]["MEITEF"] for e in source["entidades"]} !=
                   {e["clave"]: e["ind"]["MEITEF"] for e in data["entidades"]}):
            raise ValueError("La ficha estatal no coincide con el panel de INEGI")
        national = {m["clave"]: data["nacional"][m["clave"]]["valor"] for m in data["indicadores"]}
        dependencies += hashlib.sha256(Path(__file__).with_name("estados_inegi_panel.py").read_bytes()).hexdigest()
    products = {}
    dest = root / "downloads/estados"
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp, rc_context({"font.family": "Noto Sans", "pdf.fonttype": 42}):
        stage = Path(tmp)
        for e in data["entidades"]:
            key = e["clave"]
            prior = data.get("descargas", {}).get(key, {})
            names = {ext: f"downloads/estados/ficha_{key}.{ext}" for ext in ("pdf", "xlsx", "png")}
            signatures, hashes = {}, {}
            for ext, name in names.items():
                if ext == "xlsx":
                    rows = spreadsheet_rows(e, data["indicadores"])
                    inputs = [e["nombre"], rows, etef.get("aviso") if etef else None]
                else:
                    rows = list(visual_rows(e, data["indicadores"], ext == "png"))
                    inputs = [e["nombre"], rows]
                extra = None
                if panel and ext != "png":
                    level = panel["trimestral"]["entidades"][key]["totales"]["vab_real_ei"][-1]
                    extra = (meta, national["MEITEF"], level)
                    inputs.extend([extra, e["ind"]["MEITEF"]])
                    if ext == "xlsx":
                        inputs.extend([national, [e["ind"][k].get("lugar") for k in national],
                                       panel["fuentes"], panel["fecha_consulta"]])
                signatures[ext] = hashlib.sha256(json.dumps(
                    [dependencies, ext, inputs], sort_keys=True).encode()).hexdigest()
                path = root / name
                if prior.get("firmas", {}).get(ext) == signatures[ext] and path.is_file():
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    if digest == prior.get("sha256", {}).get(ext):
                        hashes[ext] = digest
                        continue
                output = stage / path.name
                if ext == "xlsx":
                    spreadsheet(output, e["nombre"], rows, logo, panel, e, national, etef)
                else:
                    with Image.open(io.BytesIO(logo)) as header:
                        visual(output, e, rows, header, ext == "png", extra)
                hashes[ext] = hashlib.sha256(output.read_bytes()).hexdigest()
            products[key] = {**names, "firmas": signatures, "sha256": hashes}
        for file in stage.iterdir():
            file.replace(dest / file.name)
    if data.get("descargas") != products:
        data["descargas"] = products
        tmp = snapshot.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
        tmp.replace(snapshot)


if __name__ == "__main__":
    build()
