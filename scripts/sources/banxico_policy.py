"""Construye el historial de decisiones de política monetaria de Banxico.

Usa:
- la serie diaria SIE del indicador TASA para obtener niveles vigentes; y
- el calendario de publicaciones de Banxico (eventos del tipo TASA) para
  identificar fechas de anuncio, comunicados y dirección de la decisión.

El calendario de Banxico describe cada decisión con frases como:
  "El objetivo ... disminuye en 50 puntos base"
  "El objetivo ... se mantiene sin cambio en 6.50 por ciento"

A partir de ahí y de la serie diaria se genera una lista de decisiones con:
  announcement_date, effective_date, previous_rate, new_rate, decision,
  change_bp, comunicado_url.
"""
from __future__ import annotations

import json
import logging
import math
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .calendar_banxico import is_tasa_announcement

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
CAL_FILES = [DATA_DIR / "calendario.json", DATA_DIR / "calendario_publicaciones.json"]


def _load_calendar() -> dict | list:
    for f in CAL_FILES:
        try:
            cal = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(cal, (dict, list)):
            return cal
    return {}


def _comunicado_url(event: dict) -> str:
    deliveries = event.get("deliverables")
    if not isinstance(deliveries, list):
        deliveries = []
    for url in (event.get("url"), *(d.get("url") for d in deliveries
                                    if isinstance(d, dict) and d.get("type") == "comunicado")):
        if isinstance(url, str) and is_tasa_announcement(url):
            return url
    return ""


def _has_announcement(event: dict) -> bool:
    # Ediciones antiguas conservan el PDF oficial aunque no tengan confirmación.
    status = str(event.get("status") or "").lower()
    return status not in ("próximo", "proximo", "programado", "por_confirmar") and bool(_comunicado_url(event))


def tasa_calendar_events(cal: dict | list) -> list[dict]:
    rows = cal.get("events") if isinstance(cal, dict) else cal
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and
            (row.get("indicator") == "TASA" or row.get("sigla") == "TASA")]


def _tasa_events(cal: dict | list) -> list[dict]:
    out = [e for e in tasa_calendar_events(cal) if _has_announcement(e)
           and _parse_date(e.get("publication_date") or e.get("fecha_iso"))]
    out.sort(key=lambda x: x.get("publication_date") or x.get("fecha_iso"))
    return out


def _parse_date(s: str) -> date | None:
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def _rate_on_or_before(by_date: dict, target: date) -> float | None:
    if target in by_date:
        return by_date[target]
    for i in range(1, 60):
        d = target - timedelta(days=i)
        if d in by_date:
            return by_date[d]
    return None


def _first_change_after(by_date: dict, start: date) -> tuple[date, float, float] | None:
    """Busca la vigencia inmediata, sin atribuir a este anuncio otra reunión."""
    end = start + timedelta(days=7)
    sorted_dates = sorted(by_date.keys())
    prev = None
    for d in sorted_dates:
        if d > end:
            break
        if d < start:
            prev = by_date[d]
            continue
        if prev is not None and d >= start and abs(by_date[d] - prev) > 1e-6:
            return d, by_date[d], prev
        prev = by_date[d]
    return None


def _parse_decision_text(text: str) -> tuple[str | None, int | None]:
    """Infiere decisión y magnitud en puntos base a partir del texto del calendario."""
    text = (text or "").lower()
    if "disminuye" in text or "baj" in text or "recorte" in text:
        mag = _extract_bp(text)
        return "recorte", -mag if mag is not None else None
    if "aumenta" in text or "alza" in text or "incrementa" in text:
        mag = _extract_bp(text)
        return "alza", mag
    if "mantien" in text or "sin cambio" in text:
        return "sin cambio", 0
    return None, None


def _extract_bp(text: str) -> int | None:
    m = re.search(r"(\d+)\s*puntos?\s*base", text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)\s*pb", text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return None


