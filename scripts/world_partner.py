"""Series bilaterales e inversión por origen de una misma edición institucional."""
import io
from datetime import date
from textwrap import wrap

from matplotlib.figure import Figure
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

GREEN = "10312B"
WINE = "861F41"
AMOUNT = '#,##0.0##;[Red](#,##0.0##);0'
IED_AMOUNT = '#,##0.0#####;[Red](#,##0.0#####);0'
PRECISE_RATE = '0.0#########%;[Red](0.0#########%);0.0%'
RATE = '0.0%;[Red](0.0%);0.0%'
MONTHS = "ene feb mar abr may jun jul ago sep oct nov dic".split()
TYPES = {"total": "Inversión total", "nuevas": "Nuevas inversiones",
         "reinversion": "Reinversión de utilidades", "cuentas": "Cuentas entre compañías"}
STATES = {"publicado": "Publicado", "confidencial": "Confidencial (C)", "sin_dato": "Sin dato"}


def change(current, previous):
    return current / previous - 1 if current is not None and previous else None


def totals(series, months):
    """Una observación ausente invalida únicamente su flujo y los totales que lo requieren."""
    def flow(side):
        values = [series.get(month, {}).get(side) for month in months]
        return sum(values) if months and None not in values else None

    x, m = flow("X"), flow("M")
    if x is None or m is None:
        return x, m, None, None
    return x, m, x + m, x - m


def amounts(row):
    return [v / 1000 if v is not None else None for v in row]


def rate_format(value):
    # Las fracciones pequeñas necesitan más decimales para distinguirse de 0 %.
    return PRECISE_RATE if value is not None and 0 < abs(value) < .001 else RATE


def share(value, total):
    return value / total if total and value is not None else None


def quarter_label(cut):
    year, q = cut.split("-T")
    return f"ene–{MONTHS[int(q) * 3 - 1]} {year}"


def investment_model(source, code):
    country = source["paises"].get(code)
    if not country:
        return None
    original = source["original"]
    current = country["reciente"] or {}
    total = current.get("total", {}).get("mdd")
    prev = (country.get("previo") or {}).get("mdd")
    growth = change(total, prev) if total is not None and total >= 0 and prev and prev > 0 else None
    positive = total is not None and total > 0
    return dict(cells=current, annual=country["anual"], cut=quarter_label(original["corte"]),
                prior=quarter_label(original["previo"]), revised=source["revisada"]["corte"],
                rank=country.get("lugar"), count=original["origenes_positivos"], growth=growth,
                share=share(total, original["total_mexico"]["mdd"]) if positive else None)


def new_sheet(book, name, title, subtitle, widths, headers, logo=None):
    ws = book.create_sheet(name)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:4"
    ws.freeze_panes = "B5"
    if logo:
        image = Image(io.BytesIO(logo))
        image.width, image.height = 359, 70
        ws.add_image(image, "A1")
        ws.row_dimensions[1].height = 56
    else:
        ws.row_dimensions[1].height = 7
    for index, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(index)].width = width
    for row, label, size in [(2, title, 15), (3, subtitle, 10)]:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=len(widths))
        ws.cell(row, 1, label).font = Font(name="Noto Sans", size=size, bold=row == 2, color=GREEN)
        ws.row_dimensions[row].height = size + 10
    header(ws, headers)
    return ws


def header(ws, labels):
    ws.append(labels)
    ws.row_dimensions[ws.max_row].height = 31
    for cell in ws[ws.max_row]:
        cell.fill = PatternFill("solid", fgColor=GREEN)
        cell.font = Font(name="Noto Sans", size=10, bold=True, color="FFFFFF")
        cell.alignment = Alignment(vertical="center", wrap_text=True)


def finish(ws, last=None):
    normal = Font(name="Noto Sans", size=10, color=GREEN)
    shade = PatternFill("solid", fgColor="EFF5F2")
    for row in ws.iter_rows(min_row=5):
        for cell in row:
            if not cell.font.bold:
                cell.font = normal
                if cell.row % 2 == 0:
                    cell.fill = shade
    if last:
        ws.auto_filter.ref = f"A4:{last}{ws.max_row}"


def write_investment(book, name, inv):
    ws = new_sheet(book, "IED", f"Inversión directa de {name} en México",
                   f"{inv['cut']} · cifras originalmente publicadas por el RNIE",
                   [40, 23, 25, 31], ["Concepto", "Monto (mdd)", "Estado", "Periodo"])
    for key, label in TYPES.items():
        cell = inv["cells"].get(key)
        ws.append([label, cell["mdd"] if cell else None, STATES[cell["estado"]] if cell else "Sin dato", inv["cut"]])
        ws.cell(ws.max_row, 2).number_format = IED_AMOUNT
    for label, value, note in [("Variación anual", inv["growth"], "vs. " + inv["prior"]),
                               ("Participación en la IED nacional", inv["share"], inv["cut"]),
                               ("Lugar entre orígenes positivos", inv["rank"], f"de {inv['count']} orígenes")]:
        ws.append([label, value, "Calculado" if value is not None else "No aplica", note])
        if value is not None and label != "Lugar entre orígenes positivos":
            ws.cell(ws.max_row, 2).number_format = rate_format(value)
    ws.append([])
    header(ws, ["Año completo", "Monto (mdd)", "Estado", "Corte de revisión"])
    for year, cell in sorted(inv["annual"].items()):
        ws.append([int(year), cell["mdd"], STATES[cell["estado"]], inv["revised"]])
        ws.cell(ws.max_row, 2).number_format = IED_AMOUNT
    finish(ws)


