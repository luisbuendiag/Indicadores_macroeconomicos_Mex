"""Páginas estáticas de consulta para Pages. Sin rastreadores ni datos personales."""
import json
import math
import tempfile
import re
import subprocess
from html import escape
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from lib_format import fmt_val, per_long, per_short

BASE = "https://luisbuendiag.github.io/Indicadores_macroeconomicos_Mex/consulta/"
GREEN = "#1e5b4f"
WINE = "#811d41"


# Sólo se enlazan fichas de la misma edición. Los indicadores son nacionales.
RELATED = {
    "TIPOCAMBIO": ("TASA", "RESERVAS"), "RESERVAS": ("TIPOCAMBIO", "TASA"),
    "TASA": ("INPC", "TIPOCAMBIO"), "INPC": ("INPP", "TASA"),
    "INPP": ("INPC", "IGAE"), "DESOCUP": ("IGAE", "INPC"),
    "IGAE": ("DESOCUP", "INPC"), "REMESAS": ("TIPOCAMBIO", "INPC"),
    "IED": ("TIPOCAMBIO", "IGAE"), "estado": ("REMESAS", "DESOCUP"),
    "socio": ("TIPOCAMBIO", "IED"),
}
LABELS = {
    "TIPOCAMBIO": "Tipo de cambio FIX", "RESERVAS": "Reservas internacionales",
    "TASA": "Tasa objetivo de Banxico", "INPC": "Inflación (INPC)",
    "INPP": "Precios al productor", "IGAE": "Actividad económica (IGAE)",
    "DESOCUP": "Tasa de desocupación", "REMESAS": "Remesas",
    "IED": "Inversión extranjera directa",
}


def related_links(group, code, indicators):
    keys = RELATED.get(code if group == "indicador" else group, ())
    links = [f'<a href="../../indicador/{key}/">{LABELS[key]}</a>' for key in keys if key in indicators]
    if not links:
        return ""
    return ('<nav aria-label="Indicadores relacionados"><strong>Indicadores relacionados</strong>'
            '<ul>' + "".join(f"<li>{link}</li>" for link in links) + '</ul></nav>')


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def indicator_detail(key, ind):
    kpi = (ind.get("metrics") or {}).get("kpi") or {}
    period = kpi.get("ultimoP") or "Periodo sin confirmar"
    raw = kpi.get("ultimoRaw")
    if key == "TIPOCAMBIO":
        # El formato abreviado de la portada redondea el FIX a dos decimales.
        rows = ind.get("observations") or []
        index = kpi.get("lastI")
        row = rows[index] if type(index) is int and 0 <= index < len(rows) else {}
        stamp = row.get("period")
        if (stamp and stamp == ind.get("last_observation") and per_short(stamp) == period
                and finite(raw) and raw > 0 and row.get("values")
                and finite(row["values"][0]) and row["values"][0] == raw):
            return f"{per_long(stamp)} · {raw:.4f} pesos por dólar"
        return "FIX sin dato confirmado"
    if key == "INPC" and finite(raw):
        detail = f"{per_long(period).capitalize()} · Inflación anual de {fmt_val(raw, 'pct-rate')}"
        # varMag es el cambio de la tasa anual en puntos porcentuales.
        # La variación mensual del índice proviene de otra columna.
        cols = ind.get("columns") or []
        rows = [r for r in ind.get("observations", []) if r.get("period") == period]
        values = (rows[0].get("values") or []) if len(rows) == 1 else []
        if (len(cols) >= 3 and cols[1].get("label") == "INPC var. mensual (%)"
                and cols[1].get("fmt") == cols[2].get("fmt") == "pct-raw"
                and cols[2].get("label") == "INPC inflación anual (%)"
                and len(values) >= 3 and finite(values[2]) and values[2] == raw and finite(values[1])):
            detail += f" · Variación mensual de {fmt_val(values[1], 'pct-rate')}"
        return detail
    if key == "DESOCUP" and finite(raw):
        adjustment = ind.get("ajuste_estacional")
        detail = f"{per_long(period).capitalize()} · Tasa de desocupación de {fmt_val(raw, 'pct-raw')}"
        return detail + (f" · {adjustment}" if adjustment else "")
    value = kpi.get("ultimoFmt") or "Sin dato"
    if key in ("INPC", "DESOCUP") and not finite(raw):
        value = "Sin dato"
    concept = {
        "PIB":"Variación trimestral desestacionalizada",
        "IOAE":"Variación anual estimada del IGAE, desestacionalizada",
        "INPC":"Inflación general anual", "INPP":"Variación anual con petróleo",
        "DESOCUP":"Tasa de desocupación", "IED":"Acumulado desde enero",
        "TASA":"Objetivo a un día", "BCMM":"Saldo mensual", "REMESAS":"Flujo mensual"
    }.get(key)
    label = f"{period} · {concept}" if concept else period
    units = ind["unidad"].split(" / ")[0] if re.fullmatch(r"[0-9,.$+-]+", value) else ""
    return f"{label} · {value} {units}".strip()