def build_decisions(obs: list[dict], events: list[dict] | None = None) -> list[dict]:
    """Genera policy_decisions a partir de observaciones diarias y eventos del calendario."""
    if events is None:
        events = _tasa_events(_load_calendar())
    if not events:
        return []

    by_date = {}
    for o in obs:
        try:
            d = _parse_date(o["period"])
            val = o["values"][0]
            if d is not None and isinstance(val, (int, float)):
                by_date[d] = val
        except (ValueError, KeyError, IndexError, TypeError):
            continue

    decisions = []
    for e in events:
        if not _has_announcement(e):
            continue
        pub = e.get("publication_date") or e.get("fecha_iso")
        if not pub:
            continue
        pub_dt = _parse_date(pub)
        if not pub_dt:
            continue

        # Decisión inferida del texto del calendario
        text = e.get("program") or e.get("product") or ""
        text_decision, text_bp = _parse_decision_text(text)

        # Tasa vigente inmediatamente antes del anuncio
        previous_rate = _rate_on_or_before(by_date, pub_dt - timedelta(days=1))

        if text_decision is None:
            logging.getLogger(__name__).warning(
                "Banxico TASA %s: título no reconocido %r", pub, text[:180])
            continue
        if previous_rate is None:
            continue
        if text_decision in ("alza", "recorte"):
            change = _first_change_after(by_date, pub_dt)
            if change is None:
                # El comunicado ya está en agenda, pero SIE aún no acredita la vigencia.
                continue
            effective_dt, new_rate, _ = change
        else:
            new_rate = _rate_on_or_before(by_date, pub_dt)
            effective_dt = pub_dt

        change_bp = round((new_rate - previous_rate) * 100, 2)
        decision = "alza" if change_bp > 0 else "recorte" if change_bp < 0 else "sin cambio"
        if decision != text_decision or (text_bp is not None and change_bp != text_bp):
            continue
        # Cuando el título menciona el nivel objetivo, también debe coincidir con SIE.
        stated_rate = _stated_rate(text)
        if stated_rate is not None and abs(stated_rate - new_rate) > 1e-6:
            continue
        url = _comunicado_url(e)

        decisions.append({
            "announcement_date": pub,
            "effective_date": effective_dt.isoformat(),
            "announcement_date_display": e.get("publication_date_display") or "",
            "previous_rate": previous_rate,
            "new_rate": new_rate,
            "decision": decision,
            "change_bp": change_bp,
            "comunicado_url": url,
            "reference_period": e.get("reference_period") or e.get("publication_date_display") or "",
        })

    return decisions


def _stated_rate(text: str) -> float | None:
    match = re.search(r"\b(?:en|a)\s+(\d+(?:[.,]\d+)?)\s*(?:por\s+ciento|%)", text, re.IGNORECASE)
    return float(match[1].replace(",", ".")) if match else None


def _document_id(url: str) -> str:
    return unquote(urlsplit(url).path).casefold()


def _consistent_decision(row: dict) -> bool:
    if not isinstance(row, dict):
        return False
    url = row.get("comunicado_url")
    if not isinstance(url, str) or not is_tasa_announcement(url):
        return False
    announced = _parse_date(row.get("announcement_date"))
    effective = _parse_date(row.get("effective_date"))
    if (not announced or not effective or announced.isoformat() != row["announcement_date"]
            or effective.isoformat() != row["effective_date"]
            or not 0 <= (effective - announced).days <= 7):
        return False
    rates = [row.get(k) for k in ("previous_rate", "new_rate", "change_bp")]
    if not all(type(x) in (int, float) and math.isfinite(x) for x in rates):
        return False
    before, after, bp = rates
    expected = "alza" if bp > 0 else "recorte" if bp < 0 else "sin cambio"
    return round((after - before) * 100, 2) == bp and row.get("decision") == expected


def _correction_matches_neighbors(old: dict, replacement: dict, history: dict) -> bool:
    start = old["announcement_date"]
    end = replacement["announcement_date"]
    left = max((day for day in history if day < start), default=None)
    right = min((day for day in history if day > start), default=None)
    if left and (end <= left or replacement["effective_date"] < history[left]["effective_date"]):
        return False
    if right and (end >= right or replacement["effective_date"] > history[right]["effective_date"]):
        return False
    if not right and (end < start or replacement["effective_date"] < old["effective_date"]):
        # Una edición parcial no puede retroceder la última decisión visible o su vigencia.
        return False
    if left and history[left]["new_rate"] == old["previous_rate"]:
        if history[left]["new_rate"] != replacement["previous_rate"]:
            return False
    if right and old["new_rate"] == history[right]["previous_rate"]:
        if replacement["new_rate"] != history[right]["previous_rate"]:
            return False
    return True


