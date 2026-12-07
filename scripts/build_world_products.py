"""Prepara un panorama institucional revisable fuera de producción, con sus descargas."""
import argparse
import gzip
import io
import json
import re
import textwrap
import datetime
import tempfile
import zipfile
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from pathlib import Path

from matplotlib import font_manager, rc_context
from matplotlib.figure import Figure
from matplotlib.backends.backend_pdf import PdfPages
from world_partner import country_book, investment_model, investment_page, totals
from PIL import Image

from build_world_workbook import generate
from verify_world_sources import verify

ROOT = Path(__file__).resolve().parents[1]
MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def period_label(period):
    year, month = period.split("-")
    return f"{MONTHS[int(month)-1]} de {year}"


def format_mdd(thousands):
    """Muestra el detalle en miles para los flujos inferiores a un millón."""
    millions = Decimal(str(thousands)) / 1000
    if 0 < abs(millions) < 1:
        return f"{millions:,.3f}"
    return f"{millions.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP):,.1f}"


def make_visual(folder, name, months, exports, imports, header, inv):
    fig = Figure(figsize=(8, 10))
    ax = fig.add_axes([.06, .82, .88, .16])
    ax.imshow(header)
    ax.axis("off")
    def label(x, y, text, size, **kw):
        fig.text(x, y, text, fontsize=size, color=kw.pop("color", "#10312B"), **kw)
    label(.08, .81, "PANORAMA MUNDIAL", 13, color="#735E32")
    label(.08, .755, "\n".join(textwrap.wrap(name, 33)), 23, weight="bold", va="top")
    label(.08, .637, f"Comercio de México · {period_label(months[0])} a {period_label(months[-1])}", 12)
    for y, caption, value in [(.545, "Exportaciones de México", sum(exports)),
                               (.465, "Importaciones de México", sum(imports)),
                               (.385, "Saldo comercial", sum(exports)-sum(imports))]:
        label(.08, y, caption, 14)
        label(.92, y, format_mdd(value), 21, weight="bold", ha="right")
    label(.08, .335, "Millones de dólares", 10)
    chart = fig.add_axes([.15, .135, .72, .145])
    chart.plot(range(12), [value / 1000 for value in exports], color="#155B4E", label="Exportaciones")
    chart.plot(range(12), [value / 1000 for value in imports], color="#9A173F", linestyle="--", label="Importaciones")
    chart.set_xticks([0, 5, 11], [months[i] for i in (0, 5, 11)])
    chart.spines[["top", "right"]].set_visible(False)
    chart.tick_params(labelsize=9)
    chart.legend(loc="lower left", bbox_to_anchor=(0,1), ncol=2, frameon=False, fontsize=9)
    label(.08, .047, "Fuente: Banco de México, SIE, cuadros CE86 y CE85. Cifras preliminares.", 9)
    with PdfPages(folder / "ficha.pdf", metadata={"CreationDate": None}) as pdf:
        pdf.savefig(fig)
        if inv:
            pdf.savefig(investment_page(name, inv, header))
    fig.savefig(folder / "tarjeta.png", dpi=135)