def card(row, period, dest):
    image = Image.new("RGB", (1200, 630), "white")
    draw = ImageDraw.Draw(image)

    def line(x, y, text, size, color=GREEN, width=1080):
        while size >= 17:
            font = ImageFont.truetype(FONT, size)
            if draw.textlength(text, font=font) <= width:
                draw.text((x, y), text, font=font, fill=color, anchor="lt")
                return
            size -= 1
        raise ValueError(text)

    line(60, 52, "Secretaría de Economía", 33)
    draw.rectangle((60, 116, 1140, 119), fill="#a57f2c")
    line(60, 158, "Comercio de México con " + row["nombre"], 52)
    line(60, 250, period + "   ·   Millones de dólares", 26, WINE)
    for j, (label, val) in enumerate(zip(("Exportaciones", "Importaciones", "Saldo"),
                                        (row["X"], row["M"], row["X"]-row["M"]))):
        x = 60 + j*367
        line(x, 351, label, 27, "#373737", 340)
        line(x, 415, f"{val:,.1f}", 48, WINE if val < 0 else GREEN, 340)
    draw.line((60, 532, 1140, 532), fill="#a57f2c", width=2)
    line(60, 566, "Fuente · Banco de México, Sistema de Información Económica", 21, "#373737")
    image.save(dest)


def build(root):
    global FONT
    FONT = subprocess.check_output(["fc-match", "-f", "%{file}", "Noto Sans:bold"], text=True)
    folder = root/"consulta"
    # Reconstruir antes de sustituir el directorio derivado. No arrastrar fichas retiradas.
    if folder.is_symlink():
        raise ValueError("Directorio de consulta inválido")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged = Path(tmp) / "consulta"
        staged.mkdir()
        _render(root, staged)
        previous = Path(tmp) / "anterior"
        if folder.exists():
            if not folder.is_dir() or any(p.name not in {"index.html", "socio", "estado", "indicador"} for p in folder.iterdir()):
                raise ValueError("Contenido ajeno al directorio de consulta")
            for file in folder.rglob("*"):
                path = file.relative_to(folder).as_posix()
                if file.is_symlink() or (not file.is_dir() and not re.fullmatch(
                        r"index\.html|(?:indicador|estado|socio)/[A-Z0-9_-]+/index\.html|socio/[A-Z0-9_-]+/tarjeta\.png", path)):
                    raise ValueError("Archivo ajeno a la consulta")
            folder.rename(previous)
        try:
            staged.rename(folder)
        except OSError:
            if previous.exists():
                previous.rename(folder)
            raise


