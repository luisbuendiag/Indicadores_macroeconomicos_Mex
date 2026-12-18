"""Conector para boletines oficiales del INEGI publicados en PDF.

Este módulo descarga y parsea los boletines de prensa del INEGI para los
indicadores que no están disponibles directamente en el BIE (o cuyos IDs no se
han podido confirmar en el catálogo BIE-BISE):

  - IOAE: Indicador Oportuno de la Actividad Económica (estimación puntual y
    límites del intervalo de confianza del IGAE).
  - IGAE: Indicador Global de la Actividad Económica (var. mensual y var. anual
    oficiales desde el boletín; el nivel se conserva de la serie BIE).
  - CONSUMO (IMCP): Indicador Mensual del Consumo Privado (índice, var. mensual
    y var. anual).
  - IMFBCF: Indicador Mensual de la Formación Bruta de Capital Fijo (índice,
    var. mensual y var. anual).
  - PIBT: Producto Interno Bruto Trimestral a precios constantes (var. trimestral
    y var. anual desestacionalizadas del PIB y actividades terciarias).
  - EMIM: Encuesta Mensual de la Industria Manufacturera (producción, personal,
    horas, remuneraciones) – parseo parcial desde el boletín.

Fuentes oficiales (patrones de URL):
  - IOAE: https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/ioae/ioae{year}_{mm}.pdf
  - IMCP: https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/imcp/imcpmi{year}_{mm}.pdf
  - IMFBCF: https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/ifb/imfbcf{year}_{mm}.pdf
  - EMIM: https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/emim/emim{year}_{mm}.pdf

El parseo es defensivo: si un boletín no se puede leer o los valores no cumplen
las validaciones mínimas, se omite y se deja la observación anterior intacta.
No requiere token del INEGI porque los boletines son públicos, pero conserva
el origen API para distinguirlo de los respaldos manuales.
"""
from __future__ import annotations

import csv
import re
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any

from . import inegi
from .base import USER_AGENT, SourceResult, http_get_bytes
from .bulletin_archive import BulletinArchive, KINDS as ARCHIVED_KINDS, digest

try:
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None

BULLETIN_URLS = {
    "IMOAM": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/imoam/imoam{year}_{mm}.pdf",
    "IOAE": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/ioae/ioae{year}_{mm}.pdf",
    "CONSUMO": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/imcp/imcpmi{year}_{mm}.pdf",
    "IMFBCF": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/ifb/imfbcf{year}_{mm}.pdf",
    "EMIM": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/emim/emim{year}_{mm}.pdf",
    "IGAE": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/igae/igae{year}_{mm}.pdf",
    "IMAI": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/imai/imai{year}_{mm}.pdf",
    "PIBT": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/pibt/pib_Pconst{year}_{mm}.pdf",
    "EOPIBT": [
        "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/pibo/pib_eo{year}_{mm}.pdf",
        "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/pib_eo/pib_eo{year}_{mm}.pdf",
    ],
    "INPC": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/inpc/inpc_2q{year}_{mm}.pdf",
    "EMOE": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/ice/ice{year}_{mm}.pdf",
    "IOOE": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/iooe/IOE{year}_{mm}.pdf",
    "BCMM": "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/comext_o/balcom_o{year}_{mm}.pdf",
}

# Mapeo de claves del dashboard a los productos de boletines.
KEY_TO_KIND = {
    "IMOAM": "IMOAM",
    "PIB": "EOPIBT",
    "PIBSEC": "PIBT",
    "IGAE": "IGAE",
    "IMAI": "IMAI",
    "BCMM": "BCMM",
    "DESOCUP": "IOOE",
    "INPC": "INPC",
    "CONSUMO": "CONSUMO",
    "IMFBCF": "IMFBCF",
    "IOAE": "IOAE",
    "EMIM": "EMIM",
    "EMOE": "EMOE",
}

# Nombres oficiales del producto de Sala de Prensa, para el mapeo.
PRODUCTO_NOMBRE = {
    "IMOAM": "Indicador Mensual Oportuno de la Actividad Manufacturera",
    "PIB": "Estimación Oportuna del Producto Interno Bruto Trimestral (EOPIBT)",
    "PIBSEC": "Producto Interno Bruto por sector de actividad (PIBT)",
    "IGAE": "Indicador Global de la Actividad Económica",
    "IMAI": "Indicador Mensual de la Actividad Industrial",
    "BCMM": "Balanza Comercial de Mercancías de México",
    "DESOCUP": "Indicadores de Ocupación y Empleo (ENOE / IOOE)",
    "INPC": "Índice Nacional de Precios al Consumidor",
    "CONSUMO": "Indicador Mensual del Consumo Privado",
    "IMFBCF": "Indicador Mensual de la Formación Bruta de Capital Fijo",
    "IOAE": "Indicador Oportuno de la Actividad Económica",
    "EMIM": "Encuesta Mensual de la Industria Manufacturera",
    "EMOE": "Encuesta Mensual de Opinión Empresarial",
}

# Alias de producto para la validación por contenido.
PRODUCTO_ALIASES = {
    "IMOAM": ("INDICADOR MENSUAL OPORTUNO", "IMOAM"),
    "INPC": ("ÍNDICE NACIONAL DE PRECIOS", "INPC"),
    "EMOE": ("INDICADORES DE CONFIANZA EMPRESARIAL", "IGOEC", "ENCUESTA MENSUAL DE OPINIÓN EMPRESARIAL"),
    "IOOE": ("ENCUESTA NACIONAL DE OCUPACIÓN", "ENOE", "IOOE", "DESOCUPACIÓN"),
    "BCMM": ("BALANZA COMERCIAL", "BCMM"),
    "IGAE": ("INDICADOR GLOBAL", "IGAE"),
    "IMAI": ("INDICADOR MENSUAL DE LA ACTIVIDAD INDUSTRIAL", "IMAI"),
    "CONSUMO": ("INDICADOR MENSUAL DEL CONSUMO PRIVADO", "IMCP"),
    "IMFBCF": ("INDICADOR MENSUAL DE LA FORMACIÓN BRUTA", "IMFBCF"),
    "IOAE": ("INDICADOR OPORTUNO", "IOAE", "IGAE"),
    "EMIM": ("ENCUESTA MENSUAL DE LA INDUSTRIA MANUFACTURERA", "EMIM"),
    "PIBT": ("PRODUCTO INTERNO BRUTO", "PIB"),
    "EOPIBT": ("PRODUCTO INTERNO BRUTO", "PIB", "ESTIMACIÓN OPORTUNA"),
}

MES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}

MESES_NOMBRE = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def _req(url: str, timeout: int = 60) -> bytes:
    return http_get_bytes(url, timeout=timeout)


