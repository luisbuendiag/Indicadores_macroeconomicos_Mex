"""Construye la base bilateral de revisión desde un par local de archivos de una edición."""
import argparse
import io
import zipfile
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font
from openpyxl.drawing.image import Image as SheetImage
from openpyxl.utils import get_column_letter


def export_basis(pairs):
    months = [month for month, row in pairs.items() if row.get("X") is not None]
    if not months:
        return "Sin datos de exportación en el periodo."
    if max(months) < "2002-01":
        return "País comprador (hasta 2001)."
    if min(months) >= "2002-01":
        return "País de destino (desde 2002)."
    return "País comprador hasta 2001 y país de destino desde 2002."


def generate(snapshot, catalog, output):
    edition = json.loads(snapshot.read_text())
    data = edition["comercio"]
    names = json.loads(catalog.read_text())
    if data["fuente"] != {"X": "Banxico CE86", "M": "Banxico CE85"} or data["unidad"] != "miles de USD":
        raise ValueError("Revisar fuente y escala")
    months = sorted(data["total_mexico"])
    if months[-1] != data["periodo_ultimo"] or set(months) != set(data["diferencia_redondeo"]):
        raise ValueError("Periodos de control incompatibles")
    wb = Workbook(write_only=True)
    def sheet(title, headings, widths):
        ws = wb.create_sheet(title)
        ws.freeze_panes = "C2"
        for index, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(index)].width = width
        cells = [WriteOnlyCell(ws, value=h) for h in headings]
        for cell in cells:
            cell.font = Font(name="Noto Sans", bold=True, color="10312B")
        ws.append(cells)
        return ws
    info = sheet("Metodología", ["Concepto", "Detalle"], [34, 112])
    for row in [("Proyecto", "Panorama Mundial · Secretaría de Economía · base de revisión"),
                ("Edición del insumo", edition["edicion"]), ("Unidad", "Miles de dólares estadounidenses"),
                ("Exportaciones", "Banxico, SIE CE86. " + export_basis(data["total_mexico"])),
                ("Importaciones", "Banxico, SIE CE85. País de origen."),
                ("Cobertura", f"{months[0]} a {months[-1]}"),
                ("Lectura", "Celda vacía: sin observación. El cero se conserva cuando aparece en origen."),
                ("Reconciliación", "Total México menos países, territorios y residuales equivale a la diferencia de redondeo de origen.")]:
        info.append(row)
    sums = {m: {"X": 0, "M": 0} for m in months}
    for group, title, kind in [("paises", "Socios", "socio"), ("residuales", "Residuales", "residual")]:
        ws = sheet(title, ["Clave", "Nombre", "Serie CE86", "Serie CE85", "Mes", "Exportaciones", "Importaciones"], [22, 42, 20, 20, 16, 20, 20])
        if set(data[group]) != {k for k, v in names.items() if v["tipo"] == kind}:
            raise ValueError(f"Catálogo incompatible en {group}")
        for key, partner in data[group].items():
            meta = names[key]
            for month, pair in sorted(partner["mensual"].items()):
                for side in ("X", "M"):
                    value = pair.get(side)
                    if value is not None:
                        sums[month][side] += value
                ws.append([key, meta["nombre"], meta.get("CE86"), meta.get("CE85"), month, pair.get("X"), pair.get("M")])
    ws = sheet("Total México", ["Mes", "Exportaciones", "Importaciones", "Redondeo X", "Redondeo M"], [17, 20, 20, 18, 18])
    for month in months:
        total, diff = data["total_mexico"][month], data["diferencia_redondeo"][month]
        for side in ("X", "M"):
            if total[side] - sums[month][side] != diff[side]:
                raise ValueError(f"Diferencia en {month}, {side}")
        ws.append([month, total["X"], total["M"], diff["X"], diff["M"]])
    root = Path(__file__).resolve().parents[1]
    with zipfile.ZipFile(root / "data/source/notas_machote/_PLANTILLA_MAESTRA.docx") as template:
        banner = SheetImage(io.BytesIO(template.read("word/media/image1.jpg")))
    banner.width, banner.height = 410, 80
    info.add_image(banner, "A12")
    wb.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("snapshot", "catalog", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    generate(args.snapshot, args.catalog, args.output)