def country_book(path, code, data, ranks, agreements, source, inv, logo):
    from build_world_workbook import export_basis
    country = data["paises"][code]
    name, pairs = country["nombre"], country["mensual"]
    national = data["total_mexico"]
    months = sorted(national)
    current, previous = months[-12:], months[-24:-12]
    recent = totals(pairs, current)
    prior = totals(pairs, previous) if len(previous) == 12 else (None,) * 4
    period = f"{current[0]} a {current[-1]}"
    units = f"Millones de dólares corrientes · último mes {months[-1]}"
    book = Workbook()
    book.remove(book.active)
    ws = new_sheet(book, "Resumen", f"Comercio de México con {name}", units,
                   [43, 24, 22, 30], ["Indicador", "Valor", "Unidad", "Periodo"], logo)
    indicators = ["Exportaciones de México", "Importaciones de México", "Comercio total", "Saldo de México"]
    for key in (2, 0, 1, 3):
        ws.append([indicators[key], amounts(recent)[key], "mdd", period])
        ws.cell(ws.max_row, 2).number_format = AMOUNT
    for key in (2, 0, 1):
        ws.append(["Var. anual · " + indicators[key].lower(), change(recent[key], prior[key]), "%", period])
        ws.cell(ws.max_row, 2).number_format = rate_format(ws.cell(ws.max_row, 2).value)
    ws.append(["Lugar como socio comercial", ranks.get(code), f"de {len(ranks)} socios", period])
    ws.append(["Participación en el comercio de México", share(recent[2], totals(national, current)[2]), "%", period])
    ws.cell(ws.max_row, 2).number_format = rate_format(ws.cell(ws.max_row, 2).value)
    ws.append([])
    header(ws, ["Instrumento con México", "Tipo", "Estatus", "En vigor desde"])
    agreement_list = [a for a in agreements if code in a["paises"]]
    for agreement in agreement_list:
        since = (agreement.get("vigor_pais") or {}).get(code) or agreement.get("vigor")
        ws.append([agreement["nombre"], agreement["tipo"], agreement["estatus"], since])
        ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[ws.max_row].height = max(20, 17 * len(wrap(agreement["nombre"], 33)))
        if agreement.get("fuente"):
            ws.cell(ws.max_row, 1).hyperlink = agreement["fuente"]
    if not agreement_list:
        ws.append(["Sin acuerdos en el catálogo consultado."])
    finish(ws)
    annual = new_sheet(book, "Anual", f"Comercio anual · {name}", units, [15, 12, 20, 20, 19, 19, 21, 20],
                       ["Año", "Meses", "Exportaciones", "Importaciones", "Comercio", "Saldo",
                        "Var. anual del comercio", "Participación nacional"])
    monthly = new_sheet(book, "Mensual", f"Comercio mensual · {name}", units, [17, 20, 20, 19, 18, 21, 21, 20],
                        ["Mes", "Exportaciones", "Importaciones", "Comercio", "Saldo",
                         "Var. anual export.", "Var. anual import.", "Participación nacional"])
    years = {}
    for row_index, month in enumerate(months, 5):
        year = int(month[:4])
        years.setdefault(year, []).append(month)
        flows = totals(pairs, [month])
        last = pairs.get(f"{year - 1}{month[4:]}", {})
        monthly.append([date.fromisoformat(month + "-01"), *amounts(flows),
                        change(flows[0], last.get("X")), change(flows[1], last.get("M")),
                        share(flows[2], totals(national, [month])[2])])
        monthly.cell(row_index, 1).number_format = "yyyy-mm"
    last_full = None
    for year, window in years.items():
        flows = totals(pairs, window)
        if annual.max_row == 4 and all(pairs[m].get(s) is None for m in window for s in ("X", "M")):
            continue
        complete = len(window) == 12
        annual.append([year if complete else f"{year}*", len(window), *amounts(flows),
                       change(flows[2], last_full) if complete else None,
                       share(flows[2], totals(national, window)[2])])
        last_full = flows[2] if complete else None
    for sheet, first in ((annual, 3), (monthly, 2)):
        for row in sheet.iter_rows(min_row=5, min_col=first, max_col=8):
            for cell in row:
                cell.number_format = AMOUNT if cell.column < first + 4 else rate_format(cell.value)
        finish(sheet, "H")
    if len(years[int(months[-1][:4])]) < 12:
        row = annual.max_row + 1
        annual.merge_cells(start_row=row, end_row=row, start_column=1, end_column=8)
        annual.cell(row, 1, f"* Acumulado hasta {months[-1]}. La variación anual se calcula entre años completos.").font = Font(name="Noto Sans", size=10, color=GREEN)
    if inv:
        write_investment(book, name, inv)
    notes = new_sheet(book, "Notas y fuentes", "Metodología y fuentes", units, [29, 90], ["Concepto", "Detalle"])
    for label, detail in [
        ("Comercio", "Banco de México, SIE. CE86 para exportaciones y CE85 para importaciones. Cifras preliminares."),
        ("Exportaciones · CE86", export_basis(pairs)),
        ("Importaciones · CE85", "País de origen."),
        ("Cambio de unidad", "Cada monto de Banxico en miles de dólares se divide entre mil para expresarlo en millones de dólares (mdd)."),
        ("Totales", "El comercio suma ambos flujos. El saldo resta las importaciones a las exportaciones de México."),
        ("Cobertura", "Las celdas vacías identifican datos ausentes o cálculos sin base comparable. El cero publicado se conserva."),
        ("Comparaciones", "El resumen compara 12 meses con los 12 previos. La participación usa el comercio nacional del mismo periodo."),
        ("Acuerdos", "Secretaría de Economía, OMC, ALADI y UNCTAD. Los instrumentos con fuente enlazan a la referencia correspondiente.")]:
        notes.append([label, detail])
    if inv:
        notes.append(["IED", "RNIE. El acumulado se compara con el mismo tramo original del año previo. La serie revisada incluye diez años completos. C identifica cifras confidenciales."])
        for variant in ("original", "revisada"):
            url = source[variant]["url"]
            notes.append(["Serie " + variant, url])
            notes.cell(notes.max_row, 2).hyperlink = url
    for row in notes.iter_rows(min_row=5):
        row[1].alignment = Alignment(wrap_text=True, vertical="center")
        notes.row_dimensions[row[0].row].height = 47
    finish(notes)
    book.save(path)