def _render(root, folder):
    links = []
    read = lambda path: json.loads((root/path).read_bytes())

    indicators = read("data/indicadores.json")["indicators"]

    def page(group, code, title, detail, source, fragment):
        if not re.fullmatch("[A-Z0-9_-]+", code):
            raise ValueError(code)
        route = f"{group}/{code}/"
        dest = folder/route
        dest.mkdir(parents=True, exist_ok=True)
        title, detail, source = map(escape, (title, detail, source))
        url = BASE + route
        meta = f'<meta property="og:image" content="{url}tarjeta.png">' if group == "socio" else ""
        if group in ("estado", "socio"):
            scope, item = ("estatal", "otra entidad") if group == "estado" else ("mundial", "otro socio")
            action = (f'<a class="accion" href="../../../#{scope}-cmp-{code}">Comparar y descargar en Excel</a>'
                      f'<p class="ayuda">Agrega {item} para habilitar la descarga. Puedes comparar hasta cuatro.</p>')
        else:
            book = f"downloads/indicadores/{code}/{code}_datos.xlsx"
            action = (f'<a class="accion" href="../../../{book}" download>Descargar serie en Excel</a>'
                      if (root/book).is_file() else "")
        (dest/"index.html").write_text(f"""<!doctype html><html lang="es-MX"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Secretaría de Economía</title><link rel="canonical" href="{url}">
<meta property="og:title" content="{title}"><meta property="og:description" content="{detail}">
<meta property="og:url" content="{url}"><meta property="og:type" content="website">{meta}
<style>body{{font:1.1rem/1.55 'Noto Sans',sans-serif;margin:8vh auto;max-width:40rem;padding:1rem;color:#222}}h1,a{{color:{GREEN}}}strong{{color:{WINE}}}
body{{overflow-wrap:anywhere}}.accion{{display:inline-block;background:{GREEN};color:white;padding:.75rem 1rem;border-radius:.3rem;font-weight:600}}
.ayuda{{font-size:1rem;margin-top:.6rem}}a:focus-visible{{outline:3px solid {WINE};outline-offset:4px}}
nav{{margin-top:1.5rem;border-top:1px solid #a57f2c;padding-top:1rem;font-size:1rem}}
nav ul{{list-style:none;padding:0;margin:.35rem 0;display:flex;flex-wrap:wrap;gap:.25rem 1.5rem}}
nav a{{display:inline-block;padding:.5rem 0}}</style>
<main><strong>Secretaría de Economía</strong><h1>{title}</h1><p>{detail}</p><p>Fuente · {source}</p>
<div>{action}</div>
<a href="../../../#{fragment}">Abrir ficha interactiva</a> · <a href="../../">Directorio</a>
{related_links(group, code, indicators)}</main></html>""", encoding="utf-8")
        links.append(f'<li><a href="{route}">{title}</a></li>')
        return dest

    for k, ind in indicators.items():
        page("indicador", k, ind["nombre"], indicator_detail(k, ind), ind["fuente"]["nombre"], k)
    states = read("data/estados.json")
    meta = next(m for m in states["indicadores"] if m["clave"] == "ITAEE")
    for ent in states["entidades"]:
        val = ent["ind"].get("ITAEE", {}).get("valor")
        value = "Sin dato" if val is None else f"{val:+.1f}%"
        page("estado", ent["clave"], ent["nombre"], f'ITAEE · {meta["periodo"]} · {meta["medida"]} · {value}',
             meta["fuente"], "estatal-"+ent["clave"])
    world = read("downloads/mundial/mapa.json")
    edition = read("downloads/mundial/edicion.json")
    if edition["periodo"] != world["fin"]:
        raise ValueError("Ediciones comerciales distintas")
    period = world["inicio"]+" a "+world["fin"]
    for row in world["socios"]:
        iso = row["iso"]
        if (iso+"/tarjeta.png" in edition["archivos"]
                and all(type(row.get(k)) in (float, int) and math.isfinite(row[k]) for k in ("X","M"))):
            dest = page("socio", iso, "Comercio de México con "+row["nombre"],
                        f'{period} · Exportaciones {row["X"]:,.1f} e importaciones {row["M"]:,.1f} millones de dólares',
                        "Banco de México, SIE", "mundial-"+iso)
            card(row, period, dest/"tarjeta.png")
    (folder/"index.html").write_text('<!doctype html><html lang="es-MX"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Directorio económico</title>'
        '<style>body{font:1rem/1.8 "Noto Sans",sans-serif;padding:1rem}a,h1{color:#1e5b4f}</style>'
        '<a href="../">Secretaría de Economía</a><h1>Directorio económico</h1><ul>'+''.join(links)+'</ul></html>', encoding="utf-8")
    print(len(links), "fichas de consulta")


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[1])