def _head_size(url: str, timeout: int = 15) -> int:
    """Devuelve el Content-Length reportado; 0 si no es un PDF válido o no existe."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as r:
            cl = r.headers.get("Content-Length")
            if cl:
                return int(cl)
            return 1
    except (urllib.error.HTTPError, Exception):  # noqa: BLE001
        return 0


def _pdf_size(url: str, timeout: int = 15, retries: int = 2) -> int:
    """Respalda a GET con reintentos para evitar throttling del servidor."""
    for attempt in range(retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as r:
                ctype = r.headers.get("Content-Type", "")
                if "pdf" in ctype.lower():
                    cl = r.headers.get("Content-Length")
                    if cl:
                        return int(cl)
                    return len(r.read(8192))
                return 0
        except (urllib.error.HTTPError, Exception):  # noqa: BLE001
            if attempt < retries:
                time.sleep(1.0)
            continue
    return 0


def _head_ok(url: str, timeout: int = 15) -> bool:
    # Se usa GET como respaldo porque INEGI no siempre devuelve Content-Length correcto en HEAD.
    return _pdf_size(url, timeout) > 5000


def _month_year(pub_year: int, pub_month: int, ref_month: int) -> tuple[int, int]:
    """El mes de referencia suele estar 1-2 meses antes de la publicación."""
    if ref_month <= pub_month:
        return pub_year, ref_month
    return pub_year - 1, ref_month


def _format_pub_date(pub_date: tuple[int, int, int] | None) -> str | None:
    """Convierte (año, mes, día) a texto legible."""
    if not pub_date:
        return None
    year, month, day = pub_date
    if 1 <= month <= 12:
        return f"{day} de {MESES_NOMBRE[month - 1]} de {year}"
    return None


def _extract_bulletin_number(text: str) -> str | None:
    m = re.search(r"BOLETÍN DE INDICADOR\s+(\d+(?:/\d+)?)", text, re.IGNORECASE)
    if m:
        return m.group(1)
    return None


def _extract_bulletin_meta(text: str, pub_date: tuple[int, int, int] | None) -> dict:
    return {
        "numero_boletin": _extract_bulletin_number(text),
        "fecha_publicacion": _format_pub_date(pub_date),
        "tipo_documento": "PDF",
    }


def _parse_pct(text) -> float | None:
    if not isinstance(text, str):
        return None
    text = text.replace("%", "").replace("▲", "").replace("▼", "").strip()
    if not text:
        return None
    text = text.replace("(-)", "-")
    text = text.replace("(", "").replace(")", "")
    text = text.replace("−", "-")
    text = text.replace(",", ".")
    text = re.sub(r"\s+", "", text)
    if text == "-" or not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _parse_index(text) -> float | None:
    if not isinstance(text, str):
        return None
    text = text.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _extract_data_month(text: str) -> tuple[int, int] | None:
    """Busca la frase 'en <mes> de <año>' del periodo de referencia (excluye la fecha de publicación)."""
    m = re.search(r"en\s+([a-zA-Záéíóúñ]+)\s+de\s+(\d{4})", text, re.IGNORECASE)
    if m:
        try:
            return int(m.group(2)), MES[m.group(1).lower()]
        except KeyError:
            pass
    return None


def _body_text(text: str) -> str:
    """Descarta la portada (título, número de boletín, fecha de publicación,
    página y próxima publicación) y conserva el cuerpo donde aparece el periodo
    de referencia."""
    # Eliminar todo antes de "Página 1/N" y, si existe, la línea de próxima publicación.
    m = re.search(r"Página\s+1/\d+\s*\n", text)
    if m:
        body = text[m.end():]
    else:
        body = text
    m = re.search(r"Próxima publicación[\s:].*?\n", body)
    if m:
        body = body[m.end():]
    return body.strip()


def _extract_ref_period(text: str) -> tuple[int, int] | None:
    """Extrae el periodo de referencia del boletín.

    Busca expresiones mensuales (con preposiciones variadas) y trimestrales en
    el cuerpo del boletín, evitando la fecha de publicación de la portada.
    Para trimestrales devuelve el mes de inicio del trimestre.
    """
    body = _body_text(text)

    # Trimestral: primer/segundo/tercer/cuarto trimestre de <año>
    trim_map = {"primer": 1, "segundo": 2, "tercer": 3, "cuarto": 4}
    m = re.search(r"\b(primer|segundo|tercer|cuarto)\s+trimestre\s+de\s+(\d{4})\b", body, re.IGNORECASE)
    if m:
        q = trim_map[m.group(1).lower()]
        year = int(m.group(2))
        month = (q - 1) * 3 + 1
        return year, month

    # Mensual: en/para/al/durante <mes> de <año>
    m = re.search(r"(?:en|para|al|durante)\s+([a-zA-Záéíóúñ]+)\s+de\s+(\d{4})(?:\D|$)", body, re.IGNORECASE)
    if m:
        try:
            return int(m.group(2)), MES[m.group(1).lower()]
        except KeyError:
            pass

    # Fallback: <mes> de <año> con asegura de no estar en una nota al pie (ej. "mayo de 20261/")
    m = re.search(r"\b(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s+de\s+(\d{4})(?:\D|$)", body, re.IGNORECASE)
    if m:
        try:
            return int(m.group(2)), MES[m.group(1).lower()]
        except KeyError:
            pass
    return None


def _extract_pub_date(text: str) -> tuple[int, int, int] | None:
    m = re.search(r"(\d{1,2})\s+de\s+([a-zA-Záéíóúñ]+)\s+de\s+(\d{4})", text, re.IGNORECASE)
    if not m:
        return None
    try:
        day, month_name, year = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        return year, MES[month_name], day
    except (KeyError, ValueError):
        return None


def _pdf_text_first_page(pdf_bytes: bytes) -> tuple[str, list[list[str]]]:
    if pdfplumber is None:
        return "", []
    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        page = pdf.pages[0]
        return page.extract_text() or "", [list(row) for row in (page.extract_tables() or [])]


def _pdf_page_tables(pdf_bytes: bytes, page_index: int) -> list[list[list[str]]]:
    if pdfplumber is None:
        return []
    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        if page_index >= len(pdf.pages):
            return []
        return [list(row) for row in (pdf.pages[page_index].extract_tables() or [])]


def _pdf_page_text(pdf_bytes: bytes, page_index: int) -> str:
    """Extrae el texto plano de una página del PDF."""
    if pdfplumber is None:
        return ""
    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        if page_index >= len(pdf.pages):
            return ""
        return pdf.pages[page_index].extract_text() or ""


def _available_issues(kind: str, start_year: int, end_year: int, max_count: int = 200,
                      months: tuple[int, ...] | None = None, *,
                      cached_urls=()) -> list[tuple[int, int, str]]:
    """Descubre qué boletines existen en el rango de años, de los más recientes a los más antiguos.

    El parámetro `months` permite restringir la búsqueda a ciertos meses (útil para boletines
    trimestrales como PIBT: febrero, mayo, agosto, noviembre).
    """
    def available(url):
        if url in cached_urls:
            return True
        time.sleep(0.5)
        return _head_ok(url)

    found = []
    templates = BULLETIN_URLS[kind]
    if isinstance(templates, str):
        templates = [templates]
    month_iter = reversed(months) if months is not None else range(12, 0, -1)
    for year in range(end_year, start_year - 1, -1):
        for mm in month_iter:
            if len(found) >= max_count:
                break
            for url_tmpl in templates:
                url = url_tmpl.format(year=year, mm=f"{mm:02d}")
                if available(url):
                    found.append((year, mm, url))
                    break
            else:
                # El boletín de enero de 2023 publicó el 4T-2022 con el año
                # de referencia en el nombre (pib_eo2022_01.pdf) en lugar del
                # año de publicación.
                if kind == "EOPIBT" and mm == 1:
                    url = f"https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/pib_eo/pib_eo{year - 1}_{mm:02d}.pdf"
                    if available(url):
                        found.append((year, mm, url))
        if months is not None:
            month_iter = reversed(months)
    return found


def _ioae_month_year(pdf_bytes: bytes, ref_month: int, pub_year: int, pub_month: int) -> tuple[int, int]:
    """Para IOAE el boletín publica 1 o 2 meses después del mes de referencia."""
    return _month_year(pub_year, pub_month, ref_month)


def _parse_value(text: Any) -> float | None:
    """Parsea un porcentaje de una celda, extrayendo el primer número flotante."""
    if not isinstance(text, str):
        return None
    text = text.replace("%", "").replace("▲", "").replace("▼", "").strip()
    if not text:
        return None
    text = text.replace("(-)", "-")
    text = text.replace("(", "").replace(")", "")
    text = text.replace("−", "-")
    text = text.replace(",", ".")
    text = re.sub(r"\s+", "", text)
    if text == "-" or not text:
        return None
    m = re.search(r"[-+]?\d+(?:\.\d+)?", text)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _parse_pct_lines(text: str) -> list[float | None]:
    if not isinstance(text, str):
        return []
    parts = re.split(r"\r?\n", text)
    return [_parse_value(p) for p in parts]


def _normalize(s: Any) -> str:
    if s is None:
        return ""
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def _detect_periods(cell_text: str) -> list[tuple[int, int]]:
    if not isinstance(cell_text, str):
        return []
    periods = []
    for line in re.split(r"\r?\n", cell_text):
        line = line.strip()
        if not line:
            continue
        m = re.search(r"([a-zA-Záéíóúñ]+)\s+de\s+(\d{4})", line, re.IGNORECASE)
        if m:
            month = MES.get(m.group(1).lower())
            if month:
                periods.append((int(m.group(2)), month))
            continue
        m2 = re.search(r"(\d{4})\s*[/-]\s*(\d{1,2})", line)
        if m2:
            periods.append((int(m2.group(1)), int(m2.group(2))))
            continue
    return periods


def _table_max_value(table: list[list[Any]]) -> float | None:
    """Máximo numérico en las filas de datos, excluyendo columna de periodo."""
    if not table or len(table) < 3:
        return None
    m = None
    for row in table[2:]:
        for c in (row[1:] if len(row) > 1 else row):
            v = _parse_value(str(c) if c is not None else "")
            if v is not None:
                if m is None or v > m:
                    m = v
    return m


def _parse_ioae_table_a(table: list[list[Any]]) -> list[dict[str, Any]]:
    records = []
    current_concept = ""
    for row in table:
        cells = [str(c).strip() if c is not None else "" for c in row]
        if not any(cells):
            continue
        if any("Concepto" in c for c in cells[:2]):
            continue
        if any("Intervalo" in c or "Inferior" in c or "Superior" in c for c in cells[:3]):
            continue
        first = cells[0].lower()
        if first:
            if "igae" in first:
                current_concept = "IGAE"
            elif "secundaria" in first:
                current_concept = "Secundarias"
            elif "terciaria" in first:
                current_concept = "Terciarias"
        month = None
        for c in cells:
            cl = c.lower().strip()
            if cl in MES:
                month = MES[cl]
                break
        if month is None:
            continue
        nums = [_parse_value(c) for c in cells if _parse_value(c) is not None]
        if not nums:
            continue
        records.append({
            "concept": current_concept,
            "month": month,
            "point": nums[0],
            "lower": nums[1] if len(nums) > 1 else None,
            "upper": nums[2] if len(nums) > 2 else None,
        })
    return records


def _parse_ioae_table_b(table: list[list[Any]], pub_year: int, pub_month: int) -> list[dict[str, Any]]:
    if not table or len(table) < 3:
        return []
    data = [str(c) if c is not None else "" for c in table[2]]

    periods = _detect_periods(data[0])
    if not periods:
        return []
    n = len(periods)

    groups = [
        ("IGAE", 1, 2, 3),
        ("Secundarias", 4, 5, 6),
        ("Terciarias", 7, 8, 9),
    ]
    records = []

    def _get_val(vals: list[float | None], idx: int, n: int) -> float | None:
        if not vals:
            return None
        if len(vals) >= n:
            return vals[idx] if idx < len(vals) else None
        if len(vals) == 1:
            return vals[0] if idx == n - 1 else None
        return None

    for i, (year, month) in enumerate(periods):
        for concept, lo_col, pt_col, hi_col in groups:
            if pt_col >= len(data):
                continue
            pts = _parse_pct_lines(data[pt_col])
            los = _parse_pct_lines(data[lo_col]) if lo_col < len(data) else []
            his = _parse_pct_lines(data[hi_col]) if hi_col < len(data) else []
            point = _get_val(pts, i, n)
            lower = _get_val(los, i, n)
            upper = _get_val(his, i, n)
            if point is not None:
                records.append({
                    "concept": concept,
                    "month": month,
                    "point": point,
                    "lower": lower,
                    "upper": upper,
                    "year_hint": year,
                })
    return records


def _classify_tables(page_text: str, tables: list[list[list[Any]]], page_index: int) -> list[str | None]:
    text = re.sub(r"\s+", " ", page_text).lower()
    cuadros = re.findall(r"cuadro\s+(\d+)", text)
    if len(cuadros) == len(tables):
        mapping = {"1": "anual", "2": "mensual", "3": "index"}
        return [mapping.get(c, None) for c in cuadros]

    has_mensual = bool(re.search(r"respecto\s+al\s+mes\s+anterior|tasa\s+mensual|variación\s+porcentual\s+mensual", text))
    has_anual = bool(re.search(r"mismo\s+mes\s+del\s+año\s+anterior|a\s+tasa\s+anual", text))
    has_index = bool(re.search(r"índice\s+\(base\s+201\d=100\)", text))

    types = []
    for table in tables:
        if not table or len(table) < 3:
            types.append(None)
            continue
        mval = _table_max_value(table)
        if mval is not None and mval > 50:
            types.append("index")
            continue
        if len(tables) == 1:
            if has_mensual and not has_anual:
                types.append("mensual")
            elif has_anual and not has_mensual:
                types.append("anual")
            elif page_index == 0:
                types.append("anual")
            elif page_index == 1:
                types.append("mensual")
            else:
                types.append("index")
        else:
            if has_index and mval is not None and mval > 50:
                types.append("index")
            elif page_index == 0:
                types.append("anual")
            elif has_mensual:
                types.append("mensual")
            elif has_anual:
                types.append("anual")
            else:
                types.append("mensual" if page_index == 1 else "index")
    return types


_MESES_CORTO = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _format_pub_date_short(pub_date: tuple[int, int, int] | None) -> str | None:
    if not pub_date:
        return None
    year, month, day = pub_date
    if 1 <= month <= 12:
        return f"{day} {_MESES_CORTO[month - 1]} {year}"
    return None


def _extract_caracter(text: str) -> str:
    t = text.lower()
    if "revisado" in t or "revisión" in t:
        return "revisado"
    if "preliminar" in t:
        return "preliminar"
    return "estimado"


def _parse_ioae(pdf_bytes: bytes, pub_date: tuple[int, int, int] | None) -> dict[str, list[dict]] | None:
    """Extrae nowcast anual/mensual del IGAE y actividades secundarias/terciarias
    con intervalos de confianza del boletín IOAE.
    """
    if pdfplumber is None:
        return None
    if not pub_date:
        return None
    pub_year, pub_month, _ = pub_date

    page0_text = _pdf_page_text(pdf_bytes, 0) or ""
    caracter = _extract_caracter(page0_text)

    records_by_type = {"anual": [], "mensual": []}

    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        for page_index, page in enumerate(pdf.pages[:4]):
            text = page.extract_text() or ""
            tables = [list(row) for row in (page.extract_tables() or [])]
            types = _classify_tables(text, tables, page_index)
            for table, table_type in zip(tables, types):
                if table_type not in ("anual", "mensual"):
                    continue
                if not table:
                    continue
                first_row = [str(c).strip() if c is not None else "" for c in table[0]]
                first_norm = [_normalize(c) for c in first_row]
                if any("periodo de referencia" in c or "mes de referencia" in c for c in first_norm[:2]):
                    recs = _parse_ioae_table_b(table, pub_year, pub_month)
                elif any("concepto" in c for c in first_norm[:2]):
                    recs = _parse_ioae_table_a(table)
                else:
                    continue
                records_by_type[table_type].extend(recs)

    out: dict[str, list[dict]] = {
        "igae_anual": [], "igae_anual_lower": [], "igae_anual_upper": [],
        "igae_mensual": [],
        "sec_anual": [], "sec_anual_lower": [], "sec_anual_upper": [],
        "ter_anual": [], "ter_anual_lower": [], "ter_anual_upper": [],
    }

    seen = set()
    for table_type, recs in records_by_type.items():
        for r in recs:
            month = r["month"]
            year = r.get("year_hint")
            if year is None:
                year, _ = _month_year(pub_year, pub_month, month)
            ym = f"{year:04d}-{month:02d}"
            period = inegi.ym_to_label(ym, 8)

            point = round(r["point"] / 100.0, 6) if r["point"] is not None else None
            lower = round(r["lower"] / 100.0, 6) if r["lower"] is not None else None
            upper = round(r["upper"] / 100.0, 6) if r["upper"] is not None else None

            def _append_value(key: str, value: float | None):
                if value is None:
                    return
                if (key, ym) in seen:
                    return
                seen.add((key, ym))
                out[key].append({"ym": ym, "value": value, "period": period})

            if table_type == "anual":
                if r["concept"] == "IGAE":
                    _append_value("igae_anual", point)
                    _append_value("igae_anual_lower", lower)
                    _append_value("igae_anual_upper", upper)
                elif r["concept"] == "Secundarias":
                    _append_value("sec_anual", point)
                    _append_value("sec_anual_lower", lower)
                    _append_value("sec_anual_upper", upper)
                elif r["concept"] == "Terciarias":
                    _append_value("ter_anual", point)
                    _append_value("ter_anual_lower", lower)
                    _append_value("ter_anual_upper", upper)
            else:
                if r["concept"] == "IGAE":
                    _append_value("igae_mensual", point)

    if not any(out.values()):
        return None

    latest_ym = None
    for obs in out.values():
        for o in obs:
            if latest_ym is None or o["ym"] > latest_ym:
                latest_ym = o["ym"]
    latest_period = inegi.ym_to_label(latest_ym, 8) if latest_ym else ""

    pub_date_str = _format_pub_date_short(pub_date)
    if pub_date_str:
        out["pub_date"] = [{"ym": latest_ym, "value": pub_date_str, "period": latest_period}]
    out["caracter"] = [{"ym": latest_ym, "value": caracter, "period": latest_period}]
    out["igae_observado"] = []
    return out


def _parse_imcp_imfbcf(kind: str, pdf_bytes: bytes, pub_date: tuple[int, int, int] | None) -> dict[str, list[dict]] | None:
    """Extrae índice, variación mensual y variación anual de la portada.

    Funciona para CONSUMO, IMFBCF y IGAE. El boletín expone tres cuadros
    compactos: índice, variación mensual y variación anual. Sólo se retorna
    el índice cuando tiene sentido para el indicador (CONSUMO/IMFBCF). Para
    IGAE el nivel proviene de la serie BIE, por lo que se ignoran los índices
    desestacionalizados del boletín.
    """
    pub_year, pub_month, _ = pub_date or (None, None, None)
    if pub_year is None:
        return None

    text, tables = _pdf_text_first_page(pdf_bytes)

    # El mes/año de referencia suele estar en una frase como "en abril de 2026"
    data_year_month = _extract_data_month(text)
    if data_year_month is None:
        # Fallback: tomar el primer mes que aparezca en el texto y ajustar el año
        months = [m.lower() for m in re.findall(
            r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)",
            text.lower())]
        month = MES.get(months[0]) if months else None
        if month is None:
            return None
        data_year, month = _month_year(pub_year, pub_month, month)
        data_year_month = (data_year, month)
    year, month = data_year_month
    ym = f"{year:04d}-{month:02d}"
    period = inegi.ym_to_label(ym, 8)

    index_table = mensual_table = anual_table = None
    for table in tables:
        flat = " ".join(c for row in table for c in (row or []) if c).replace("\n", " ")
        if kind == "CONSUMO" and ("Consumo" in flat and "privado" in flat and "índice 2018" in flat):
            index_table = table
        if kind == "IMFBCF" and ("Inversión" in flat and "índice 2018" in flat):
            index_table = table
        if kind == "IGAE" and ("IGAE" in flat and "índice 2018" in flat):
            index_table = table
        if kind == "IMAI" and ("Actividad industrial" in flat and "índice 2018" in flat):
            index_table = table
        if "Variación" in flat and "mensual" in flat:
            mensual_table = table
        if "Variación" in flat and "anual" in flat:
            anual_table = table
        if (index_table or kind == "IGAE") and mensual_table and anual_table:
            break

    out: dict[str, list[dict]] = {}

    if mensual_table is None or anual_table is None:
        return None

    mensual_value = next((_parse_pct(c) for row in mensual_table for c in row if _parse_pct(c) is not None), None)
    anual_value = next((_parse_pct(c) for row in anual_table for c in row if _parse_pct(c) is not None), None)
    if mensual_value is None or anual_value is None:
        return None

    if kind in ("CONSUMO", "IMFBCF", "IMAI"):
        if index_table is None:
            return None
        index_value = next((_parse_index(c) for row in index_table for c in row if _parse_index(c) is not None), None)
        if index_value is None:
            return None
        out["index"] = [{"ym": ym, "value": index_value, "period": period}]

    out["mensual"] = [{"ym": ym, "value": mensual_value / 100.0, "period": period}]
    out["anual"] = [{"ym": ym, "value": anual_value / 100.0, "period": period}]
    if kind == "CONSUMO":
        out.update(_parse_consumo_components(pdf_bytes, ym, period))
    elif kind == "IMFBCF":
        out.update(_parse_imfbcf_components(pdf_bytes, ym, period))
    return out


def _parse_consumo_components(pdf_bytes: bytes, ym: str, period: str) -> dict[str, list[dict]]:
    """Extrae las variaciones mensuales y anuales por componente del IMCP.

    Página 2 (índice 1): Cuadro 1 con cifras desestacionalizadas.
    Página 3 (índice 2): Cuadro 2 con cifras originales (anual y acumulado ene-mes).
    """
    out: dict[str, list[dict]] = {}
    text2 = _pdf_page_text(pdf_bytes, 1)
    text3 = _pdf_page_text(pdf_bytes, 2)

    def _value(v):
        if v is None:
            return []
        return [{"ym": ym, "value": v, "period": period}]

    def _extract_rows(text: str) -> list[tuple[str, float | None, float | None]]:
        rows: list[tuple[str, float | None, float | None]] = []
        for line in (text or "").splitlines():
            line = line.strip()
            if not line:
                continue
            m = re.match(r"^(.+?)\s+(-?\d+\.\d+|NA|−)\s+(-?\d+\.\d+|NA|−)$", line)
            if not m:
                continue
            label = re.sub(r"\d+/$", "", m.group(1).strip()).strip()
            v1 = _parse_pct(m.group(2))
            v2 = _parse_pct(m.group(3))
            rows.append((label, v1, v2))
        return rows

    p2 = _extract_rows(text2)
    last_origin = None
    for label, v_mensual, v_anual in p2:
        if label in ("Consumo privado",):
            out.setdefault("total_mensual", _value(v_mensual / 100.0 if v_mensual is not None else None))
            out.setdefault("total_anual_desest", _value(v_anual / 100.0 if v_anual is not None else None))
            last_origin = "total"
        elif label == "Nacional":
            out.setdefault("nacional_mensual", _value(v_mensual / 100.0 if v_mensual is not None else None))
            out.setdefault("nacional_anual_desest", _value(v_anual / 100.0 if v_anual is not None else None))
            last_origin = "nacional"
        elif label == "Importado":
            out.setdefault("importado_mensual", _value(v_mensual / 100.0 if v_mensual is not None else None))
            out.setdefault("importado_anual_desest", _value(v_anual / 100.0 if v_anual is not None else None))
            last_origin = "importado"
        elif label == "Bienes":
            if last_origin == "nacional":
                out.setdefault("bienes_mensual", _value(v_mensual / 100.0 if v_mensual is not None else None))
                out.setdefault("bienes_anual_desest", _value(v_anual / 100.0 if v_anual is not None else None))
            elif last_origin == "importado":
                out.setdefault("bienes_importados_mensual", _value(v_mensual / 100.0 if v_mensual is not None else None))
                out.setdefault("bienes_importados_anual_desest", _value(v_anual / 100.0 if v_anual is not None else None))
        elif label == "Servicios" and last_origin == "nacional":
            out.setdefault("servicios_mensual", _value(v_mensual / 100.0 if v_mensual is not None else None))
            out.setdefault("servicios_anual_desest", _value(v_anual / 100.0 if v_anual is not None else None))

    p3 = _extract_rows(text3)
    last_origin = None
    last_bienes_origin = None
    for label, v_anual, v_acum in p3:
        v_anual_frac = v_anual / 100.0 if v_anual is not None else None
        v_acum_frac = v_acum / 100.0 if v_acum is not None else None
        if label == "Consumo privado":
            out.setdefault("total_anual_original", _value(v_anual_frac))
            out.setdefault("total_acumulado", _value(v_acum_frac))
            last_origin = "total"
            last_bienes_origin = None
        elif label == "Nacional":
            out.setdefault("nacional_anual_original", _value(v_anual_frac))
            out.setdefault("nacional_acumulado", _value(v_acum_frac))
            last_origin = "nacional"
            last_bienes_origin = None
        elif label == "Bienes":
            if last_origin == "nacional":
                out.setdefault("bienes_anual_original", _value(v_anual_frac))
                out.setdefault("bienes_acumulado", _value(v_acum_frac))
                last_bienes_origin = "nacional"
            elif last_origin == "importado":
                out.setdefault("bienes_importados_anual_original", _value(v_anual_frac))
                out.setdefault("bienes_importados_acumulado", _value(v_acum_frac))
                last_bienes_origin = "importado"
        elif label == "Servicios" and last_origin == "nacional":
            out.setdefault("servicios_anual_original", _value(v_anual_frac))
            out.setdefault("servicios_acumulado", _value(v_acum_frac))
            last_bienes_origin = None
        elif label == "Importado":
            out.setdefault("importado_anual_original", _value(v_anual_frac))
            out.setdefault("importado_acumulado", _value(v_acum_frac))
            last_origin = "importado"
            last_bienes_origin = None
        elif label == "Duradero":
            if last_bienes_origin == "nacional":
                out.setdefault("duradero_anual_original", _value(v_anual_frac))
                out.setdefault("duradero_acumulado", _value(v_acum_frac))
            elif last_bienes_origin == "importado":
                out.setdefault("duradero_importado_anual_original", _value(v_anual_frac))
                out.setdefault("duradero_importado_acumulado", _value(v_acum_frac))
        elif label == "Semi duradero":
            if last_bienes_origin == "nacional":
                out.setdefault("semi_duradero_anual_original", _value(v_anual_frac))
                out.setdefault("semi_duradero_acumulado", _value(v_acum_frac))
            elif last_bienes_origin == "importado":
                out.setdefault("semi_duradero_importado_anual_original", _value(v_anual_frac))
                out.setdefault("semi_duradero_importado_acumulado", _value(v_acum_frac))
        elif label == "No duradero":
            if last_bienes_origin == "nacional":
                out.setdefault("no_duradero_anual_original", _value(v_anual_frac))
                out.setdefault("no_duradero_acumulado", _value(v_acum_frac))
            elif last_bienes_origin == "importado":
                out.setdefault("no_duradero_importado_anual_original", _value(v_anual_frac))
                out.setdefault("no_duradero_importado_acumulado", _value(v_acum_frac))

    return out


def _parse_imfbcf_components(pdf_bytes: bytes, ym: str, period: str) -> dict[str, list[dict]]:
    """Extrae variaciones por componente del IMFBCF desde los Cuadros 1 y 2.

    Página 2 (índice 1): Cuadro 1, cifras desestacionalizadas (var. mensual y anual).
    Página 3 (índice 2): Cuadro 2, cifras originales (var. anual y acumulado ene-mes).
    """
    out: dict[str, list[dict]] = {}
    page1_tables = _pdf_page_tables(pdf_bytes, 1)
    page2_tables = _pdf_page_tables(pdf_bytes, 2)

    def _value(v: float | None) -> list[dict]:
        if v is None:
            return []
        return [{"ym": ym, "value": v, "period": period}]

    # ---- Cuadro 1: cifras desestacionalizadas ----
    rows1: list[tuple[str, float | None, float | None]] = []
    for table in page1_tables or []:
        for row in table:
            if not row:
                continue
            cells = [c.strip() if c else "" for c in row]
            if len(cells) < 3:
                continue
            label = cells[0]
            if not label or any(x in label.lower() for x in ("inversión", "bien y origen", "respecto a")):
                continue
            vals = [_parse_pct(c) for c in cells[1:] if c]
            if len(vals) >= 2:
                rows1.append((label, vals[0], vals[1]))
            elif len(vals) == 1:
                rows1.append((label, None, vals[0]))

    last_origin = None
    for label, v_mensual, v_anual in rows1:
        vm = v_mensual / 100.0 if v_mensual is not None else None
        va = v_anual / 100.0 if v_anual is not None else None
        if label == "Formación bruta de capital fijo":
            last_origin = None
        elif label == "Construcción":
            out.setdefault("construccion_mensual", _value(vm))
            out.setdefault("construccion_anual_desest", _value(va))
        elif label == "Residencial":
            out.setdefault("residencial_anual_desest", _value(va))
        elif label == "No residencial":
            out.setdefault("no_residencial_anual_desest", _value(va))
        elif label == "Maquinaria y equipo":
            out.setdefault("mye_mensual", _value(vm))
            out.setdefault("mye_anual_desest", _value(va))
        elif label == "Nacional":
            last_origin = "nacional"
            out.setdefault("nacional_anual_desest", _value(va))
        elif label == "Importado":
            last_origin = "importado"
            out.setdefault("importado_anual_desest", _value(va))
        elif label == "Equipo de transporte":
            if last_origin == "nacional":
                out.setdefault("eq_transporte_nac_anual_desest", _value(va))
            elif last_origin == "importado":
                out.setdefault("eq_transporte_imp_anual_desest", _value(va))
        elif label == "Maquinaria, equipo y otros bienes":
            if last_origin == "nacional":
                out.setdefault("mye_otros_nac_anual_desest", _value(va))
            elif last_origin == "importado":
                out.setdefault("mye_otros_imp_anual_desest", _value(va))

    # ---- Cuadro 2: cifras originales (anual y acumulado ene-mes) ----
    rows2: list[tuple[str, float | None, float | None]] = []
    for table in page2_tables or []:
        for row in table:
            if not row:
                continue
            cells = [c.strip() if c else "" for c in row]
            if len(cells) < 3:
                continue
            label = cells[0]
            if not label or any(x in label.lower() for x in ("inversión", "bien y origen", "comprador", "público", "privado", "sector")):
                continue
            vals = [_parse_pct(c) for c in cells[1:] if c]
            if len(vals) >= 2:
                rows2.append((label, vals[0], vals[1]))
            elif len(vals) == 1:
                rows2.append((label, None, vals[0]))

    seen_total = False
    last_origin = None
    for label, v_anual, v_acum in rows2:
        va = v_anual / 100.0 if v_anual is not None else None
        vac = v_acum / 100.0 if v_acum is not None else None
        if label == "Formación bruta de capital fijo":
            if seen_total:
                continue
            seen_total = True
            out.setdefault("total_anual_original", _value(va))
            out.setdefault("total_acumulado", _value(vac))
            last_origin = "total"
        elif label == "Construcción":
            out.setdefault("construccion_anual_original", _value(va))
            out.setdefault("construccion_acumulado", _value(vac))
            last_origin = "construccion"
        elif label == "Residencial":
            out.setdefault("residencial_anual_original", _value(va))
            out.setdefault("residencial_acumulado", _value(vac))
        elif label == "No residencial":
            out.setdefault("no_residencial_anual_original", _value(va))
            out.setdefault("no_residencial_acumulado", _value(vac))
        elif label == "Maquinaria y equipo":
            out.setdefault("mye_anual_original", _value(va))
            out.setdefault("mye_acumulado", _value(vac))
            last_origin = "mye"
        elif label == "Nacional":
            last_origin = "nacional"
        elif label == "Importado":
            last_origin = "importado"

    return out

def _parse_imai_bulletin(pdf_bytes: bytes, pub_date: tuple[int, int, int] | None) -> dict[str, list[dict]] | None:
    """Extrae del boletín IMAI: nivel, variaciones, anual original, acumulado y
    variaciones anuales desestacionalizadas de los cuatro sectores.

    Página 1 (índice 0): resumen + Cuadro 1 con componentes (desest. mensual/anual).
    Página 4 (índice 3): Cuadro 2 con variaciones anuales y acumuladas en cifras
    originales.
    """
    pub_year, pub_month, _ = pub_date or (None, None, None)
    if pub_year is None:
        return None

    text = _pdf_page_text(pdf_bytes, 0) or ""
    data_year_month = _extract_data_month(text) or _extract_ref_period(text)
    if data_year_month is None:
        return None
    year, month = data_year_month
    ym = f"{year:04d}-{month:02d}"
    period = inegi.ym_to_label(ym, 8)

    # 1) Nivel, mensual y anual del agregado desde la portada.
    page0_tables = _pdf_page_tables(pdf_bytes, 0)
    index_table = mensual_table = anual_table = None
    for table in page0_tables:
        flat = " ".join(c for row in table for c in (row or []) if c).replace("\n", " ")
        if ("Actividad industrial" in flat and "índice 2018" in flat) or ("industrial" in flat and "índice 2018" in flat):
            index_table = table
        if "Variación" in flat and "mensual" in flat:
            mensual_table = table
        if "Variación" in flat and "anual" in flat:
            anual_table = table

    index_value = next((_parse_index(c) for row in (index_table or []) for c in row if _parse_index(c) is not None), None)
    mensual_value = next((_parse_pct(c) for row in (mensual_table or []) for c in row if _parse_pct(c) is not None), None)
    anual_value = next((_parse_pct(c) for row in (anual_table or []) for c in row if _parse_pct(c) is not None), None)

    if mensual_value is None or anual_value is None or index_value is None:
        return None

    out: dict[str, list[dict]] = {
        "index": [{"ym": ym, "value": index_value, "period": period}],
        "mensual": [{"ym": ym, "value": mensual_value / 100.0, "period": period}],
        "anual": [{"ym": ym, "value": anual_value / 100.0, "period": period}],
    }

    # 2) Componentes del Cuadro 1 (página 2, índice 1).
    page1_tables = _pdf_page_tables(pdf_bytes, 1)
    comp_map = {
        "minería": 10,
        "energía": 11,
        "construcción": 12,
        "manufactureras": 13,
    }
    comp_values_anual: dict[str, float] = {}
    comp_values_mensual: dict[str, float] = {}
    for table in page1_tables:
        for row in table:
            # La etiqueta puede estar en la primera o segunda columna por celdas combinadas.
            label = ""
            for c in row[:2]:
                if c:
                    label = c.strip().lower()
                    break
            # Cuadro 1 publica mensual y anual desestacionalizadas; la primera
            # columna de porcentajes es la mensual y la segunda la anual.
            pcts = [_parse_pct(c) for c in row[2:] if c and _parse_pct(c) is not None]
            if len(pcts) >= 1:
                for key in ("minería", "energía", "construcción", "manufactureras"):
                    if key in label and key not in comp_values_mensual:
                        comp_values_mensual[key] = pcts[0] / 100.0
                        if len(pcts) >= 2:
                            comp_values_anual[key] = pcts[-1] / 100.0

    for key, col in comp_map.items():
        if key in comp_values_anual:
            out[key] = [{"ym": ym, "value": comp_values_anual[key], "period": period}]
        if key in comp_values_mensual:
            out[f"{key}_mensual"] = [{"ym": ym, "value": comp_values_mensual[key], "period": period}]

    # 3) Anual original y acumulado del Cuadro 2 (página 4, índice 3).
    page4_tables = _pdf_page_tables(pdf_bytes, 3)
    orig_anual = acumulado = None
    for table in page4_tables:
        for row in table:
            label = (row[0] or "").strip().lower() if row and len(row) > 0 else ""
            if "actividad industrial" in label and "sectores" not in label:
                nums = [_parse_pct(c) for c in row[1:] if c and _parse_pct(c) is not None]
                if len(nums) >= 2:
                    orig_anual = nums[0] / 100.0
                    acumulado = nums[1] / 100.0
                    break
        if orig_anual is not None:
            break

    if orig_anual is not None:
        out["original_anual"] = [{"ym": ym, "value": orig_anual, "period": period}]
    if acumulado is not None:
        out["acumulado"] = [{"ym": ym, "value": acumulado, "period": period}]

    return out


# Regex para el boletín EMIM.
_EMIM_CUADRO2_CODE_RE = re.compile(r"\b(3\d{2})\b")
_EMIM_CUADRO2_TOTAL_RE = re.compile(r"\b31[-–]33\b")
_EMIM_EXCLUDE_CODES = {"318", "319", "320"}


def _emim_is_num(cell) -> bool:
    """Verifica si una celda de tabla representa un valor numérico."""
    if cell is None:
        return False
    s = (cell if isinstance(cell, str) else str(cell)).strip()
    s = s.replace("\u2212", "-").replace(",", ".")
    s = s.replace("▲", "").replace("▼", "")
    if not s or s == "-":
        return False
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def _emim_to_float(cell) -> float | None:
    """Convierte una celda a float, normalizando signos."""
    if cell is None:
        return None
    s = (cell if isinstance(cell, str) else str(cell)).strip()
    s = s.replace("\u2212", "-").replace(",", ".")
    s = s.replace("▲", "").replace("▼", "")
    if not s or s == "-":
        return None
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _emim_parse_pct(cell) -> float | None:
    """Convierte un porcentaje del boletín a fracción."""
    v = _parse_pct(cell)
    return v / 100.0 if v is not None else None


def _emim_ref_period(pdf_bytes: bytes) -> tuple[int, int] | None:
    """Periodo de referencia del boletín (portada o Cuadro 2)."""
    for page_index in (0, 3):
        text = _pdf_page_text(pdf_bytes, page_index)
        if not text:
            continue
        data_year_month = _extract_data_month(text)
        if data_year_month is not None:
            return data_year_month
    return None


def _emim_ref_period_fallback(pdf_bytes: bytes, pub_year: int,
                              pub_month: int) -> tuple[int, int] | None:
    """Usa el primer mes encontrado en la portada y la fecha de publicación."""
    text = _pdf_page_text(pdf_bytes, 0)
    if not text:
        return None
    months = re.findall(
        r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)",
        text.lower())
    if not months:
        return None
    month = MES.get(months[0])
    if month is None:
        return None
    return _month_year(pub_year, pub_month, month)


def _emim_find_cuadro1_table(tables: list[list[list[str]]]) -> list[list[str]] | None:
    """Elige la tabla del Cuadro 1 con los indicadores agregados."""
    for t in tables:
        for r in t:
            text = " ".join(c for c in r if c and c.strip()).lower()
            if "volumen físico de la producción" in text:
                return t
    return None


def _parse_emim_cuadro1(pdf_bytes: bytes) -> dict[str, dict[str, float]]:
    """Extrae del Cuadro 1 las variaciones mensuales y anuales desestacionalizadas.

    Retorna {variable: {mensual, anual}} en escala fraccionaria.
    """
    tables = _pdf_page_tables(pdf_bytes, 2)
    table = _emim_find_cuadro1_table(tables)
    if table is None and tables:
        # Fallback: buscar en cualquier página con la marca Cuadro 1.
        for i in (1, 2, 3, 4):
            for t in _pdf_page_tables(pdf_bytes, i):
                if any("volumen físico de la producción" in " ".join(c for c in r if c).lower()
                       for r in t):
                    table = t
                    break
            if table is not None:
                break

    out: dict[str, dict[str, float]] = {}
    if not table:
        return out

    labels = [
        ("produccion", "volumen físico de la producción"),
        ("personal", "personal ocupado total"),
        ("horas", "horas trabajadas por el personal ocupado total"),
        ("remuneraciones", "remuneraciones medias reales pagadas"),
    ]

    for r in table:
        text = " ".join(c for c in r if c and c.strip()).lower()
        text = re.sub(r"\s+", " ", text).replace("1/", "")
        nums = [_emim_to_float(c) for c in r if _emim_is_num(c)]
        if len(nums) < 2:
            continue
        for key, pat in sorted(labels, key=lambda x: -len(x[1])):
            if pat in text and key not in out:
                out[key] = {"mensual": nums[0] / 100.0, "anual": nums[1] / 100.0}
                break
    return out


def _emim_pop_code(label: str, nums: list[str]) -> tuple[str | None, str, list[str]]:
    """Separa el código SCIAN del nombre y los 8 valores del Cuadro 2."""
    # Total de industrias manufactureras.
    m = _EMIM_CUADRO2_TOTAL_RE.search(label)
    if m:
        code = "31-33"
        name = re.sub(r"\s+", " ", label[:m.start()] + label[m.end():]).strip()
        return code, name, nums

    # Código 3 dígitos dentro del nombre.
    m = _EMIM_CUADRO2_CODE_RE.search(label)
    if m and m.group(1) not in _EMIM_EXCLUDE_CODES:
        code = m.group(1)
        name = re.sub(r"\s+", " ", label[:m.start()] + label[m.end():]).strip()
        return code, name, nums

    # Código como primer valor numérico.
    if nums:
        first = nums[0].strip()
        if _EMIM_CUADRO2_CODE_RE.match(first) and first not in _EMIM_EXCLUDE_CODES:
            return first, label, nums[1:]

    return None, label, nums


def _parse_emim_cuadro2(pdf_bytes: bytes) -> tuple[dict[str, float] | None, dict[str, dict]]:
    """Extrae del Cuadro 2 el total y el desglose por subsector.

    Retorna (total, subsectores). total es un dict con los 8 valores agregados;
    subsectores es {código: {nombre, ...}}. Las variaciones anuales originales
    se devuelven como fracciones.
    """
    tables = _pdf_page_tables(pdf_bytes, 3)
    if not tables:
        return None, {}

    table = tables[0]
    # Buscar la primera fila de datos (la que contiene '31-33' o datos numéricos).
    start = 0
    for i, r in enumerate(table):
        if any("31" in (c or "") and "33" in (c or "") for c in r):
            start = i
            break
        nums = [c for c in r if _emim_is_num(c)]
        if len(nums) >= 8:
            start = i
            break

    total: dict[str, float] | None = None
    subsectores: dict[str, dict] = {}
    current: dict | None = None

    for r in table[start:]:
        texts = [c.strip() for c in r if c and c.strip() and not _emim_is_num(c)]
        nums = [c for c in r if _emim_is_num(c)]
        if len(nums) >= 8:
            if current:
                label = " ".join(current["parts"]).replace("\n", " ")
                code, name, vals = _emim_pop_code(label, current["nums"])
                if code == "31-33" and len(vals) == 8:
                    total = _emim_build_total(vals)
                elif code and len(vals) == 8:
                    subsectores[code] = _emim_build_subsector(code, name, vals)
            current = {"parts": texts, "nums": nums}
        elif current and texts:
            current["parts"].extend(texts)

    if current:
        label = " ".join(current["parts"]).replace("\n", " ")
        code, name, vals = _emim_pop_code(label, current["nums"])
        if code == "31-33" and len(vals) == 8:
            total = _emim_build_total(vals)
        elif code and len(vals) == 8:
            subsectores[code] = _emim_build_subsector(code, name, vals)

    return total, subsectores


def _emim_build_total(vals: list[str]) -> dict[str, float]:
    """Construye el dict del total del Cuadro 2."""
    v = [_emim_to_float(x) for x in vals]
    return {
        "produccion_index": v[0],
        "produccion_anual_orig": _emim_parse_pct(vals[1]),
        "personal_index": v[2],
        "personal_anual_orig": _emim_parse_pct(vals[3]),
        "horas_index": v[4],
        "horas_anual_orig": _emim_parse_pct(vals[5]),
        "remuneraciones_index": v[6],
        "remuneraciones_anual_orig": _emim_parse_pct(vals[7]),
    }


def _emim_build_subsector(code: str, name: str, vals: list[str]) -> dict:
    """Construye el dict de un subsector del Cuadro 2."""
    v = [_emim_to_float(x) for x in vals]
    return {
        "nombre": name,
        "produccion_index": v[0],
        "produccion_anual": _emim_parse_pct(vals[1]),
        "personal_index": v[2],
        "personal_anual": _emim_parse_pct(vals[3]),
        "horas_index": v[4],
        "horas_anual": _emim_parse_pct(vals[5]),
        "remuneraciones_index": v[6],
        "remuneraciones_anual": _emim_parse_pct(vals[7]),
    }


def _parse_emim(pdf_bytes: bytes, pub_date: tuple[int, int, int] | None) -> dict[str, Any] | None:
    """Extrae del boletín EMIM las cuatro dimensiones: producción, personal,
    horas trabajadas y remuneraciones medias reales.

    Fuentes dentro del boletín:
      - Cuadro 1 (cifras desestacionalizadas): variación mensual y anual
        oficial de las cuatro variables.
      - Cuadro 2 (cifras originales): índice 2018=100 y variación anual original
        de las cuatro variables, desglosado por subsector (311-339, excepto 318-320).

    Se retornan listas de observaciones para las 18 columnas del indicador y un
    diccionario 'subsectores' con el desglose por subsector.
    """
    pub_year, pub_month, _ = pub_date or (None, None, None)
    if pub_year is None:
        return None

    data_year_month = _emim_ref_period(pdf_bytes)
    if data_year_month is None:
        data_year_month = _emim_ref_period_fallback(pdf_bytes, pub_year, pub_month)
    if data_year_month is None:
        return None

    year, month = data_year_month
    ym = f"{year:04d}-{month:02d}"
    period = inegi.ym_to_label(ym, 8)

    # Cifras desestacionalizadas oficiales (Cuadro 1).
    cuadro1 = _parse_emim_cuadro1(pdf_bytes)
    if not cuadro1:
        return None

    # Cifras originales e índices por subsector (Cuadro 2).
    total, subsectores = _parse_emim_cuadro2(pdf_bytes)

    def _obs(value: float | None) -> list[dict]:
        if value is None:
            return []
        return [{"ym": ym, "value": value, "period": period}]

    out: dict[str, Any] = {
        "produccion_index": _obs(total["produccion_index"] if total else None),
        "produccion_mensual_desest": _obs(cuadro1.get("produccion", {}).get("mensual")),
        "produccion_anual_desest": _obs(cuadro1.get("produccion", {}).get("anual")),
        "produccion_anual_orig": _obs(total["produccion_anual_orig"] if total else None),
        "personal_index": _obs(total["personal_index"] if total else None),
        "personal_mensual_desest": _obs(cuadro1.get("personal", {}).get("mensual")),
        "personal_anual_desest": _obs(cuadro1.get("personal", {}).get("anual")),
        "personal_anual_orig": _obs(total["personal_anual_orig"] if total else None),
        "horas_index": _obs(total["horas_index"] if total else None),
        "horas_mensual_desest": _obs(cuadro1.get("horas", {}).get("mensual")),
        "horas_anual_desest": _obs(cuadro1.get("horas", {}).get("anual")),
        "horas_anual_orig": _obs(total["horas_anual_orig"] if total else None),
        "remuneraciones_index": _obs(total["remuneraciones_index"] if total else None),
        "remuneraciones_mensual_desest": _obs(cuadro1.get("remuneraciones", {}).get("mensual")),
        "remuneraciones_anual_desest": _obs(cuadro1.get("remuneraciones", {}).get("anual")),
        "subsectores": subsectores,
    }
    return out


def _parse_pibt(pdf_bytes: bytes, pub_date: tuple[int, int, int] | None) -> dict[str, dict[str, dict]] | None:
    """Extrae la variación trimestral y anual desestacionalizada del boletín PIBT.

    Utiliza el 'Cuadro 1' del boletín 'Producto Interno Bruto Trimestral a precios
    constantes' (pib_Pconst{year}_{mm}.pdf).  Devuelve un diccionario con la
    variación trimestral (qoq) y anual (yoy) para PIB y actividades económicas.
    """
    if pub_date is None:
        return None
    pub_year, pub_month, _ = pub_date

    # El Cuadro 1 suele estar en la página 2 (índice 1).
    page_text = _pdf_page_text(pdf_bytes, 1)
    tables = _pdf_page_tables(pdf_bytes, 1)
    if not tables:
        return None

    # Identificar trimestre y año de referencia.
    qmap = {
        "primer": 1, "1er": 1, "1o": 1, "1": 1,
        "segundo": 2, "2o": 2, "2": 2,
        "tercer": 3, "3er": 3, "3o": 3, "3": 3,
        "cuarto": 4, "4o": 4, "4": 4,
    }
    ref = re.search(r"al\s+(.+?)\s+trimestre\s+de\s+(\d{4})", page_text, re.IGNORECASE)
    if not ref:
        # Fallback a la primera página.
        page_text = _pdf_page_text(pdf_bytes, 0)
        ref = re.search(r"al\s+(.+?)\s+trimestre\s+de\s+(\d{4})", page_text, re.IGNORECASE)
    if not ref:
        return None
    qraw = ref.group(1).strip().lower().replace("°", "").replace(".", "")
    qraw = re.sub(r"(\d)(er|o)$", r"\1", qraw)
    quarter = qmap.get(qraw)
    if quarter is None:
        return None
    year = int(ref.group(2))
    month = (quarter - 1) * 3 + 1
    ym = f"{year:04d}-{month:02d}"
    period = inegi.ym_to_label(ym, 4)

    # Buscar la tabla que contiene el encabezado del Cuadro 1.
    data: dict[str, dict[str, float]] = {}
    for table in tables:
        if not table or len(table) < 5:
            continue
        for row in table:
            cells = [c.strip() if c else "" for c in row]
            if not any(cells):
                continue
            label = cells[0]
            if label in ("PIB", "Actividades primarias", "Actividades secundarias", "Actividades terciarias"):
                if len(cells) < 3:
                    continue
                qoq = _parse_pct(cells[1])
                yoy = _parse_pct(cells[2])
                if qoq is not None or yoy is not None:
                    data[label] = {}
                    if qoq is not None:
                        data[label]["qoq"] = qoq
                    if yoy is not None:
                        data[label]["yoy"] = yoy
        if data:
            break

    if not data:
        return None

    out: dict[str, dict[str, dict]] = {"qoq": {}, "yoy": {}}
    for label, vals in data.items():
        if "qoq" in vals:
            out["qoq"][label] = {"ym": ym, "value": vals["qoq"] / 100.0, "period": period}
        if "yoy" in vals:
            out["yoy"][label] = {"ym": ym, "value": vals["yoy"] / 100.0, "period": period}

    # Cuadro 2: variación anual por sectores de actividad (1T-26 y revisión).
    out["subsectores"] = _parse_pibt_subsectores(pdf_bytes, year, quarter)
    return out


def _pibt_quarter_column(header: list[list[str]], year: int, quarter: int) -> int | None:
    """Ubica el trimestre bajo su año, separándolo de Anual y meses acumulados."""
    for row in header:
        years = [
            (col, int(match[1])) for col, cell in enumerate(row)
            if (match := re.fullmatch(r"(20\d{2})(?:\s*\d+/)?", (cell or "").strip()))
        ]
        for i, (start, header_year) in enumerate(years):
            if header_year != year:
                continue
            end = years[i + 1][0] if i + 1 < len(years) else len(row)
            matches = {
                col for labels in header for col in range(start, min(end, len(labels)))
                if re.fullmatch(rf"{quarter}\s*\.\s*(?:er|[°ºo])(?:\s*\d+/)?",
                                (labels[col] or "").strip(), flags=re.I)
            }
            if len(matches) == 1:
                return matches.pop()
    return None


def _parse_pibt_subsectores(pdf_bytes: bytes, year: int, quarter: int) -> dict[str, float] | None:
    """Lee la variación anual original del trimestre de referencia del Cuadro 2."""
    if pdfplumber is None:
        return None
    try:
        tables = _pdf_page_tables(pdf_bytes, 3)
    except Exception:  # noqa: BLE001
        return None
    for table in tables or []:
        start = next((i for i, row in enumerate(table)
                      if row and (row[0] or "").strip().lower().startswith("pib total")), None)
        if not start:
            continue
        col = _pibt_quarter_column(table[:start], year, quarter)
        if col is None:
            continue
        data = {}
        label_parts = []
        pending = None
        for row in table[start:]:
            label = " ".join((row[0] or "").split())
            value = _parse_pct(row[col]) if col < len(row) else None
            if not label:
                if label_parts and value is not None:
                    pending = value
                continue
            if pending is not None and label_parts:
                data[" ".join(label_parts)] = pending / 100
                label_parts, pending = [], None
            label_parts.append(label)
            if value is not None:
                data[" ".join(label_parts)] = value / 100
                label_parts = []
            elif any(_parse_pct(cell) is not None for cell in row[1:]):
                # Es una fila de datos sin cifra para el trimestre solicitado.
                label_parts = []
        if label_parts and pending is not None:
            data[" ".join(label_parts)] = pending / 100
        if data:
            return data
    return None


def _extract_proxima_publicacion(text: str) -> str | None:
    m = re.search(
        r"Próxima publicación:\s*(\d{1,2}\s+de\s+[a-zA-Záéíóúñ]+\s+de\s+\d{4})",
        text,
        re.IGNORECASE,
    )
    if not m:
        return None
    return m.group(1).lower().replace("  ", " ")


def _normalize_eopibt_tables(tables: list[list[list[str]]]) -> list[list[str]]:
    """Aplana y normaliza tablas de pdfplumber, dividiendo celdas multilínea."""
    if not tables:
        return []
    out: list[list[str]] = []
    for table in tables:
        for row in table:
            if not row:
                continue
            parts = [((c or "").strip() if c is not None else "").split("\n") for c in row]
            max_len = max(len(p) for p in parts) if parts else 1
            for i in range(max_len):
                new_row = [p[i].strip() if i < len(p) else "" for p in parts]
                out.append(new_row)
    return out


def _is_eopibt_total_row(first: str) -> bool:
    if not first:
        return False
    is_total = ("pib" in first or "producto interno bruto" in first)
    is_specific = any(s in first for s in ("total", "oportuno", "bruto"))
    is_sector = any(s in first for s in ("primarias", "secundarias", "terciarias"))
    return is_total and is_specific and not is_sector


def _is_eopibt_sector_row(first: str) -> str | None:
    if not first:
        return None
    for name in ("primarias", "secundarias", "terciarias"):
        if name in first:
            return name
    return None


def _extract_eopibt_ref(text: str) -> tuple[int, int] | None:
    """Identifica el trimestre y año de referencia del boletín."""
    qmap = {
        "primer": 1, "1er": 1, "1o": 1, "1": 1,
        "segundo": 2, "2o": 2, "2": 2,
        "tercer": 3, "3er": 3, "3o": 3, "3": 3,
        "cuarto": 4, "4o": 4, "4": 4,
    }
    text_l = text.lower()
    # Prefiere expresiones tipo "al/durante/en el primer trimestre de 2024".
    m = re.search(r"(?:al|durante(?: el)?|en(?: el)?)\s+(primer|segundo|tercer|cuarto|\d)(?:o|er|°)?\s*trimestre\s+de\s+(\d{4})", text_l, re.IGNORECASE)
    if not m:
        m = re.search(r"(primer|segundo|tercer|cuarto|\d)(?:o|er|°)?\s*trimestre\s+de\s+(\d{4})", text_l, re.IGNORECASE)
    if not m:
        return None
    raw = m.group(1).lower().replace("°", "").replace(".", "")
    q = qmap.get(raw)
    if q is None:
        return None
    return q, int(m.group(2))


def _extract_eopibt_split_tables(tables: list[list[list[str]]]) -> tuple[list[float | None] | None, dict[str, dict[str, float | None]]]:
    """Respaldar boletines `pibo` 2025+ donde el cuadro de portada se fragmenta en tablas pequeñas."""
    qoq: float | None = None
    yoy: float | None = None
    ytd: float | None = None
    sectores: dict[str, dict[str, float | None]] = {}

    for table in tables:
        if not table:
            continue
        labels = []
        for row in table:
            first = (row[0] or "").strip().lower()
            if first:
                labels.append(first)
        label = None
        for lab in labels:
            if _is_eopibt_total_row(lab) or _is_eopibt_sector_row(lab):
                label = lab
                break
        if not label:
            continue

        vals: list[float] = []
        for row in reversed(table):
            if len(row) >= 2:
                v0 = _parse_pct(row[0])
                v1 = _parse_pct(row[1])
                if v0 is not None and v1 is not None:
                    vals = [v0, v1]
                    break
        if len(vals) < 2:
            continue

        if _is_eopibt_total_row(label):
            qoq, yoy = vals[0], vals[1]
        else:
            sector = _is_eopibt_sector_row(label)
            if sector:
                sectores[sector] = {"qoq": vals[0] / 100.0, "yoy": vals[1] / 100.0}

    if qoq is None and yoy is None:
        return None, {}
    return [qoq, yoy, ytd], sectores


def _extract_eopibt_values(tables: list[list[list[str]]]) -> tuple[list[float | None] | None, dict[str, dict[str, float | None]]]:
    """Extrae qoq, yoy, acumulado y sectores de las tablas del boletín."""
    rows = _normalize_eopibt_tables(tables)
    pib_idx = -1
    pib_vals: list[float] = []
    for i, row in enumerate(rows):
        if _is_eopibt_total_row(row[0].lower()):
            candidate: list[float] = []
            for cell in row[1:]:
                for sub in cell.split("\n"):
                    v = _parse_pct(sub)
                    if v is not None:
                        candidate.append(v)
            if len(candidate) >= 2:
                pib_idx = i
                pib_vals = candidate
                break

    if pib_idx < 0:
        return _extract_eopibt_split_tables(tables)

    qoq = pib_vals[0]
    yoy = pib_vals[1]
    ytd = pib_vals[2] if len(pib_vals) > 2 else None

    sectores: dict[str, dict[str, float | None]] = {}
    sector_order = ["primarias", "secundarias", "terciarias"]
    order_idx = 0
    for i in range(pib_idx + 1, min(pib_idx + 8, len(rows))):
        row = rows[i]
        first = (row[0] or "").strip().lower()
        if first and not _is_eopibt_total_row(first) and not _is_eopibt_sector_row(first) and not _is_eopibt_total_row("pib " + first):
            break
        sector_name = _is_eopibt_sector_row(first)
        if sector_name is None and first == "" and order_idx < 3:
            sector_name = sector_order[order_idx]
            order_idx += 1
        elif sector_name is None:
            continue
        else:
            while order_idx < 3 and sector_order[order_idx] != sector_name:
                order_idx += 1
            if order_idx < 3:
                order_idx += 1

        svals: list[float] = []
        for cell in row[1:]:
            for sub in cell.split("\n"):
                v = _parse_pct(sub)
                if v is not None:
                    svals.append(v)
        if svals:
            sectores[sector_name] = {
                "qoq": svals[0] / 100.0 if len(svals) > 0 and svals[0] is not None else None,
                "yoy": svals[1] / 100.0 if len(svals) > 1 and svals[1] is not None else None,
            }

    if qoq is None and yoy is None:
        return _extract_eopibt_split_tables(tables)
    return [qoq, yoy, ytd], sectores


def _parse_eopibt_original(
    tables: list[list[list[str]]], year: int, quarter: int
) -> tuple[float | None, float | None]:
    """Lee la variación anual y el acumulado del año de referencia en el Cuadro 2."""
    for table in tables:
        header_start = None
        for i, row in enumerate(table):
            label = (row[0] or "").strip() if row else ""
            if "PIB y actividades" in label:
                header_start = max(0, i - 1)
            if label == "PIB" and header_start is not None:
                break
        else:
            continue

        year_header, *detail_headers = table[header_start:i]
        year_group = None
        yoy = ytd = None
        for j, cell in enumerate(row[1:], start=1):
            year_label = year_header[j] if j < len(year_header) else ""
            year_match = re.match(r"\s*(\d{4})", year_label or "")
            if year_match:
                year_group = int(year_match.group(1))
            if year_group != year:
                continue

            parts = [str(h[j] or "").strip() for h in detail_headers if j < len(h)]
            col_label = " ".join(part for part in parts if part)
            quarter_match = re.match(r"(\d+)[.\s]*(?:°|er|o|do|ndo)", col_label, re.IGNORECASE)
            if quarter_match and int(quarter_match.group(1)) == quarter:
                yoy = _parse_pct(cell)
            if quarter in (2, 3) and re.fullmatch(
                rf"{3 * quarter}(?:\s*\d+/)?\s+meses", col_label, re.IGNORECASE
            ):
                ytd = _parse_pct(cell)
            if quarter == 4 and re.fullmatch(
                r"(?:\d+/\s+)?Anual(?:\s*\d+/)?", col_label, re.IGNORECASE
            ):
                ytd = _parse_pct(cell)

        if quarter == 1:
            ytd = yoy
        if yoy is not None:
            return yoy, ytd
    return None, None


def _parse_eopibt(pdf_bytes: bytes, pub_date: tuple[int, int, int] | None) -> dict[str, Any] | None:
    """Extrae la variación del boletín de Estimación Oportuna del PIBT (EOPIBT).

    El boletín 'pib_eo{year}_{mm}.pdf' publica cifras preliminares con:
      - Cuadro 1 (página 2): variación trimestral (qoq), anual desestacionalizada
        (yoy) y acumulado desestacionalizado.
      - Cuadro 2 (página 3): variación anual y acumulado con cifras originales.
      - Portada: próxima publicación y desglose por actividad económica.
    No contiene nivel del PIB.
    """
    text = _pdf_text_first_page(pdf_bytes)[0]
    for i in (1, 2, 3):
        text += "\n" + _pdf_page_text(pdf_bytes, i)

    if pub_date is None:
        pub_date = _extract_pub_date(text)

    ref = _extract_eopibt_ref(text)
    if not ref:
        return None
    quarter, year = ref
    month = (quarter - 1) * 3 + 1
    ym = f"{year:04d}-{month:02d}"
    period = inegi.ym_to_label(ym, 4) + " P"

    proxima = _extract_proxima_publicacion(text)

    # Extrae qoq, yoy desestacionalizada, acumulado y sectores de todas las
    # páginas, ya que el boletín publica el Cuadro 1 en página 1, 2 o 3 según
    # la época.
    qoq: float | None = None
    yoy_desest: float | None = None
    ytd: float | None = None
    ytd_label: str | None = "acumulado"
    sectores: dict[str, dict[str, float | None]] = {}

    tables: list[list[list[str]]] = []
    tables_by_page = [_pdf_page_tables(pdf_bytes, i) for i in range(4)]
    for page_tables in tables_by_page:
        tables.extend(page_tables)

    main_vals, parsed_sectores = _extract_eopibt_values(tables)
    if main_vals is None:
        return None
    qoq, yoy_desest, ytd = main_vals
    sectores = parsed_sectores

    # Cuadro 2 (página 3): variación anual y acumulado originales.
    yoy_orig, ytd_orig = _parse_eopibt_original(tables_by_page[2], year, quarter)

    out: dict[str, Any] = {}
    if qoq is not None:
        out.setdefault("qoq", {})["PIB"] = {"ym": ym, "value": qoq / 100.0, "period": period}
    if yoy_desest is not None:
        out.setdefault("yoy", {})["PIB"] = {"ym": ym, "value": yoy_desest / 100.0, "period": period}
    if yoy_orig is not None:
        out.setdefault("yoy_orig", {})["PIB"] = {"ym": ym, "value": yoy_orig / 100.0, "period": period}
    if ytd is not None:
        out.setdefault("ytd", {})["PIB"] = {"ym": ym, "value": ytd / 100.0, "period": period, "label": ytd_label or "acumulado"}
    if ytd_orig is not None:
        out.setdefault("ytd_orig", {})["PIB"] = {"ym": ym, "value": ytd_orig / 100.0, "period": period}
    if sectores:
        out["sectores"] = sectores
    proxima_partes = _extract_pub_date(proxima) if proxima else None
    if pub_date and proxima_partes and proxima_partes > pub_date:
        try:
            proxima_iso = date(*proxima_partes).isoformat()
        except ValueError:
            pass
        else:
            out["proxima_publicacion_boletin"] = {
                "fecha_publicacion": proxima,
                "fecha_iso": proxima_iso,
                "periodo_base": period,
            }
    return out if out else None


def _build_item(indicator: str, target_column: int, api_total: list[dict], serie: str, link: str,
                url_meta: dict[str, tuple[str, tuple[int, int, int] | None]] | None = None,
                ultimo_valor: float | str | None = None, freq: int = 8, kind: str = "",
                extra: dict | None = None) -> dict:
    if not api_total:
        raise ValueError(f"{indicator} col{target_column}: sin observaciones")
    last = api_total[-1]
    raw_ultimo = ultimo_valor if ultimo_valor is not None else last["value"]
    if isinstance(raw_ultimo, str):
        ultimo_valor_value = raw_ultimo
    else:
        ultimo_valor_value = round(raw_ultimo, 6)
    text, pub_date = "", None
    if url_meta and link in url_meta:
        text, pub_date = url_meta[link]
    meta = _extract_bulletin_meta(text, pub_date)
    item = {
        "key": indicator,
        "target_column": target_column,
        "api_total": api_total,
        "serie": serie,
        "link": link,
        "metodo": "INEGI boletín PDF",
        "freq": freq,
        "url_boletin_oficial": link,
        "periodo_boletin": last.get("period", last["ym"]),
        "numero_boletin": meta["numero_boletin"],
        "fecha_publicacion": meta["fecha_publicacion"],
        "tipo_documento": meta["tipo_documento"],
        "producto_boletin": PRODUCTO_NOMBRE.get(indicator, kind),
        "boletin_validado": True,
        "api_meta": {
            "serie": serie, "freq": freq, "unit": None,
            "lastupdate": None, "n_obs": len(api_total),
            "ultimo_valor": ultimo_valor_value,
            "ultima_ym": last["ym"], "ultima_observacion": last.get("period", last["ym"]),
        },
    }
    if extra:
        item.update(extra)
    return item


def _eopibt_opendata_rows() -> list[tuple[str, int, int, dict, str]]:
    """Descarga los datos abiertos EOPIBT trimestrales y emite observaciones de respaldo.

    El archivo CSV (Anexo 2) contiene la variación anual original y desestacionalizada
    del Producto Interno Bruto Oportuno de 2015-T1 a 2023-T2. Se usa únicamente para
    llenar los trimestres 2015-T1 a 2015-T3 donde no hay boletín, y como respaldo de
    la serie anual original (col 2) cuando el boletín no publica esa cifra.
    """
    url = "https://www.inegi.org.mx/contenidos/programas/pibo/2013/datosabiertos/eopibt_trimestral_csv.zip"
    try:
        pdf_bytes = _req(url)
        with zipfile.ZipFile(BytesIO(pdf_bytes)) as zf:
            name = next((n for n in zf.namelist() if "anexo2trimestral" in n.lower() and n.endswith(".csv")), None)
            if not name:
                return []
            data = zf.read(name).decode("utf-8-sig")
    except Exception:  # noqa: BLE001
        return []

    rows = list(csv.reader(data.splitlines()))
    if not rows or len(rows) < 2:
        return []
    headers = rows[0]
    desest_idx = next((i for i, r in enumerate(rows) if r and "desestacionalizada" in r[0].lower() and "producto interno bruto" in r[0].lower() and "actividades" not in r[0].lower()), None)
    orig_idx = next((i for i, r in enumerate(rows) if r and "originales" in r[0].lower() and "producto interno bruto" in r[0].lower() and "actividades" not in r[0].lower()), None)
    if desest_idx is None or orig_idx is None:
        return []

    out: list[tuple[str, int, int, dict, str]] = []
    for col, h in enumerate(headers[1:], start=1):
        m = re.match(r"(\d{4})\|T(\d)", h)
        if not m:
            continue
        year, quarter = int(m.group(1)), int(m.group(2))
        month = (quarter - 1) * 3 + 1
        ym = f"{year:04d}-{month:02d}"
        period = inegi.ym_to_label(ym, 4) + " P"
        v_desest = _parse_pct(rows[desest_idx][col])
        v_orig = _parse_pct(rows[orig_idx][col])
        if v_desest is not None:
            out.append(("PIB", "yoy", 1, {"ym": ym, "value": v_desest / 100.0, "period": period}, url))
        if v_orig is not None:
            out.append(("PIB", "yoy_orig", 2, {"ym": ym, "value": v_orig / 100.0, "period": period}, url))
    return out


def _fetch_kind(kind: str, start_year: int, max_bulletins: int = 30, *,
                archive: BulletinArchive | None = None) -> list[dict]:
    """Descubre y parsea los últimos boletines de un indicador.

    Mapeo de columnas:
      - CONSUMO:  0 = índice, 1 = var. mensual, 2 = var. anual.
      - IMFBCF:   0 = índice, 1 = var. mensual, 2 = var. anual.
      - IGAE:     1 = mensual desest.; 9 = anual desest.; nivel y anual original desde BIE.
      - PIBT:     PIBSEC col 3/4 = qoq/yoy terciarias;
                  col 5 = nivel PIB (BIE); col 6/7 = qoq/yoy PIB total;
                  col 8/9 = qoq/yoy primarias; col 10/11 = qoq/yoy secundarias.
      - IOAE:      0-9 nowcast IGAE/secundarias/terciarias; 10 fecha publicación;
                   11 carácter; 12 IGAE observado (reservado).
      - EMIM:      sin cambios.
    """
    this_year = date.today().year
    # EOPIBT requiere histórico desde 2016 para disponer de al menos 5 años.
    if kind == "EOPIBT":
        start_year = 2016
        max_bulletins = max(max_bulletins, 60)
    if kind == "IOAE":
        start_year = min(start_year, 2020)
        max_bulletins = max(max_bulletins, 90)
    # PIBT es trimestral: publicaciones en febrero, mayo, agosto y noviembre.
    # EOPIBT es trimestral: publicaciones en enero, abril, julio y octubre.
    if kind == "PIBT":
        months = (2, 5, 8, 11)
    elif kind == "EOPIBT":
        months = (1, 4, 7, 10)
    else:
        months = None
    cached = archive.records() if archive is not None and kind in ARCHIVED_KINDS else {}
    discovery = {"cached_urls": cached} if cached else {}
    issues = _available_issues(kind, start_year, this_year, max_count=max_bulletins, months=months, **discovery)
    if not issues:
        return []

    results = []
    url_meta: dict[str, tuple[str, tuple[int, int, int] | None]] = {}
    parsed_by_url: dict[str, dict] = {}
    seen: set[tuple[str, int, str]] = set()
    issue_iter = reversed(issues[:max_bulletins]) if kind == "IOAE" else issues[:max_bulletins]
    for year, mm, url in issue_iter:
        try:
            record = cached.get(url)
            if record is not None:
                text, pub_date = record["text"], tuple(record["published"])
                pdf = b""
            else:
                pdf = _req(url)
                text, _ = _pdf_text_first_page(pdf)
                pub_date = _extract_pub_date(text)
                if not pub_date:
                    continue
            url_meta[url] = (text, pub_date)
        except Exception as e:  # noqa: BLE001
            continue

        if kind == "IOAE":
            parsed = record["parsed"] if record is not None else _parse_ioae(pdf, pub_date)
            if not parsed:
                continue
            if archive is not None and record is None:
                archive.store(url, pdf, text, pub_date, parsed)
            ioae_col_map = {
                "igae_anual": 0,
                "igae_anual_lower": 1,
                "igae_anual_upper": 2,
                "igae_mensual": 3,
                "sec_anual": 4,
                "sec_anual_lower": 5,
                "sec_anual_upper": 6,
                "ter_anual": 7,
                "ter_anual_lower": 8,
                "ter_anual_upper": 9,
                "pub_date": 10,
                "caracter": 11,
                "igae_observado": 12,
            }
            # Cada boletín incluye también una revisión del mes anterior.
            # Si falta otra edición, no mezclar sus estimaciones e intervalos
            # con revisiones posteriores. La fusión conserva la fila previa.
            first_month = date(pub_date[0], pub_date[1], 1)
            original_ym = date.fromordinal(first_month.toordinal() - 1).isoformat()[:7]
            for sub, col in ioae_col_map.items():
                for o in parsed.get(sub, []):
                    if o["ym"] != original_ym:
                        continue
                    if (kind, col, o["ym"]) not in seen:
                        results.append((kind, sub, col, o, url))
                        seen.add((kind, col, o["ym"]))
            extra = {}
            proxima = _extract_proxima_publicacion(text)
            if proxima:
                extra["proxima_publicacion"] = proxima
            if extra:
                parsed_by_url[url] = extra

        elif kind == "IMAI":
            parsed = _parse_imai_bulletin(pdf, pub_date)
            if not parsed:
                continue
            col_map = {
                "index": 0,
                "mensual": 1,
                "anual": 2,
                "original_anual": 4,
                "acumulado": 5,
                "minería": 10,
                "energía": 11,
                "construcción": 12,
                "manufactureras": 13,
                "minería_mensual": 14,
                "energía_mensual": 15,
                "construcción_mensual": 16,
                "manufactureras_mensual": 17,
            }
            for sub, col in col_map.items():
                for o in parsed.get(sub, []):
                    if ("IMAI", col, o["ym"]) not in seen:
                        results.append(("IMAI", sub, col, o, url))
                        seen.add(("IMAI", col, o["ym"]))

        elif kind == "CONSUMO":
            parsed = _parse_imcp_imfbcf(kind, pdf, pub_date)
            if not parsed:
                continue
            consumo_col_map = {
                "index": 0,
                "mensual": 1,
                "anual": 2,
                "total_anual_original": 3,
                "total_acumulado": 4,
                "nacional_mensual": 5,
                "nacional_anual_desest": 6,
                "bienes_mensual": 7,
                "bienes_anual_desest": 8,
                "servicios_mensual": 9,
                "servicios_anual_desest": 10,
                "importado_mensual": 11,
                "importado_anual_desest": 12,
                "bienes_importados_mensual": 13,
                "bienes_importados_anual_desest": 14,
                "nacional_anual_original": 15,
                "nacional_acumulado": 16,
                "bienes_anual_original": 17,
                "bienes_acumulado": 18,
                "servicios_anual_original": 19,
                "servicios_acumulado": 20,
                "importado_anual_original": 21,
                "importado_acumulado": 22,
                "bienes_importados_anual_original": 23,
                "bienes_importados_acumulado": 24,
                "duradero_anual_original": 25,
                "duradero_acumulado": 26,
                "semi_duradero_anual_original": 27,
                "semi_duradero_acumulado": 28,
                "no_duradero_anual_original": 29,
                "no_duradero_acumulado": 30,
                "duradero_importado_anual_original": 31,
                "duradero_importado_acumulado": 32,
                "semi_duradero_importado_anual_original": 33,
                "semi_duradero_importado_acumulado": 34,
                "no_duradero_importado_anual_original": 35,
                "no_duradero_importado_acumulado": 36,
            }
            for sub, col in consumo_col_map.items():
                for o in parsed.get(sub, []):
                    if ("CONSUMO", col, o["ym"]) not in seen:
                        results.append(("CONSUMO", sub, col, o, url))
                        seen.add(("CONSUMO", col, o["ym"]))

        elif kind == "IMFBCF":
            parsed = _parse_imcp_imfbcf(kind, pdf, pub_date)
            if not parsed:
                continue
            imfbcf_col_map = {
                "index": 0,
                "mensual": 1,
                "anual": 2,
                "construccion_mensual": 4,
                "construccion_anual_desest": 5,
                "mye_mensual": 7,
                "mye_anual_desest": 8,
                "residencial_anual_desest": 10,
                "no_residencial_anual_desest": 12,
                "nacional_anual_desest": 14,
                "eq_transporte_nac_anual_desest": 16,
                "mye_otros_nac_anual_desest": 18,
                "importado_anual_desest": 20,
                "eq_transporte_imp_anual_desest": 22,
                "mye_otros_imp_anual_desest": 24,
                "total_anual_original": 26,
                "total_acumulado": 27,
                "construccion_anual_original": 29,
                "construccion_acumulado": 30,
                "residencial_anual_original": 32,
                "residencial_acumulado": 33,
                "no_residencial_anual_original": 35,
                "no_residencial_acumulado": 36,
                "mye_anual_original": 38,
                "mye_acumulado": 39,
            }
            for sub, col in imfbcf_col_map.items():
                for o in parsed.get(sub, []):
                    if (kind, col, o["ym"]) not in seen:
                        results.append((kind, sub, col, o, url))
                        seen.add((kind, col, o["ym"]))

        elif kind == "EMIM":
            parsed = _parse_emim(pdf, pub_date)
            if not parsed:
                continue
            emim_col_map = {
                "produccion_index": 0,
                "produccion_mensual_desest": 3,
                "produccion_anual_desest": 4,
                "produccion_anual_orig": 2,
                "personal_index": 5,
                "personal_mensual_desest": 8,
                "personal_anual_desest": 9,
                "personal_anual_orig": 7,
                "horas_index": 10,
                "horas_mensual_desest": 13,
                "horas_anual_desest": 14,
                "horas_anual_orig": 12,
                "remuneraciones_index": 15,
                "remuneraciones_mensual_desest": 16,
                "remuneraciones_anual_desest": 17,
            }
            for sub, col in emim_col_map.items():
                for o in parsed.get(sub, []):
                    if ("EMIM", col, o["ym"]) not in seen:
                        results.append(("EMIM", sub, col, o, url))
                        seen.add(("EMIM", col, o["ym"]))
            if "subsectores" in parsed:
                parsed_by_url[url] = {"subsectores": parsed["subsectores"]}

        elif kind == "IGAE":
            parsed = _parse_imcp_imfbcf(kind, pdf, pub_date)
            if not parsed:
                continue
            # Tasas ajustadas del boletín, separadas de la anual original (col 2).
            # La variación anual original se calcula en build_data.py desde los índices BIE.
            for sub, col in (("mensual", 1), ("anual", 9)):
                for o in parsed[sub]:
                    if ("IGAE", col, o["ym"]) not in seen:
                        results.append(("IGAE", sub, col, o, url))
                        seen.add(("IGAE", col, o["ym"]))

        elif kind == "PIBT":
            parsed = _parse_pibt(pdf, pub_date)
            if not parsed:
                continue
            # Mapeo de las tasas desestacionalizadas del boletín PIBSEC.
            # 0-2 niveles de actividades (BIE); 3-4 variaciones terciarias;
            # 5 nivel PIB (BIE); 6-7 variaciones PIB total;
            # 8-9 variaciones primarias; 10-11 variaciones secundarias.
            pibt_map = {
                ("qoq", "PIB", 6),
                ("yoy", "PIB", 7),
                ("qoq", "Actividades primarias", 8),
                ("yoy", "Actividades primarias", 9),
                ("qoq", "Actividades secundarias", 10),
                ("yoy", "Actividades secundarias", 11),
                ("qoq", "Actividades terciarias", 3),
                ("yoy", "Actividades terciarias", 4),
            }
            for sub, label, col in pibt_map:
                o = parsed.get(sub, {}).get(label)
                if o and ("PIBSEC", col, o["ym"]) not in seen:
                    results.append(("PIBSEC", f"{sub}_{label}", col, o, url))
                    seen.add(("PIBSEC", col, o["ym"]))
            # Guarda los subsectores del Cuadro 2 (último boletín procesado).
            if "subsectores" in parsed:
                parsed_by_url[url] = {"subsectores": parsed["subsectores"]}

        elif kind == "EOPIBT":
            parsed = record["parsed"] if record is not None else _parse_eopibt(pdf, pub_date)
            if not parsed:
                continue
            if archive is not None and record is None:
                archive.store(url, pdf, text, pub_date, parsed)
            # PIB oportuno:
            #   col 0 = variación trimestral desestacionalizada (qoq)
            #   col 1 = variación anual desestacionalizada (yoy)
            #   col 2 = variación anual original (yoy_orig)
            #   col 3 = acumulado desestacionalizado
            #   col 4 = acumulado original
            o_qoq = parsed.get("qoq", {}).get("PIB")
            o_yoy = parsed.get("yoy", {}).get("PIB")
            o_yoy_orig = parsed.get("yoy_orig", {}).get("PIB")
            o_ytd = parsed.get("ytd", {}).get("PIB")
            if o_qoq and ("PIB", 0, o_qoq["ym"]) not in seen:
                results.append(("PIB", "qoq", 0, o_qoq, url))
                seen.add(("PIB", 0, o_qoq["ym"]))
            if o_yoy and ("PIB", 1, o_yoy["ym"]) not in seen:
                results.append(("PIB", "yoy", 1, o_yoy, url))
                seen.add(("PIB", 1, o_yoy["ym"]))
            if o_yoy_orig and ("PIB", 2, o_yoy_orig["ym"]) not in seen:
                results.append(("PIB", "yoy_orig", 2, o_yoy_orig, url))
                seen.add(("PIB", 2, o_yoy_orig["ym"]))
            if o_ytd and ("PIB", 3, o_ytd["ym"]) not in seen:
                results.append(("PIB", "ytd", 3, o_ytd, url))
                seen.add(("PIB", 3, o_ytd["ym"]))
            o_ytd_orig = parsed.get("ytd_orig", {}).get("PIB")
            if o_ytd_orig and ("PIB", 4, o_ytd_orig["ym"]) not in seen:
                results.append(("PIB", "ytd_orig", 4, o_ytd_orig, url))
                seen.add(("PIB", 4, o_ytd_orig["ym"]))
            # Guardar metadatos adicionales (próxima publicación y sectores)
            # para agregarlos al item que use el boletín más reciente.
            extra = {}
            extra["proxima_publicacion_boletin"] = parsed.get("proxima_publicacion_boletin")
            if "sectores" in parsed:
                extra["sectores"] = parsed["sectores"]
            if extra:
                parsed_by_url[url] = extra

    if kind == "EOPIBT":
        # Rellena los trimestres 2015-T1 a 2015-T3 con los datos abiertos oficiales
        # (la serie publicada hasta 2023-T2) y sirve de respaldo para yoy_orig.
        for row in _eopibt_opendata_rows():
            key, sub, col, o, url = row
            if (key, col, o["ym"]) not in seen:
                results.append(row)
                seen.add((key, col, o["ym"]))

    # Agrupar por indicador y columna
    grouped: dict[str, dict[int, list[dict]]] = {}
    for indicator, sub, col, o, url in results:
        grouped.setdefault(indicator, {}).setdefault(col, []).append((o, url))

    out = []
    for indicator, cols in grouped.items():
        for col in sorted(cols):
            rows = sorted(cols[col], key=lambda x: x[0]["ym"])
            api_total = [r[0] for r in rows]
            if indicator == 'IGAE' and col == 9:
                api_total = [dict(row, source_url=url,
                                  source_publication_date='-'.join(f'{n:02d}' for n in url_meta[url][1]))
                             for row, url in rows]
            if indicator == "PIBSEC":
                api_total = []
                for row, url in rows:
                    text, pub_date = url_meta[url]
                    meta = _extract_bulletin_meta(text, pub_date)
                    api_total.append(dict(row, source_url=url,
                                          source_publication_date=meta["fecha_publicacion"],
                                          source_bulletin_number=meta["numero_boletin"]))
            link = rows[-1][1]
            freq = 4 if indicator in ("PIB", "PIBSEC") else 8
            extra = parsed_by_url.get(link)
            out.append(_build_item(indicator, col, api_total, f"{indicator}_pdf", link,
                                   url_meta=url_meta, freq=freq, kind=kind, extra=extra))
    return out


def open_archive(root: Path, kind: str) -> BulletinArchive:
    signature = digest(Path(__file__).read_bytes()) + ":" + getattr(pdfplumber, "__version__", "")
    return BulletinArchive(root, kind, signature)


def fetch(config: dict | None = None, start_year: int = 2021, max_bulletins: int = 30, *,
          archive_dir: Path | None = None, include_pibt: bool = True) -> SourceResult:
    """Consulta los boletines oficiales del INEGI y devuelve un SourceResult."""
    warnings: list[str] = []
    if pdfplumber is None:
        warnings.append("inegi_bulletin: pdfplumber no está instalado")
        return SourceResult(False, warnings=warnings)

    data: dict[str, list[dict]] = {}
    for kind in ("IOAE", "IGAE", "CONSUMO", "IMFBCF", "IMAI", "EMIM", "PIBT", "EOPIBT"):
        if kind == "PIBT" and not include_pibt:
            continue
        # EOPIBT ahora conserva histórico disponible para una serie coherente
        # de variaciones (qoq, yoy, yoy_orig, acumulado).
        try:
            if archive_dir is not None and kind in ARCHIVED_KINDS:
                items = _fetch_kind(kind, start_year, max_bulletins, archive=open_archive(archive_dir, kind))
            else:
                items = _fetch_kind(kind, start_year, max_bulletins)
            for it in (items or []):
                key = it.get("key") or kind
                data.setdefault(key, []).append(it)
        except Exception as e:  # noqa: BLE001
            warnings.append(f"inegi_bulletin {kind}: {e}")

    ok = bool(data)
    return SourceResult(ok, data=data, warnings=warnings)


def discover_bulletin_url(key: str, period: str | None, start_year: int = 2024,
                          max_search: int = 18) -> dict | None:
    """Descubre la URL del boletín oficial del INEGI para un periodo validado.

    No extrae datos de series; solo valida existencia, dominio oficial,
    indicador correcto y periodo de referencia.  Útil para alimentar
    `url_boletin_oficial` independientemente de si los valores vienen del BIE.
    """
    if not period:
        return None
    ym = inegi.label_to_ym(period)
    if not ym:
        return None
    kind = KEY_TO_KIND.get(key)
    if not kind or kind not in BULLETIN_URLS:
        return None
    # PIB/PIBSEC son trimestrales; el resto mensuales.
    freq = 4 if key in ("PIB", "PIBSEC") else 8
    year, month = int(ym.split("-")[0]), int(ym.split("-")[1])
    this_year = date.today().year
    issues: list[tuple[int, int, str]] = []
    templates = BULLETIN_URLS[kind]
    if isinstance(templates, str):
        templates = [templates]
    for y in range(this_year, start_year - 1, -1):
        for m in range(12, 0, -1):
            if len(issues) >= max_search:
                break
            for url_tmpl in templates:
                url = url_tmpl.format(year=y, mm=f"{m:02d}")
                if _head_ok(url):
                    issues.append((y, m, url))
                    break

    ref_label = inegi.ym_to_label(ym, freq=freq)
    for y, m, url in issues:
        try:
            text, _ = _pdf_text_first_page(_req(url))
        except Exception:  # noqa: BLE001
            continue
        if not text:
            continue
        # Validación de dominio/URL ya está implícita en BULLETIN_URLS.
        # Validación de indicador correcto.
        titulo = text[:500].upper()
        ok_producto = True
        if kind in PRODUCTO_ALIASES:
            ok_producto = any(alias in titulo for alias in PRODUCTO_ALIASES[kind])
        if not ok_producto:
            continue
        # Validación de periodo de referencia.
        data_ym = _extract_ref_period(text)
        if data_ym:
            data_label = inegi.ym_to_label(f"{data_ym[0]:04d}-{data_ym[1]:02d}", freq=freq)
            if data_label == ref_label or ref_label.startswith(data_label):
                pub = _extract_pub_date(text)
                meta = _extract_bulletin_meta(text, pub)
                return {
                    "url": url,
                    "periodo": ref_label,
                    "fecha_publicacion": meta["fecha_publicacion"],
                    "numero_boletin": meta["numero_boletin"],
                    "tipo_documento": "PDF",
                    "producto_boletin": PRODUCTO_NOMBRE.get(key, PRODUCTO_NOMBRE.get(kind, kind)),
                    "metodo": f"INEGI descubrimiento automático ({kind})",
                }
    return None