def write_web_history(path, data):
    # El mapa y las fichas comparten exactamente la edición verificada con CE85/CE86.
    history = {k: data[k] for k in ("fuente", "unidad", "periodo_ultimo", "total_mexico")}
    history["paises"] = {code: {k: row[k] for k in ("nombre", "region", "mensual")}
                         for code, row in data["paises"].items()}
    raw = json.dumps(history, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    path.write_bytes(gzip.compress(raw.encode(), compresslevel=6, mtime=0))


def map_data(data, months):
    partners = []
    for code, partner in data["paises"].items():
        series = partner["mensual"]
        totals = {}
        for side in ("X", "M"):
            values = [series.get(m, {}).get(side) for m in months]
            totals[side] = sum(values) / 1000 if all(v is not None for v in values) else None
        partners.append({"iso": code, "nombre": partner["nombre"], **totals})
    return {"inicio": months[0], "fin": months[-1], "socios": partners}


def build(snapshot, catalog, ce86, ce85, output):
    verify(snapshot, ce86, ce85)
    if output.exists():
        raise ValueError("Elija una carpeta de salida nueva para conservar la edición anterior")
    data = json.loads(snapshot.read_text())["comercio"]
    months = sorted(data["total_mexico"])[-12:]
    dates = [datetime.date.fromisoformat(m+"-01") for m in months]
    if len(dates) != 12 or any(b.year*12+b.month-a.year*12-a.month != 1 for a,b in zip(dates,dates[1:])):
        raise ValueError("Ventana anual incompleta")
    with zipfile.ZipFile(ROOT/"data/source/notas_machote/_PLANTILLA_MAESTRA.docx") as template:
        logo = template.read("word/media/image1.jpg")
    font_manager.fontManager.addfont(ROOT/"assets/fonts/NotoSans.ttf")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp, rc_context({"font.family":"Noto Sans","pdf.fonttype":42, "axes.unicode_minus":False}):
        stage = Path(temp)/"edicion"
        stage.mkdir()
        generate(snapshot, catalog, stage/"base_mundial.xlsx")
        (stage/"encabezado.jpg").write_bytes(logo)
        header = Image.open(io.BytesIO(logo))
        write_web_history(stage/"historial.json.gz", data)
        (stage/"mapa.json").write_text(json.dumps(map_data(data, months), ensure_ascii=False, allow_nan=False))
        source_path = ROOT / "data/mundial_ied.json"
        source = json.loads(source_path.read_bytes())
        (stage / "ied.json").write_bytes(source_path.read_bytes())
        agreements = json.loads((ROOT / "assets/mundial/acuerdos.json").read_bytes())["acuerdos"]
        partners = data["paises"]
        trade = {key: totals(p["mensual"], months)[2] for key, p in partners.items()}
        ranking = sorted((key for key in trade if trade[key] is not None), key=trade.get, reverse=True)
        ranks = {key: i for i, key in enumerate(ranking, 1)}
        rows = []
        visuals = 0
        for key, partner in partners.items():
            if re.fullmatch(r"SIE-SE[0-9]+", key):
                continue
            if not re.fullmatch(r"[A-Z]{3}", key):
                raise ValueError("Clave de socio inválida")
            folder = stage / key
            folder.mkdir()
            name = partner["nombre"]
            values = partner["mensual"]
            inv = investment_model(source, key)
            country_book(folder / "base.xlsx", key, data, ranks, agreements, source, inv, logo)
            links = [f'<a href="{key}/base.xlsx" download="Comercio_Mexico_{key}_{months[-1]}.xlsx">Excel</a>']
            if trade[key] is not None and trade[key] >= 100_000:
                exports = [values[m]["X"] for m in months]
                imports = [values[m]["M"] for m in months]
                make_visual(folder, name, months, exports, imports, header, inv)
                visuals += 1
                links.extend([f'<a href="{key}/ficha.pdf" download="Ficha_Mexico_{key}_{months[-1]}.pdf">Ficha PDF</a>',
                              f'<a href="{key}/tarjeta.png" download="Comercio_Mexico_{key}_{months[-1]}.png">Tarjeta PNG</a>'])
            label = format_mdd(trade[key]) if trade[key] is not None else "Sin dato completo"
            row = f'<tr><th scope="row">{escape(name)}</th><td>{label}</td><td>{" · ".join(links)}</td></tr>'
            rows.append((ranks.get(key, len(ranks) + 1), row))
        page = f"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Panorama Mundial · Economía</title><style>
        @font-face{{font-family:Noto;src:url(../../assets/fonts/NotoSans.ttf)}}body{{font:16px Noto,"Noto Sans",sans-serif;max-width:900px;margin:auto;padding:1rem;color:#10312b}}img{{width:min(100%,540px)}}table{{border-collapse:collapse;width:100%}}th,td{{padding:.7rem;text-align:left;border-bottom:1px solid #ced8d2}}td:nth-child(2){{text-align:right}}a{{color:#155b4e}}@media(max-width:550px){{td,th{{padding:.35rem}}}}</style>
        <header><img src="encabezado.jpg" alt="Secretaría de Economía"></header><main><p><a href="../../index.html#panorama">Volver al dashboard institucional</a></p><h1>Panorama Mundial</h1><p>Comercio de México por socio, de {period_label(months[0])} a {period_label(months[-1])}. Millones de dólares.</p>
        <panorama-mundial></panorama-mundial><script type="module" src="../../assets/js/panorama-mundial.mjs"></script>
        <p><a href="base_mundial.xlsx">Descargar base histórica completa</a></p><p>Excel por país. Las fichas PDF y las tarjetas requieren doce meses completos y al menos 100 millones de dólares de comercio.</p>
        <table id="directorio"><thead><tr><th>Socio</th><th>Comercio total</th><th>Descargas</th></tr></thead><tbody>{''.join(row for _,row in sorted(rows))}</tbody></table>
        <p>Fuente: Banco de México, SIE, cuadros CE86 y CE85.</p></main></html>"""
        (stage/"index.html").write_text(page)
        stage.rename(output)
    return visuals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("snapshot","catalog","ce86","ce85","output"):
        parser.add_argument(arg,type=Path)
    args = parser.parse_args()
    print(f"{build(**vars(args))} socios con PDF, Excel y PNG.")