def reconcile_decisions(previous: list[dict], current: list[dict], events: list[dict]) -> list[dict]:
    """Admite PDF históricos y exige confirmación para nuevas fechas tras el historial.
    Corrige solo con comunicado confirmado y datos SIE compatibles.
    Respeta el orden y la continuidad de las decisiones vecinas.
    Si falla la fuente, conserva las decisiones previas válidas.
    """
    history = {}
    known_documents = set()
    for row in previous:
        if _consistent_decision(row):
            doc = _document_id(row["comunicado_url"])
            if doc not in known_documents and row["announcement_date"] not in history:
                history[row["announcement_date"]] = row
                known_documents.add(doc)
    last_previous = max(history, default="")
    confirmed = {}
    for event in events:
        if event.get("publication_confirmed") is True and _has_announcement(event):
            key = (event.get("publication_date") or event.get("fecha_iso"), _document_id(_comunicado_url(event)))
            confirmed.setdefault(key, []).append(event)

    # La agenda histórica marcaba False incluso con PDF oficial. Una vez
    # observada una confirmación explícita, exigirla para altas posteriores
    # también al reconstruir el historial desde cero.
    first_confirmed = min((day for day, _ in confirmed if day), default="")
    # Si dos comunicados actuales se contradicen, no sobrescribir el historial.
    by_day: dict[str, list[dict]] = {}
    docs_to_days: dict[str, set[str]] = {}
    for row in current:
        if _consistent_decision(row):
            day = row["announcement_date"]
            values = by_day.setdefault(day, [])
            if row not in values:
                values.append(row)
            docs_to_days.setdefault(_document_id(row["comunicado_url"]), set()).add(day)
    for day, options in sorted(by_day.items()):
        if len(options) != 1:
            continue
        candidate = options[0]
        doc = _document_id(candidate["comunicado_url"])
        if len(docs_to_days[doc]) != 1:
            continue
        existing_day = next((key for key, row in history.items()
                             if _document_id(row["comunicado_url"]) == doc), None)
        old_day = existing_day or day
        old = history.get(old_day)
        if not old:
            if ((last_previous and day > last_previous) or (first_confirmed and day >= first_confirmed)) and not confirmed.get((day, doc)):
                continue
            if history:
                nearest = max((x for x in history if x < day), default=None)
                following = min((x for x in history if x > day), default=None)
                if nearest and candidate["effective_date"] < history[nearest]["effective_date"]:
                    continue
                if following and candidate["effective_date"] > history[following]["effective_date"]:
                    continue
            history[day] = candidate
            continue
        if old == candidate or (old_day != day and day in history):
            continue
        # Una copia antigua puede completar un hueco, pero no autoriza corregir otra edición.
        confirming = confirmed.get((day, doc), [])
        if any(old[k] != candidate[k] for k in ("previous_rate", "new_rate", "decision", "change_bp")):
            confirming = [event for event in confirming if _stated_rate(
                event.get("program") or event.get("product") or "") == candidate["new_rate"]
                or (candidate["decision"] != "sin cambio" and
                    _parse_decision_text(event.get("program") or event.get("product") or "")[1] == candidate["change_bp"])]
        if confirming and _correction_matches_neighbors(old, candidate, history):
            del history[old_day]
            history[day] = candidate
    return [history[day] for day in sorted(history)]


def regimen_from_observations(obs: list[dict]) -> list[dict]:
    """Reduce la serie diaria a fechas de inicio de cada nivel de tasa (regímenes)."""
    if not obs:
        return []
    out = []
    current = None
    for o in sorted(obs, key=lambda x: x.get("period", "")):
        val = o.get("values", [None])[0]
        if val is None:
            continue
        if current is None or abs(val - current) > 1e-6:
            out.append({"period": o["period"], "values": [val]})
            current = val
    return out
