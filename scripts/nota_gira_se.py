"""Genera un borrador local para revisión, fuera del sitio y sin insumos internos."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
VERDE, GUINDA = "1E5B4F", "811D41"


def generar(clave, destino):
    destino = destino.resolve()
    if destino == ROOT or ROOT in destino.parents:
        raise ValueError("Selecciona una carpeta de trabajo externa al repositorio")
    data = json.loads((ROOT/"data/estados.json").read_bytes())
    entity = next((e for e in data["entidades"] if e["clave"] == clave), None)
    if entity is None or data["estado"] != "oficial":
        raise ValueError("Entidad o edición sin validar")
    doc = Document(ROOT/"data/source/notas_machote/_PLANTILLA_NOTAS_VISUAL.docx")
    body = doc._element.body
    for node in list(body):
        if node.tag != qn("w:sectPr"):
            body.remove(node)

    def line(text, size=10, color="252525", cell=None):
        p = cell.paragraphs[0] if cell is not None else doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4 if cell is not None else 7)
        p.paragraph_format.line_spacing = 1.08
        r = p.add_run(text)
        r.font.name, r.font.size = "Noto Sans", Pt(size)
        r.font.color.rgb = RGBColor.from_string(color)
        r.bold = color in (GUINDA, VERDE)

    def value(x, fmt):
        if x is None:
            return "n.d."
        return f"{x:,.0f}" if fmt == "num" else f"{x:,.2f}" + ("%" if fmt == "pct" else "")

    for page, (title, keys) in enumerate([
        ("Actividad, comercio e inversión", ("ITAEE", "PIB", "ETEF", "IED")),
        ("Empleo, precios y remesas", ("IMSS", "ENOE", "MEITEF", "INPC", "REMESAS"))
    ]):
        if page:
            doc.add_page_break()
        line("BORRADOR DE GIRA   /   REVISIÓN INTERNA     ·     "+data["actualizado"][:10], 8, GUINDA)
        line(entity["nombre"], 16, VERDE)
        line(title, 12, GUINDA)
        rows = []
        for key in keys:
            meta = next(m for m in data["indicadores"] if m["clave"] == key)
            local = entity["ind"].get(key, {}).get("valor")
            national = data["nacional"].get(key, {}).get("valor")
            if local is not None:
                rows.append((meta, local, national))
        table = doc.add_table(rows=0, cols=4)
        table.autofit = False
        for col, width in zip(table.columns, (1.42, 1.20, 1.59, 1.79)):
            col.width = Inches(width)
        for cell, text in zip(table.add_row().cells, ("Indicador", "Periodo", "Entidad", "Nacional")):
            line(text, 8, VERDE, cell)
        for m, x, y in rows:
            unit = {"pct":"%", "mdp":"mdp", "mdd":"mdd", "num":"puestos"}[m["formato"]]
            for cell, text in zip(table.add_row().cells, (m["clave"]+" · "+unit, m["periodo"],
                                                          value(x,m["formato"]), value(y,m["formato"]))):
                line(text, 8, cell=cell)
        line("Lectura para la reunión", 11, VERDE)
        for m, x, y in rows:
            if y is None or m["formato"] != "pct":
                continue
            delta = x-y
            gap = "coincidió con el dato nacional" if abs(delta)<0.005 else (
                f'se situó {abs(delta):.2f} puntos porcentuales por {"encima" if delta>0 else "debajo"} del dato nacional')
            line(f'{m["nombre"]} ({m["periodo"]}) · El indicador estatal fue de {x:.2f}% y {gap}.')
        if not page:
            line("La IED se presenta en su corte original acumulado. Las revisiones posteriores y los anuncios de inversión quedan fuera de esta comparación.", 9)
        line("Definiciones y fuentes", 10, VERDE)
        for m, _, _ in rows:
            line(f'{m["clave"]} · {m["medida"]}. Fuente · {m["fuente"]}'.replace("..", "."), 8)
        line("mdp · millones de pesos     mdd · millones de dólares     n.d. · sin dato", 8)
    destino.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        word = work/f"SE_Gira_{clave}_{data['actualizado'][:10]}.docx"
        doc.save(word)
        subprocess.run(["soffice", "-env:UserInstallation="+(work/"profile").as_uri(), "--headless",
                        "--convert-to","pdf","--outdir",tmp,str(word)], check=True, timeout=90)
        pdf = word.with_suffix(".pdf")
        pages = subprocess.check_output(["pdftotext", str(pdf), "-"]).decode().split("\f")
        if len(pages) != 3 or not all(title in p for title, p in zip(("Actividad, comercio", "Empleo, precios"), pages)):
            raise ValueError("Revisar paginación")
        for path in (word, pdf):
            (destino/path.name).write_bytes(path.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--entidad", required=True)
    parser.add_argument("--salida", type=Path, required=True)
    args = parser.parse_args()
    generar(args.entidad, args.salida)