def investment_page(name, inv, logo):
    """Segunda página del PDF. La tarjeta comercial utiliza solo la primera."""
    page = Figure(figsize=(8, 10))
    banner = page.add_axes([.06, .82, .88, .16])
    banner.imshow(logo)
    banner.axis("off")

    def line(x, y, value, size=11, color=GREEN, **options):
        page.text(x, y, value, fontsize=size, color="#" + color, **options)

    def amount(cell):
        if cell is None or cell["mdd"] is None:
            return STATES[cell["estado"]] if cell else "Sin dato"
        value = cell["mdd"]
        return f"{value:,.6f}" if 0 < abs(value) < .01 else f"{value:,.3f}"

    line(.08, .81, "INVERSIÓN EXTRANJERA DIRECTA EN MÉXICO", 13, "735E32", weight="bold")
    line(.08, .75, name, 20, weight="bold")
    line(.08, .708, f"{inv['cut']}  ·  Millones de dólares corrientes  ·  Cifras originales", 11)
    for n, (key, title) in enumerate(TYPES.items()):
        y = .65 - .041 * n
        value = inv["cells"].get(key)
        color = WINE if value and (value["mdd"] or 0) < 0 else GREEN
        line(.08, y, title, 12, weight="bold" if n == 0 else "normal")
        line(.92, y, amount(value), 12, color, ha="right", weight="bold")
    if inv["growth"] is not None:
        line(.08, .474, f"Variación respecto a {inv['prior']}   {inv['growth']:+,.1%}", 11)
    if inv["rank"]:
        share_text = "menos de 0.01 %" if inv["share"] < .0001 else f"{inv['share']:.2%}"
        line(.08, .44, f"Lugar {inv['rank']} de {inv['count']} orígenes con inversión positiva   ·   {share_text} del total nacional", 10)
    line(.08, .38, f"Flujos anuales revisados al {inv['revised'][-1]}.º trimestre de {inv['revised'][:4]}", 13, weight="bold")
    ax = page.add_axes([.14, .174, .77, .165])
    years = sorted(inv["annual"])
    for i, year in enumerate(years):
        cell = inv["annual"][year]
        val = cell["mdd"]
        if val is None or val == 0:
            label = "C" if cell["estado"] == "confidencial" else "0" if val == 0 else "s/d"
            ax.annotate(label, (i, 0), xytext=(0, 5), textcoords="offset points", ha="center", fontsize=9)
        else:
            ax.bar(i, val, color="#155B4E" if val > 0 else "#" + WINE, width=.63)
    ax.set_xlim(-.6, len(years) - .4)
    ax.yaxis.set_major_formatter(lambda value, _: f"{value:,.6f}".rstrip("0").rstrip("."))
    ax.axhline(0, color="#51625C", lw=.8)
    ax.set_xticks(range(len(years)), years)
    ax.spines[["top", "left", "right", "bottom"]].set_visible(False)
    ax.tick_params(labelsize=8, length=0, pad=5)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#DAE2DE", linewidth=.6)
    ax.margins(y=.18)
    line(.08, .108, "C indica una cifra confidencial. s/d indica que el RNIE no reportó un valor.", 9)
    line(.08, .077, "El acumulado y los años completos corresponden a series con distintas fechas de revisión.", 9)
    line(.08, .044, "Fuente: Secretaría de Economía, RNIE. País de origen del inversionista directo.", 9)
    return page
