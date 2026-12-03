"""Audita CSV oficiales guardados localmente. No envía datos ni publica."""
import csv
import hashlib
import io
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import date
from zoneinfo import ZoneInfo

BASE = "https://www.inegi.org.mx/app/indicesdepreciosv2/Estructura.aspx?idEstructura="
M = dict(zip("ene feb mar abr may jun jul ago sep oct nov dic".split(), range(1, 13)))
TITLE = "Índice Nacional de Precios al Consumidor. Base segunda quincena Julio 2018. Actualización de Canasta y Ponderadores 2024 (mensual), "
TAIL = ", Índice de precios al consumidor, por objeto del gasto, Índice general"
GROUP = '112001700070'
NATIONAL = '112001700030'
BULLETIN_URL = "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/inpc/inpc_2q{year}_{month:02d}.pdf"
MONTH_NAMES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
MONTH_WORD = r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)"
NUMBER_RE = r"([−+-]?\d+(?:[.,]\d+)?)"


def bulletin_url(reference: date) -> str:
    year, month = (reference.year + 1, 1) if reference.month == 12 else (reference.year, reference.month + 1)
    return BULLETIN_URL.format(year=year, month=month)


def read_bulletin(package, reference, published_on):
    """Verify the exact offline PDF and parse only its identifying first page."""
    import pdfplumber

    info = json.loads((package / "boletin-inpc-mensual.json").read_text(encoding="utf-8"))
    url = bulletin_url(reference)
    if not isinstance(info, dict) or info.get("url") != url:
        raise ValueError("No corresponde la URL mensual oficial de INEGI al periodo INPC")
    raw = (package / "boletin-inpc-mensual.pdf").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if info.get("sha256") != digest or not raw.startswith(b"%PDF-"):
        raise ValueError("El boletín INPC no coincide con el PDF registrado")
    try:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            first = " ".join((pdf.pages[0].extract_text() or "").split()).casefold()
    except Exception as error:  # The offline bulletin is an external, optional input.
        raise ValueError("El PDF del boletín INPC no es legible") from error
    header = re.match(
        r"boletín de indicador (\d{1,5})/(\d{2}) índice nacional de precios al consumidor \(inpc\) "
        rf"(\d{{1,2}}) de {MONTH_WORD} de (\d{{4}}) página 1/\d+\b", first)
    if not header or "próxima publicación mensual:" not in first:
        raise ValueError("El PDF no tiene encabezado de boletín mensual INPC")
    number, issue_year, day, named_month, year = header.groups()
    actual_date = date(int(year), MONTH_NAMES.index(named_month) + 1, int(day))
    if actual_date != published_on or issue_year != year[-2:]:
        raise ValueError("La fecha solicitada no coincide con la del boletín mensual INPC")
    if (actual_date.year, actual_date.month) != (
        reference.year + (reference.month == 12), reference.month % 12 + 1
    ):
        raise ValueError("La publicación no corresponde al mes posterior al periodo INPC")

    reference_text = f"{MONTH_NAMES[reference.month - 1]} de {reference.year}"
    annual = re.search(rf"la inflación anual fue de {NUMBER_RE} *(?:%|por ciento) en {reference_text}\b", first)
    index_level = re.search(rf"en {reference_text}, el inpc presentó un nivel de {NUMBER_RE} puntos[,:;.]", first)
    monthly = re.search(rf"en {reference_text}, el inpc presentó un nivel de {NUMBER_RE} puntos[,:;.] +"
                        rf"(aumentó|subió|creció|disminuyó|bajó|cayó|se redujo) {NUMBER_RE} *"
                        r"(?:%|por ciento) respecto al mes anterior\b", first)
    unchanged = re.search(rf"en {reference_text}, el inpc presentó un nivel de {NUMBER_RE} puntos[,:;.] +"
                          r"(?:se mantuvo sin cambios|no presentó variación) respecto al mes anterior\b", first)
    if not annual or not index_level or not (monthly or unchanged):
        raise ValueError("El boletín mensual INPC no confirma el mismo periodo y cifras nacionales")

    def decimal(value):
        return Decimal(value.replace(",", ".").replace("−", "-"))

    rate = Decimal(0)
    if monthly:
        rate = decimal(monthly[3])
        if monthly[2] in {"disminuyó", "bajó", "cayó", "se redujo"}:
            rate = -abs(rate)
        elif rate < 0:
            raise ValueError("El signo de la variación mensual INPC contradice el boletín")
    return (
        {"url": url, "sha256": digest, "numero": f"{number}/{issue_year}", "publicado_en": actual_date.isoformat()},
        (decimal(index_level[1]), rate, decimal(annual[1])),
    )


