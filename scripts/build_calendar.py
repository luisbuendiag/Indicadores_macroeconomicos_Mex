#!/usr/bin/env python3
"""Construye los calendarios de publicaciones del dashboard.

Genera tres archivos:
  - data/calendario.ics (suscripción)
  - data/calendario.json               (nuevo esquema enriquecido)
  - data/calendario_publicaciones.json (esquema legacy, usado por el frontend
    y build_excel.py)

Fuentes:
  - INEGI Sala de Prensa (POST /ObtenerFechasTabla/v3)
  - Banco de México (calendario mensual canal_1_{MM}{YYYY}_es.json)
  - Secretaría de Economía (respaldo manual en data/calendar_sources/)

En modo offline o bajo pytest usa caché y, si falta, los respaldos anuales.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from calendar_ics import calendar_bytes
import lib_data as L
from lib_freshness import period_to_ym
from sources import calendar_banxico, calendar_inegi, calendar_se
from sources.inegi_bulletin import BULLETIN_URLS

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache" / "saladeprensa"
SRC_DIR = DATA_DIR / "calendar_sources"
CONFIG_DIR = ROOT / "config"
MAP_FILE = CONFIG_DIR / "calendar_map.json"
NEW_OUT = DATA_DIR / "calendario.json"
LEGACY_OUT = DATA_DIR / "calendario_publicaciones.json"

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}
MESES_ES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def _under_pytest() -> bool:
    return "pytest" in sys.modules


def parse_fecha(txt: str) -> date:
    """'30 de julio de 2026' -> date(2026, 7, 30)."""
    parts = txt.replace(" de ", " ").split()
    day = int(parts[0])
    month = MESES[parts[1].lower()]
    year = int(parts[2])
    return date(year, month, day)


def mexico_calendar_date() -> date:
    """Día civil de la publicación oficial, independientemente del runner."""
    return datetime.now(ZoneInfo("America/Mexico_City")).date()


def data_as_of() -> date:
    """Fecha de los datos, sin anticipar el día civil de México."""
    local_today = mexico_calendar_date()
    try:
        payload = json.loads((DATA_DIR / "indicadores.json").read_text("utf-8"))
        dates = [
            ind.get("last_updated")
            for ind in payload.get("indicators", {}).values()
            if ind.get("last_updated")
        ]
        if dates:
            return min(date.fromisoformat(max(dates)), local_today)
    except Exception:
        pass
    return local_today


def _calendar_identity(indicator, date_iso, period, product, institution):
    return (indicator, date_iso, period or "", product or "", institution or "")


def _prior_publication_evidence(path: Path) -> dict:
    try:
        rows = json.loads(path.read_text(encoding="utf-8")).get("events", [])
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(rows, list):
        return {}
    out = {}
    for row in rows:
        if not isinstance(row, dict) or type(row.get("publication_confirmed")) is not bool:
            continue
        k = _calendar_identity(row.get("indicator"), row.get("publication_date"),
                               row.get("reference_period"), row.get("product"), row.get("institution"))
        if any(not isinstance(v, (str, type(None))) for v in k):
            continue
        info = {"publication_confirmed": row["publication_confirmed"]}
        if info["publication_confirmed"]:
            url = row.get("publication_evidence_url")
            if not _direct_inegi_pdf(url):
                continue
            try:
                scheduled = date.fromisoformat(row["publication_date"])
                corroborated = date.fromisoformat(row.get("publication_evidence_date") or row["publication_date"])
            except (TypeError, KeyError, ValueError):
                continue
            if corroborated < scheduled:
                continue
            info.update(publication_evidence_url=url, publication_evidence_date=corroborated.isoformat())
        out[k] = info
    return out


def _direct_inegi_pdf(official) -> bool:
    if not isinstance(official, str):
        return False
    try:
        proof = urlsplit(official)
    except ValueError:
        return False
    return bool((proof.scheme, proof.netloc) == ("https", "www.inegi.org.mx")
                and not (proof.query or proof.fragment)
                and re.fullmatch(r"/contenidos/saladeprensa/boletines/(?:[A-Za-z0-9_-]+/)+[A-Za-z0-9_.-]+[.]pdf", proof.path, re.I))


def _archive_index(root: Path) -> dict:
    """Indexar una vez los PDF con revisión aprobada. Excluir ediciones ambiguas."""
    from hashlib import sha256

    index = {}
    for path in root.glob("*/*/hechos.json"):
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
            folder = path.parent
            indicator = folder.parent.name
            if info["indicator"] != indicator or not _direct_inegi_pdf(info["source_url"]):
                continue
            review = json.loads((folder / "revision.json").read_text(encoding="utf-8"))
            if review["passed"] is not True:
                continue
            stamp = date.fromisoformat(info["publication_date"])
            period = info["period"]
            month = period_to_ym(period)
            if not month or month != info.get("ym", month):
                continue
            folio = info["bulletin"]
            if not re.fullmatch(r"[0-9]+/" + stamp.strftime("%y"), folio):
                continue
            if not re.search(r"(?<!\d)" + re.escape(folio) + r"(?!\d)", info["pages"][0][:350]):
                continue
            pdf = (folder / "boletin.pdf").read_bytes()
            if not pdf.startswith(b"%PDF-") or sha256(pdf).hexdigest() != info["source_sha256"]:
                continue
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            continue
        key = (indicator, stamp, month, _quarter_period(period), info["source_url"])
        index.setdefault(key, set()).add((folio, info["source_sha256"]))
    return {k: next(iter(values)) for k, values in index.items() if len(values) == 1}


def _quarter_period(label: str) -> bool:
    return bool(re.search(r"trimestre|^[1-4]T(?:[- ]|\d)", label, re.IGNORECASE))


def _publication_evidence(ev: dict, as_of: date, indicators: dict, prior: dict, archive=None) -> dict:
    """Conservar la verificación observada; una fecha transcurrida no confirma el archivo."""
    scheduled = ev.get("date")
    if not scheduled or scheduled > as_of or ev.get("is_evento") or ev.get("no_anunciada") or ev.get("es_regla"):
        return {}
    # Solo INEGI dispone aquí de una validación por indicador, fecha, periodo y
    # PDF. Una fecha de Banxico/SE no es un fallo de esa validación ni un PDF
    # en el calendario es, por sí solo, prueba de su fecha o referencia.
    institution = ev.get("institution")
    if institution != "INEGI":
        return {"publication_verification": "fuera_de_alcance"} if institution in (
            "Banco de México", "Secretaría de Economía"
        ) else {}
    # La ficha acredita el producto principal. Una difusión de datos sin
    # boletín o un producto secundario conserva su fecha propia de calendario,
    # pero no puede heredar el PDF de la ficha, ni una prueba persistida.
    if ev.get("usar_para_frescura") is False:
        return {"publication_verification": "fuera_de_alcance"}
    key = _calendar_identity(ev.get("indicator"), scheduled.isoformat(), ev.get("period"),
                             ev.get("product"), ev.get("institution"))
    old = prior.get(key)
    event_url = ev.get("url")
    explicit_pdf = event_url if _direct_inegi_pdf(event_url) else None
    if archive and explicit_pdf and not ev.get("solo_agenda"):
        period = ev.get("period") or ""
        receipt = archive.get((ev.get("indicator"), scheduled, period_to_ym(period),
                               _quarter_period(period), explicit_pdf))
        if receipt:
            return {"publication_confirmed": True, "publication_evidence_url": explicit_pdf,
                    "publication_evidence_date": scheduled.isoformat(),
                    "publication_bulletin": receipt[0], "publication_sha256": receipt[1]}
    # Evaluar el día y el siguiente incluso si se omitió una corrida. Las filas ya
    # observadas conservan su verificación sin reclasificar todo el histórico.
    if (as_of - scheduled).days > 1 and old is None:
        current = indicators.get(ev.get("indicator")) or {}
        if (not current.get("boletin_validado") or
                current.get("fecha_publicacion") not in (scheduled.isoformat(), _display_date(scheduled))):
            return {}
    result = old or {"publication_confirmed": False}
    if result["publication_confirmed"] and (
        date.fromisoformat(result["publication_evidence_date"]) > as_of
        or (explicit_pdf and result["publication_evidence_url"] != explicit_pdf)
    ):
        result = {"publication_confirmed": False}
    ind = indicators.get(ev.get("indicator")) or {}
    if ind.get("boletin_validado") is not True:
        return result
    period = ev.get("period") or ""
    source_period = ind.get("periodo_boletin") or ""
    same_period = period_to_ym(period)
    if not same_period or _quarter_period(period) != _quarter_period(source_period) or same_period != period_to_ym(source_period):
        return result
    official = ind.get("url_boletin_oficial")
    if not _direct_inegi_pdf(official) or (explicit_pdf and official != explicit_pdf):
        return result
    stamp = ind.get("fecha_publicacion") or ""
    try:
        official_date = date.fromisoformat(stamp) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp) else parse_fecha(stamp.lower())
    except (ValueError, IndexError, KeyError):
        return result
    if not official_date or not scheduled <= official_date <= as_of:
        return result
    return {"publication_confirmed": True, "publication_evidence_url": official,
            "publication_evidence_date": official_date.isoformat()}



def _supplement_current_imoam(events: list[dict], as_of: date, indicators: dict) -> None:
    """Si falta el periodo en Sala de Prensa, recuperar solo el boletín IMOAM ya validado."""
    ind = indicators.get("IMOAM") or {}
    if ind.get("key") != "IMOAM" or ind.get("boletin_validado") is not True:
        return
    if ind.get("tipo_documento") != "PDF" or (ind.get("fuente") or {}).get("nombre") != "INEGI":
        return
    period = ind.get("periodo_boletin")
    if not isinstance(period, str) or not re.fullmatch(r"(?:Ene|Feb|Mar|Abr|May|Jun|Jul|Ago|Sep|Oct|Nov|Dic) [0-9]{2}", period):
        return
    reference = period_to_ym(period)
    if not reference or ind.get("last_observation") != period:
        # La ficha IMOAM usa la etiqueta mensual canónica; 4T-26 también
        # normaliza a octubre, pero no es la observación acreditada por el PDF.
        return
    stamp = ind.get("fecha_publicacion")
    if not isinstance(stamp, str):
        return
    try:
        announced = date.fromisoformat(stamp) if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", stamp) else parse_fecha(stamp.lower())
    except (ValueError, IndexError, KeyError):
        return
    number = ind.get("numero_boletin")
    if (not isinstance(number, str)
        or not re.fullmatch(r"[0-9]{1,4}/" + str(announced.year)[-2:], number)
        or not date.fromisoformat(reference + "-01") < announced.replace(day=1)
        or announced > as_of):
        return
    official = BULLETIN_URLS["IMOAM"].format(year=announced.year, mm=f"{announced.month:02d}")
    if ind.get("url_boletin_oficial") != official:
        return
    if any(
        row.get("indicator") == "IMOAM" and row.get("institution") == "INEGI"
        and row.get("date") and row.get("usar_para_frescura", True)
        and row.get("frequency") == "Mensual"
        and isinstance(row.get("period"), str)
        and not re.search(r"trimestre|^\s*[1-4]\s*T", row["period"], re.I)
        and period_to_ym(row["period"]) == reference
        for row in events
    ):
        return
    title = "Indicador Mensual Oportuno de la Actividad Manufacturera"
    events.append({
        "indicator": "IMOAM", "program": title, "product": title, "frequency": "Mensual",
        "period": period, "date": announced, "institution": "INEGI",
        "source": "INEGI · Boletín de indicador validado", "url": official, "usar_para_frescura": True,
        "deliverables": [{"type": "comunicado", "format": "pdf", "url": official,
                          "label": "Boletín de indicador", "size": None}],
    })


def _load_map() -> dict:
    if MAP_FILE.exists():
        return json.loads(MAP_FILE.read_text(encoding="utf-8"))
    return {}


def _load_meta() -> dict:
    try:
        return json.loads(L.META_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _display_date(d: date | None) -> str:
    if d is None:
        return "Por anunciar"
    return f"{d.day} de {MESES_ES[d.month - 1]} de {d.year}"


def _extract_acronyms(text: str) -> list[str]:
    return re.findall(r"\(([A-Z]+)\)", text)


def _program_excluded(program: str, patterns: list[str]) -> bool:
    low = program.lower()
    return any(p.lower() in low for p in patterns)


def _program_includes(program: str, patterns: list[str]) -> bool:
    low = program.lower()
    return any(p.lower() in low for p in patterns)


def _program_allowed(program: str, meta: dict) -> bool:
    required = meta.get("program_require", [])
    return all(part.lower() in program.lower() for part in required) and not _program_excluded(
        program, meta.get("program_exclude", [])
    )


def _score_program(program: str, preferred: list[str]) -> int:
    if not preferred:
        return 0
    low = program.lower()
    return sum(1 for p in preferred if p.lower() in low)


def _match_inegi_indicator(program: str, cfg: dict) -> str | None:
    """Mapea un programa del INEGI a una clave del dashboard."""
    ind_cfg = cfg.get("inegi", {}).get("indicators", {})
    acronyms = _extract_acronyms(program)
    # 1) por acrónimo
    for key, meta in ind_cfg.items():
        for ac in acronyms:
            if ac.upper() in [a.upper() for a in meta.get("acronyms", [])] or ac.upper() == key:
                if _program_allowed(program, meta):
                    return key
    # 2) por subcadena
    for key, meta in ind_cfg.items():
        if not _program_allowed(program, meta):
            continue
        if _program_includes(program, meta.get("program_contains", [])):
            return key
    return None


def _map_inegi_events(raw_events: list[dict], cfg: dict, warnings: list[str]) -> list[dict]:
    """Mapea y desduplica eventos del INEGI."""
    ind_cfg = cfg.get("inegi", {}).get("indicators", {})
    groups: dict[tuple[str, date, str], list[dict]] = {}
    for ev in raw_events:
        key = _match_inegi_indicator(ev["program"], cfg)
        if not key:
            continue
        meta = ind_cfg.get(key, {})
        excluded = [term for term in cfg["inegi"].get("exclude_substrings", [])
                    if term not in meta.get("allow_excluded_substrings", [])]
        if _program_excluded(ev["program"], excluded):
            continue
        d = ev["date"]
        group_key = (key, d, ev.get("period") or "")
        if group_key not in groups:
            groups[group_key] = []
        groups[group_key].append(ev)

    events: list[dict] = []
    for (key, d, _period), items in groups.items():
        meta = ind_cfg.get(key, {})
        preferred = meta.get("preferred_program_contains", [])
        best = max(items, key=lambda x: _score_program(x["program"], preferred))
        product = meta.get("product", best["program"])
        if key in {"CNGE", "CNGF"}:
            # El año del censo identifica la edición. INEGI puede repetir el periodo de referencia.
            edition = re.search(r"\((?:CNGE|CNGF)\)\s+(20\d{2})\b", best["program"])
            if edition:
                product += f" · Edición {edition[1]}"
        events.append({
            **best,
            **({"solo_agenda": True} if meta.get("solo_agenda") else {}),
            "indicator": key,
            "product": product,
            "frequency": meta.get("frequency", "Mensual"),
            "category": meta.get("category", "Actividad económica"),
            "institution": meta.get("institution", "INEGI"),
            "sigla": meta.get("sigla", key),
            "usar_para_frescura": meta.get("usar_para_frescura", True),
            "is_evento": False,
            "no_anunciada": False,
        })
    return events


def _map_banxico_events(raw_events: list[dict], cfg: dict) -> list[dict]:
    """Enriquece eventos de Banxico con metadatos del mapa."""
    bx_cfg = cfg.get("banxico", {}).get("indicators", {})
    events: list[dict] = []
    for ev in raw_events:
        key = ev.get("indicator")
        if not key:
            continue
        meta = bx_cfg.get(key, {})
        events.append({
            **ev,
            "product": meta.get("product", ev.get("program", key)),
            "frequency": meta.get("frequency", "Semanal"),
            "category": meta.get("category", "Financiero"),
            "institution": meta.get("institution", "Banco de México"),
            "sigla": meta.get("sigla", key),
            "usar_para_frescura": meta.get("usar_para_frescura", False),
            "is_evento": meta.get("is_evento", False) or ev.get("is_evento", False),
            "no_anunciada": False,
        })
    return events


def _map_se_events(raw_events: list[dict], cfg: dict) -> list[dict]:
    """Enriquece eventos de la Secretaría de Economía."""
    se_cfg = cfg.get("se", {}).get("indicators", {})
    events: list[dict] = []
    for ev in raw_events:
        key = ev.get("indicator", "IED")
        meta = se_cfg.get(key, {})
        if ev.get("no_anunciada"):
            events.append({
                **ev,
                "product": meta.get("product", ev.get("program", "IED")),
                "frequency": meta.get("frequency", "Trimestral"),
                "category": meta.get("category", "Sector externo"),
                "institution": meta.get("institution", "Secretaría de Economía"),
                "sigla": meta.get("sigla", "IED"),
                "usar_para_frescura": meta.get("usar_para_frescura", True),
                "is_evento": False,
                "no_anunciada": True,
            })
        else:
            events.append({
                **ev,
                "product": (ev.get("program") if ev.get("alcance") == "acumulado_nacional"
                            else meta.get("product", ev.get("program", "IED"))),
                "frequency": meta.get("frequency", "Trimestral"),
                "category": meta.get("category", "Sector externo"),
                "institution": meta.get("institution", "Secretaría de Economía"),
                "sigla": meta.get("sigla", "IED"),
                "usar_para_frescura": meta.get("usar_para_frescura", True),
                "is_evento": False,
                "no_anunciada": False,
            })
    return events


def _normalize_period(periodo: str | None) -> str:
    if not periodo:
        return "Próximo periodo"
    # Normaliza "4T 2025" -> "4° trimestre 2025"
    m = re.match(r"(\d)T\s+(\d{4})", periodo.strip())
    if m:
        return f"{m.group(1)}° trimestre {m.group(2)}"
    m2 = re.match(r"(\d+)T\s+(\d{4})", periodo.strip())
    if m2:
        return f"{m2.group(1)}° trimestre {m2.group(2)}"
    return periodo.strip()


def _fallback_publicacion_to_event(pub: dict, entry: dict, year: int, source_name: str) -> dict | None:
    """Convierte una publicación de los respaldos anuales en evento normalizado."""
    fecha = pub.get("fecha")
    if fecha:
        try:
            d = parse_fecha(fecha)
        except Exception:
            return None
    else:
        d = None
    url = pub.get("url") or ""
    deliverables: list[dict] = []
    if url:
        deliverables.append({"type": "comunicado", "format": "pdf", "url": url, "label": "Boletín", "size": None})
    product = entry.get("producto") or entry.get("indicador") or ""
    return {
        "source": source_name,
        "institution": entry.get("institucion", "INEGI"),
        "program": product,
        "product": product,
        "period": _normalize_period(pub.get("periodo")),
        "date": d,
        "url": url or _sala_prensa_url(entry.get("clave")),
        "url_consulta": url,
        "deliverables": deliverables,
        "comentario": pub.get("comentario"),
        "indicator": entry.get("clave"),
        "frequency": entry.get("frecuencia", "Mensual"),
        "category": _category_for_key(entry.get("clave")),
        "sigla": entry.get("clave"),
        "usar_para_frescura": entry.get("usar_para_frescura", True),
        "is_evento": entry.get("tipo") == "evento",
        "no_anunciada": False,
    }


def _sala_prensa_url(clave: str | None) -> str:
    if clave == "TIPOCAMBIO":
        return "https://www.banxico.org.mx/mercados/tasas-de-referencia.html"
    if clave == "RESERVAS":
        return "https://www.banxico.org.mx/publicaciones-y-prensa/reservas-internacionales/"
    if clave == "IED":
        return "https://www.gob.mx/se"
    return "https://www.inegi.org.mx/app/saladeprensa/calendario/"


def _category_for_key(key: str | None) -> str:
    cfg = _load_map()
    for section in ("inegi", "banxico", "se"):
        ind = cfg.get(section, {}).get("indicators", {}).get(key or "")
        if ind:
            return ind.get("category", "Actividad económica")
    rules = cfg.get("rules", {})
    if key in rules:
        return rules[key].get("category", "Financiero")
    mapping = {
        "PIB": "Actividad económica", "PIBSEC": "Actividad económica", "SIC": "Actividad económica",
        "IOAE": "Actividad económica",
        "IGAE": "Actividad económica", "IMAI": "Actividad económica", "EMIM": "Actividad económica",
        "INPC": "Precios", "INPP": "Precios", "CONSUMO": "Consumo e inversión",
        "IMFBCF": "Consumo e inversión", "DESOCUP": "Mercado laboral", "EMOE": "Mercado laboral",
        "BCMM": "Sector externo", "IED": "Sector externo",
        "TIPOCAMBIO": "Financiero", "TASA": "Financiero", "RESERVAS": "Financiero",
    }
    return mapping.get(key, "Actividad económica")


def _frequency_for_key(key: str | None) -> str:
    cfg = _load_map()
    for section in ("inegi", "banxico", "se"):
        ind = cfg.get(section, {}).get("indicators", {}).get(key or "")
        if ind:
            return ind.get("frequency", "Mensual")
    mapping = {
        "PIB": "Trimestral", "PIBSEC": "Trimestral", "SIC": "Mensual", "IOAE": "Mensual",
        "IGAE": "Mensual",
        "IMAI": "Mensual", "EMIM": "Mensual", "INPC": "Mensual", "INPP": "Mensual",
        "CONSUMO": "Mensual", "IMFBCF": "Mensual", "DESOCUP": "Mensual", "EMOE": "Mensual",
        "BCMM": "Mensual", "IED": "Trimestral", "TIPOCAMBIO": "Diaria",
        "TASA": "Decisiones de política monetaria", "RESERVAS": "Semanal",
    }
    return mapping.get(key, "Mensual")


def _display_name(key: str, product: str | None) -> str:
    meta = _load_meta()
    prof = meta.get("profile", {}).get(key, {})
    if prof.get("nombre"):
        return prof["nombre"]
    scaffold = meta.get("scaffolds", {}).get(key, {})
    if scaffold.get("nombre"):
        return scaffold["nombre"]
    return product or key


def _se_calendar(years: list[int], current_year: int) -> tuple[list[dict], dict]:
    """Conserva el alcance del comunicado al pasar de un calendario anual al siguiente."""
    dated, pending, reports = {}, {}, {}
    sources = []
    for year in sorted(years):
        rows, reports[year] = calendar_se.fetch(year, SRC_DIR)
        if rows:
            sources.append(f"{year}_se.json")
        # Solo el último respaldo con información de cada indicador define su próxima fecha.
        for key in {row["indicator"] for row in rows}:
            pending.pop(key, None)
        for row in rows:
            key = row["indicator"]
            if row.get("no_anunciada"):
                pending[key] = row
            else:
                dated[key, row["period"]] = row
    events = list(dated.values())
    events.extend(row for key, row in pending.items() if (key, row["period"]) not in dated)
    report = reports[current_year]
    if sources and sources != [f"{current_year}_se.json"]:
        message = report.get("message", "")
        report = {**report, "count": len(events),
                  "message": f"{message} Respaldos consultados con eventos: {', '.join(sources)}.".strip()}
    return events, report


def _load_fallback_events(years: list[int]) -> list[dict]:
    """Carga eventos desde los respaldos anuales en data/calendar_sources/."""
    events: list[dict] = []
    for year in years:
        for suffix, source_name in ("", "INEGI Sala de Prensa"), ("_banxico", "Banco de México"):
            path = SRC_DIR / f"{year}{suffix}.json"
            if not path.exists():
                continue
            try:
                src = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            for entry in src.get("entries", []):
                for pub in entry.get("publicaciones", []):
                    ev = _fallback_publicacion_to_event(pub, entry, year, source_name)
                    if ev:
                        events.append(ev)
                if entry.get("proxima_no_anunciada"):
                    ev = {
                        "source": source_name,
                        "institution": entry.get("institucion", "Secretaría de Economía"),
                        "program": entry.get("producto") or entry.get("indicador"),
                        "product": entry.get("producto") or entry.get("indicador"),
                        "period": _normalize_period(entry.get("proxima_periodo")),
                        "date": None,
                        "url": "",
                        "url_consulta": "",
                        "deliverables": [],
                        "comentario": entry.get("proxima_comentario", "Próxima fecha oficial no anunciada"),
                        "indicator": entry.get("clave"),
                        "frequency": entry.get("frecuencia", "Trimestral"),
                        "category": _category_for_key(entry.get("clave")),
                        "sigla": entry.get("clave"),
                        "usar_para_frescura": entry.get("usar_para_frescura", True),
                        "is_evento": False,
                        "no_anunciada": True,
                    }
                    events.append(ev)
                # Regla sin fechas (ej. TIPOCAMBIO)
                if not entry.get("publicaciones") and entry.get("regla_publicacion") and not entry.get("proxima_no_anunciada"):
                    ev = {
                        "source": source_name,
                        "institution": entry.get("institucion", "Banco de México"),
                        "program": entry.get("indicador") or entry.get("producto"),
                        "product": entry.get("producto") or entry.get("indicador"),
                        "period": entry.get("proxima_periodo") or "Por determinar",
                        "date": None,
                        "url": entry.get("url") or _sala_prensa_url(entry.get("clave")),
                        "url_consulta": entry.get("url") or _sala_prensa_url(entry.get("clave")),
                        "deliverables": [],
                        "comentario": None,
                        "indicator": entry.get("clave"),
                        "frequency": entry.get("frecuencia", "Diaria"),
                        "category": _category_for_key(entry.get("clave")),
                        "sigla": entry.get("clave"),
                        "usar_para_frescura": entry.get("usar_para_frescura", False),
                        "is_evento": False,
                        "no_anunciada": False,
                        "regla_texto": entry.get("regla_publicacion"),
                        "es_regla": True,
                    }
                    events.append(ev)
    return events


def _dedup_events(events: list[dict]) -> list[dict]:
    """Elimina eventos duplicados por (indicador, fecha, periodo)."""
    seen: dict[tuple[str, str, str], dict] = {}
    # Una agenda provisional y el comunicado con corte pueden coexistir.
    dated = {e.get("date") for e in events if e.get("indicator") == "RESERVAS"
             and e.get("period") and e["period"] != calendar_banxico.RESERVAS_SIN_CORTE}
    for ev in events:
        key = ev.get("indicator", "")
        d = ev.get("date")
        d_key = d.isoformat() if d else "_"
        period = ev.get("period") or ""
        if key == "RESERVAS" and d in dated and period == calendar_banxico.RESERVAS_SIN_CORTE:
            continue
        tup = (key, d_key, period)
        if tup in seen:
            # Conservar el que tenga URL / entregables; si no, el primero.
            old = seen[tup]
            if key == "TASA":
                if ev.get("publication_evidence") and not old.get("publication_evidence"):
                    seen[tup] = ev
            elif ev.get("url") and not old.get("url"):
                seen[tup] = ev
            elif ev.get("deliverables") and not old.get("deliverables"):
                seen[tup] = ev
        else:
            seen[tup] = ev
    return list(seen.values())


def _build_events(as_of: date, offline: bool) -> tuple[list[dict], list[dict], dict]:
    """Obtiene eventos de todas las fuentes y genera las reglas."""
    cfg = _load_map()
    warnings: list[str] = []
    target_years = [as_of.year - 1, as_of.year, as_of.year + 1]

    # Fuentes principales
    inegi_events, inegi_status = calendar_inegi.fetch(target_years, CACHE_DIR, offline=offline)
    banxico_events, banxico_status = calendar_banxico.fetch(target_years, CACHE_DIR, offline=offline)
    se_events, se_status = _se_calendar(target_years, as_of.year)

    events: list[dict] = []
    events.extend(_map_inegi_events(inegi_events, cfg, warnings))
    events.extend(_map_banxico_events(banxico_events, cfg))
    events.extend(_map_se_events(se_events, cfg))

    # Rellenar los indicadores ausentes y los trimestres PIBT que falten.
    present = {ev.get("indicator") for ev in events}
    # INEGI se consulta por año. Una respuesta de enero del siguiente
    # año no cubre las publicaciones de diciembre del año en curso.
    covered_years = {
        (ev.get("indicator"), ev["date"].year)
        for ev in events if ev.get("date")
    }
    meta = _load_meta()
    target_keys = set(meta.get("principal", [])) | set(meta.get("complementario", []))
    missing_keys = target_keys - present
    pibt_periods = {
        period_to_ym(ev["period"]) or ev["period"]
        for ev in events if ev.get("indicator") == "PIBSEC"
    }
    imoam = {period_to_ym(e.get("period") or ""): e for e in events
             if e.get("indicator") == "IMOAM" and e.get("institution") == "INEGI"}
    for ev in _load_fallback_events(target_years):
        key = ev.get("indicator")
        if key == "IMOAM" and ev.get("date") and ev["date"].year == 2026:
            period = period_to_ym(ev["period"])
            current = imoam.get(period)
            if period and current is None:
                events.append(ev)
                imoam[period] = ev
            elif current and current.get("date") == ev["date"] and not _direct_inegi_pdf(current.get("url")):
                current.update(url=ev["url"], deliverables=ev["deliverables"])
        elif key == "PIBSEC":
            period = period_to_ym(ev["period"]) or ev["period"]
            if period not in pibt_periods:
                events.append(ev)
                pibt_periods.add(period)
        elif key in missing_keys or (
            key in target_keys and ev.get("institution") == "INEGI"
            and ev.get("date") and ev["date"].year == as_of.year
            and (key, as_of.year) not in covered_years
        ):
            events.append(ev)

    events = [_precise_event(e) for e in _dedup_events(events)]

    # Reglas
    rules: list[dict] = []
    rules_cfg = cfg.get("rules", {})
    for rkey, rmeta in rules_cfg.items():
        rules.append({
            "indicator": rkey,
            "name": rmeta.get("name", rkey),
            "product": rmeta.get("product", rkey),
            "frequency": rmeta.get("frequency", "Diaria"),
            "institution": rmeta.get("institution", ""),
            "category": rmeta.get("category", "Financiero"),
            "rule_text": rmeta.get("rule_text", ""),
            "next_period": None,
            "url": rmeta.get("url", _sala_prensa_url(rkey)),
            "type": "rule",
        })

    # Regla de IED si no hay próxima fecha exacta
    ied_events = [e for e in events if e.get("indicator") == "IED" and e.get("date")]
    ied_future = [e for e in ied_events if e.get("date") and e["date"] > as_of]
    if not ied_future:
        ied_rule = rules_cfg.get("IED", {})
        if ied_rule:
            # Evitar duplicar si ya existe
            if not any(r["indicator"] == "IED" for r in rules):
                rules.append({
                    "indicator": "IED",
                    "name": ied_rule.get("name", "Inversión Extranjera Directa"),
                    "product": ied_rule.get("product", "IED"),
                    "frequency": ied_rule.get("frequency", "Trimestral"),
                    "institution": ied_rule.get("institution", "Secretaría de Economía"),
                    "category": ied_rule.get("category", "Sector externo"),
                    "rule_text": ied_rule.get("rule_text", ""),
                    "next_period": None,
                    "url": ied_rule.get("url", "https://www.gob.mx/se"),
                    "type": "rule",
                })

    sources_status = {
        "INEGI Sala de Prensa": {**inegi_status, "url": "https://www.inegi.org.mx/app/saladeprensa/calendario/"},
        "Banco de México calendario": {**banxico_status, "url": "https://www.banxico.org.mx/publicaciones-y-prensa/calendario-de-publicaciones-banco-de-mexico/"},
        "Secretaría de Economía (manual)": {**se_status},
    }
    return events, rules, sources_status


def _precise_event(ev: dict) -> dict:
    """Preserva la identidad del producto y la periodicidad del evento concreto."""
    ev = dict(ev)
    period = ev.get("period") or ""
    if ev.get("indicator") == "DESOCUP" and re.search(r"trimestre|[1-4]T\b", period, re.I):
        ev["frequency"] = "Trimestral"
        ev["product"] = "ENOE · Resultados trimestrales"
        ev["usar_para_frescura"] = False  # La ficha DESOCUP y su nota son mensuales.
    elif ev.get("indicator") == "DESOCUP":
        ev["product"] = "ENOE · Indicadores mensuales de ocupación y empleo"
    if ev.get("indicator") == "BCMM" and "no se elabora" in (ev.get("comentario") or "").lower():
        ev["product"] = "BCMM · Difusión de datos sin boletín"
        ev["usar_para_frescura"] = False
    return ev


def _confirm_reserves(events: list[dict], indicators: dict, as_of: date) -> None:
    """La fecha programada no acredita la difusión del saldo semanal de Banxico."""
    import math
    from collections import Counter

    series = indicators.get("RESERVAS") or {}
    rows = series.get("observations") or []
    weeks = set()
    if (series.get("fuente") or {}).get("serie") == "SF43707":
        counts = Counter(row.get("period") for row in rows if isinstance(row, dict)
                         and isinstance(row.get("period"), str))
        for row in rows:
            if not isinstance(row, dict):
                continue
            period = row.get("period")
            values = row.get("values")
            if not isinstance(period, str) or counts[period] != 1:
                continue
            if not isinstance(values, list) or not values:
                continue
            level = values[0]
            if type(level) not in (float, int) or not math.isfinite(level) or level <= 0:
                continue
            try:
                week = date.fromisoformat(period)
            except ValueError:
                continue
            if week.isoformat() == period and week <= as_of:
                weeks.add(_display_date(week))
    for event in events:
        if event.get("indicator") == "RESERVAS":
            day = event.get("date")
            event["publication_evidence"] = bool(day and day <= as_of and event.get("period") in weeks)


def _new_status(ev: dict, as_of: date) -> str:
    d = ev.get("date")
    if d is None:
        return "próximo"
    if d <= as_of:
        if ev.get("indicator") in {"TASA", "RESERVAS"} and not ev.get("publication_evidence"):
            return "por_confirmar"
        if (ev.get("institution") == "INEGI" and ev.get("usar_para_frescura", True)
                and not ev.get("verification", {}).get("publication_confirmed")):
            return "por_confirmar"
        return "publicado"
    return "próximo"


def _legacy_status(ev: dict, as_of: date) -> str:
    if ev.get("indicator") == "RESERVAS":
        return _new_status(ev, as_of)
    if ev.get("no_anunciada"):
        return "no_anunciada"
    if ev.get("es_regla"):
        return "regla"
    if ev.get("is_evento"):
        return "evento"
    d = ev.get("date")
    if d is None:
        return "regla"
    if d <= as_of:
        return "publicado"
    return "próximo"


def _to_new_event(ev: dict, as_of: date) -> dict:
    d = ev.get("date")
    status = _new_status(ev, as_of)
    url = ev.get("url") or _sala_prensa_url(ev.get("indicator"))
    deliverables = ev.get("deliverables", [])
    if not deliverables and ev.get("indicator") != "TASA":
        deliverables = [{
            "type": "comunicado",
            "format": "html",
            "url": url,
            "label": "Boletín / página oficial",
            "size": None,
        }]
    return {
        "indicator": ev["indicator"],
        "program": ev.get("program"),
        "product": ev.get("product"),
        "publication_date": d.isoformat() if d else None,
        "publication_date_display": _display_date(d),
        "reference_period": ev.get("period") or "",
        "frequency": ev.get("frequency") or _frequency_for_key(ev.get("indicator")),
        "status": status,
        "source": ev.get("source"),
        "institution": ev.get("institution"),
        "category": ev.get("category") or _category_for_key(ev.get("indicator")),
        "sigla": ev.get("sigla") or ev.get("indicator"),
        "type": "event",
        "url": url,
        "deliverables": deliverables,
        "comentario": ev.get("comentario"),
        "anio": d.year if d else None,
        "mes": d.month if d else None,
        "fecha_iso": d.isoformat() if d else None,
        **({"solo_agenda": True, "usar_para_frescura": False} if ev.get("solo_agenda") else {}),
        **({"alcance": ev["alcance"]} if ev.get("alcance") else {}),
        **ev.get("verification", {}),
        **({"publication_confirmed": bool(ev.get("publication_evidence") and d and d <= as_of)}
           if ev.get("indicator") in {"TASA", "RESERVAS"} else {}),
    }


def _to_legacy_item(ev: dict, as_of: date) -> dict:
    d = ev.get("date")
    status = _legacy_status(ev, as_of)
    if ev.get("es_regla"):
        fecha_publicacion = None
        fecha_iso = None
        anio = None
        mes = None
    elif ev.get("no_anunciada"):
        if d:
            fecha_publicacion = _display_date(d)
            fecha_iso = d.isoformat()
            anio, mes = d.year, d.month
        else:
            fecha_publicacion = "Por anunciar"
            fecha_iso = "9999-12-31"
            anio = None
            mes = None
    else:
        fecha_publicacion = _display_date(d) if d else None
        fecha_iso = d.isoformat() if d else None
        anio = d.year if d else None
        mes = d.month if d else None

    item: dict = {
        "clave": ev["indicator"],
        "indicador": _display_name(ev["indicator"], ev.get("product")),
        "producto": ev.get("product"),
        "institucion": ev.get("institution"),
        "frecuencia": ev.get("frequency") or _frequency_for_key(ev.get("indicator")),
        "regla_publicacion": ev.get("regla_texto") or None,
        "usar_para_frescura": ev.get("usar_para_frescura", True),
        "fecha_publicacion": fecha_publicacion,
        "fecha_iso": fecha_iso,
        "anio": anio,
        "mes": mes,
        "periodo_referencia": ev.get("period") or ("Por determinar" if ev.get("es_regla") else ("Próximo periodo" if ev.get("no_anunciada") else "")),
        "estatus": status,
        **({"solo_agenda": True, "usar_para_frescura": False} if ev.get("solo_agenda") else {}),
        **ev.get("verification", {}),
        **({"publication_confirmed": bool(ev.get("publication_evidence") and d and d <= as_of)}
           if ev.get("indicator") in {"TASA", "RESERVAS"} else {}),
        "url_boletin": ev.get("url") or _sala_prensa_url(ev.get("indicator")),
    }
    if ev.get("alcance"):
        item["alcance"] = ev["alcance"]
    if ev.get("comentario"):
        item["comentario"] = ev["comentario"]
    return item


def _to_legacy_rule(rule: dict) -> dict:
    return {
        "clave": rule["indicator"],
        "indicador": rule["name"],
        "producto": rule["product"],
        "institucion": rule["institution"],
        "frecuencia": rule["frequency"],
        "regla_publicacion": rule["rule_text"],
        "usar_para_frescura": rule.get("usar_para_frescura", False),
        "fecha_publicacion": None,
        "fecha_iso": None,
        "anio": None,
        "mes": None,
        "periodo_referencia": rule.get("next_period") or "Por determinar",
        "estatus": "regla",
        "url_boletin": rule.get("url"),
    }


def _build_new_payload(events: list[dict], rules: list[dict], sources_status: dict, as_of: date) -> dict:
    new_events = [_to_new_event(ev, as_of) for ev in events if not ev.get("es_regla")]
    for rule in rules:
        rule.setdefault("status", "regla")
    # Ordenar eventos por fecha (None al final)
    new_events.sort(key=lambda x: (x["publication_date"] or "9999-12-31", x["indicator"]))

    upcoming = sorted(
        [e for e in new_events if e["status"] == "próximo"],
        key=lambda x: (x["publication_date"] or "9999-12-31", x["indicator"]),
    )[:20]
    recent = sorted(
        [e for e in new_events if e["status"] == "publicado" and e.get("publication_confirmed") is not False],
        key=lambda x: (x["publication_date"] or "", x["indicator"]),
        reverse=True,
    )[:20]

    years = sorted({e["anio"] for e in new_events if e.get("anio")} | {as_of.year - 1, as_of.year, as_of.year + 1})

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": as_of.isoformat(),
        "fuente": "Calendario oficial de difusión",
        "sources": sources_status,
        "years": years,
        "events": new_events,
        "rules": rules,
        "upcoming": upcoming,
        "recent": recent,
        "categories": _load_map().get("categories", {}),
    }


def _build_legacy_payload(events: list[dict], rules: list[dict], as_of: date, sources_status: dict) -> dict:
    items: list[dict] = []
    for ev in events:
        if ev.get("es_regla"):
            continue
        if ev.get("no_anunciada"):
            items.append(_to_legacy_item(ev, as_of))
        else:
            items.append(_to_legacy_item(ev, as_of))
    for rule in rules:
        items.append(_to_legacy_rule(rule))

    def _sort_key(x):
        iso = x.get("fecha_iso")
        return (iso or "", 0 if iso else 1, x["indicador"])

    items.sort(key=_sort_key)

    # actualizado: usar la fecha más reciente de consulta de las fuentes, o as_of
    actualizado = as_of.isoformat()
    for st in sources_status.values():
        if st.get("consulted_at") and st["consulted_at"] > actualizado:
            actualizado = st["consulted_at"]

    return {
        "_comment": "Generado por scripts/build_calendar.py a partir de fuentes oficiales y respaldos. No editar a mano.",
        "fuente": " | ".join(s for s in sources_status) or "Calendario oficial de difusión",
        "actualizado": actualizado,
        "as_of": as_of.isoformat(),
        "anios": sorted({e.get("anio") for e in items if e.get("anio")}),
        "items": items,
    }


def build(as_of: date | None = None, offline: bool | None = None, *, indicators: dict | None = None) -> dict:
    """Construye el calendario legacy y, como efecto colateral, escribe ambos JSON.

    Devuelve el diccionario legacy para mantener compatibilidad con build_data.py.
    """
    if as_of is None:
        as_of = data_as_of()
    if offline is None:
        offline = _under_pytest()

    events, rules, sources_status = _build_events(as_of, offline)
    if indicators is None:
        try:
            indicators = json.loads((DATA_DIR / "indicadores.json").read_text("utf-8")).get("indicators", {})
        except (OSError, ValueError):
            indicators = {}
    _supplement_current_imoam(events, as_of, indicators)
    _confirm_reserves(events, indicators, as_of)
    prior = _prior_publication_evidence(NEW_OUT)
    archive = _archive_index(DATA_DIR / "notas")
    for event in events:
        event["verification"] = _publication_evidence(event, as_of, indicators, prior, archive)

    new_payload = _build_new_payload(events, rules, sources_status, as_of)
    legacy_payload = _build_legacy_payload(events, rules, as_of, sources_status)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    NEW_OUT.write_text(json.dumps(new_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    LEGACY_OUT.write_text(json.dumps(legacy_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    target = NEW_OUT.with_suffix(".ics")
    content = calendar_bytes(new_payload)
    if content:
        target.write_bytes(content)
    else:
        target.unlink(missing_ok=True)
    return legacy_payload


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Construye el calendario de publicaciones.")
    ap.add_argument("--as-of", help="Fecha de referencia YYYY-MM-DD")
    ap.add_argument("--offline", action="store_true", help="No consultar fuentes en red")
    # Bajo pytest no se hacen llamadas de red salvo que se indique lo contrario.
    if _under_pytest() and argv is None:
        argv = []
    args = ap.parse_args(argv)
    as_of = date.fromisoformat(args.as_of) if args.as_of else data_as_of()
    offline = args.offline or _under_pytest()
    legacy = build(as_of=as_of, offline=offline)
    pub = sum(1 for it in legacy["items"] if it.get("estatus") == "publicado")
    prox = len(legacy["items"]) - pub
    print(f"OK: calendarios generados · {len(legacy['items'])} publicaciones "
          f"({pub} publicadas, {prox} próximas/reglas) · as_of={as_of.isoformat()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