def canon(s):
    return ' '.join(s.split()).casefold()


def period(s):
    m = re.fullmatch(r'([A-Za-z]{3}) (\d{4})', s)
    if m is None or m[1].lower() not in M:
        raise ValueError("fecha no mensual")
    return f'{m[2]}-{M[m[1].lower()]:02d}'


def varied(a,b):
    return str(((a/b-1)*100).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))


def read_export(path, targets, period_key):
    raw = path.read_bytes()
    rows = [r for r in csv.reader(io.StringIO(raw.decode('cp1252'))) if r]
    if not rows or rows[0][0] != 'Instituto Nacional de Estadística y Geografía':
        raise ValueError("no es CSV oficial esperado")
    indexes = [i for i,r in enumerate(rows) if r[0]=='Fecha']
    if len(indexes)!=1:
        raise ValueError("encabezado de fechas ambiguo")
    i = indexes[0]
    width = len(rows[i])
    ids = rows[i][1:]
    if not ids or any(not re.fullmatch(r'\d{6,9}', x) for x in ids) or len(set(ids))!=len(ids):
        raise ValueError("identificadores de series duplicados o inválidos")
    meta = {r[0]:r[1:] for r in rows[:i] if len(r)==width}
    for field in ('Título','Periodicidad','Unidad','Fuente','Periodo disponible'):
        if sum(r[0]==field for r in rows[:i]) != 1 or field not in meta:
            raise ValueError(f'metadato no verificable: {field}')
    values = {}
    for r in rows[i+1:]:
        if len(r)!=width:
            raise ValueError("fila de datos incompleta")
        date = period(r[0])
        if date in values:
            raise ValueError("periodo duplicado")
        if any(v and (not re.fullmatch(r'\d+(?:\.\d+)?', v) or Decimal(v)<=0) for v in r[1:]):
            raise ValueError("índice inválido")
        values[date] = [Decimal(v) if v else None for v in r[1:]]
    yyyy, mm = map(int, period_key.split('-'))
    prior_month = f'{yyyy if mm>1 else yyyy-1:04d}-{mm-1 if mm>1 else 12:02d}'
    prior_year = f'{yyyy-1:04d}-{mm:02d}'
    result = {}
    for pos, series in enumerate(ids):
        role = None
        title = meta['Título'][pos]
        for k, t in targets.items():
            exact = 'Nacional' if k=='00' else f"por entidad federativa, {k} {t['nombre']}"
            if canon(title) == canon(TITLE+exact+TAIL):
                role = k
                break
        if role is None:
            raise ValueError("geografía, base o serie no coinciden (ninguna ciudad admisible)")
        if role in result:
            raise ValueError('geografía duplicada')
        for m, expected in [('Periodicidad','Mensual'), ('Unidad','Índice base segunda quincena de julio 2018 = 100'),('Fuente','INEGI. Índices de precios.')]:
            if canon(meta[m][pos]) != canon(expected):
                raise ValueError(f'metadato incorrecto: {m}')
        end = meta['Periodo disponible'][pos].split('-')[-1]
        if period(end) < period_key:
            raise ValueError("exportación anterior al periodo solicitado")
        data = [values.get(p,[None]*len(ids))[pos] for p in (period_key,prior_month,prior_year)]
        if None in data:
            raise ValueError("faltan índices de periodos comparables")
        now, month, year = data
        result[role] = {**targets[role], 'serie':series, 'indice':str(now),
          'indice_mes_previo':str(month),'indice_anio_previo':str(year),
          'variacion_mensual_pct':varied(now, month),'variacion_anual_pct':varied(now,year),
          'sha256_csv':hashlib.sha256(raw).hexdigest()}
    return result
