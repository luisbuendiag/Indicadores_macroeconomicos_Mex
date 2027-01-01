"""Suscripción de día completo. Las fechas civiles vienen del calendario de México."""
from datetime import date, timedelta
from hashlib import sha256
import json
import re


def escape(value):
    return (str(value).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
            .replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n"))


def fold(line):
    part = ""
    size = 0
    for char in line:
        length = len(char.encode("utf-8"))
        if size + length > 75:
            yield part
            part, size = " ", 1
        part += char
        size += length
    yield part


AGENDA_URL = "https://luisbuendiag.github.io/Indicadores_macroeconomicos_Mex/#calendario"


def _release_link(event):
    """La agenda conserva su enlace general cuando falta un comunicado directo."""
    from urllib.parse import quote

    if event.get("indicator") == "RESERVAS":
        url = event.get("url")
        pattern = r"https://www\.banxico\.org\.mx/publicaciones-y-prensa/estado-de-cuenta-semanal/\{[a-f0-9-]+\}\.pdf"
    elif event.get("indicator") == "TASA":
        url = event.get("url")
        pattern = r"https://www\.banxico\.org\.mx/publicaciones-y-prensa/anuncios-de-las-decisiones-de-politica-monetaria/\{[a-f0-9-]+\}\.pdf"
    else:
        url = event.get("publication_evidence_url")
        pattern = r"https://www\.inegi\.org\.mx/contenidos/saladeprensa/boletines/(?:[a-z0-9_-]+/)+[a-z0-9_.-]+\.pdf"
    if isinstance(url, str) and re.fullmatch(pattern, url, re.I):
        return quote(url, safe=":/")
    return AGENDA_URL


def calendar_bytes(payload):
    today = date.fromisoformat(payload["as_of"])
    first = today - timedelta(days=92)
    selected = {}
    confirmed = {}
    reserve_days = {}
    reserve_primary = {}
    reserve_dated = set()
    reserve_pending = set()
    for event in payload["events"]:
        try:
            day = date.fromisoformat(event.get("publication_date") or "")
        except ValueError:
            continue
        if day < first:
            continue
        key = tuple(str(event.get(k) or "").strip()
                    for k in ("indicator", "product", "reference_period"))
        if not all(key):
            continue
        eligible = (event.get("publication_confirmed") is True and day <= today
                    and not event.get("solo_agenda"))
        if key[0] == "RESERVAS":
            from sources import calendar_banxico as bx
            indicator, product, period = key
            # El viernes identifica la cita original. La evidencia corresponde
            # solo a un día de difusión y un cierre, incluso en la misma semana.
            week = (indicator, product, bx.reserves_uid_period(day))
            key = (*week, day.isoformat(), period)
            cutoff = bx.reserves_cutoff(period, day)
            if cutoff:
                reserve_dated.add((product, day))
            else:
                eligible = False
            # Un cierre de otra semana no debe apropiarse de la cita original.
            # Si hay dos difusiones, distinguir la segunda por su fecha civil.
            friday = bx.reserves_uid_friday(day)
            if period == bx.RESERVAS_SIN_CORTE:
                reserve_pending.add(key)
            if key in reserve_pending or (cutoff and cutoff.isocalendar()[:2] == friday.isocalendar()[:2]):
                reserve_days[week] = min(day, reserve_days.get(week, day))
                candidate = (cutoff or date.min, key)
                if (week, day) not in reserve_primary or candidate > reserve_primary[week, day]:
                    reserve_primary[week, day] = candidate
        selected[key] = day
        if eligible:
            confirmed[key, day] = _release_link(event)
    if not selected:
        return b""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Secretaría de Economía//Indicadores//ES",
             "CALSCALE:GREGORIAN", "X-WR-CALNAME:Secretaría de Economía · Publicaciones",
             "X-WR-TIMEZONE:America/Mexico_City"]
    for key, day in sorted(selected.items(), key=lambda entry: (entry[1], entry[0])):
        indicator, product, period = key[0], key[1], key[-1]
        uid_key = key
        if indicator == "RESERVAS":
            if key in reserve_pending and (product, day) in reserve_dated:
                continue
            week = key[:3]
            primary = reserve_primary.get((week, day))
            if primary and primary[1] == key:
                uid_key = week if day == reserve_days[week] else key[:4]
        uid = sha256(json.dumps(uid_key, ensure_ascii=False).encode()).hexdigest()
        lines.extend(["BEGIN:VEVENT", f"UID:{uid}@luisbuendiag.github.io",
                      f"DTSTAMP:{today:%Y%m%d}T060000Z",
                      f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                      f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                      "SUMMARY:" + escape(f"{indicator} · {period}"),
                      "DESCRIPTION:" + escape(product),
                      "URL:" + confirmed.get((key, day), AGENDA_URL),
                      "STATUS:" + ("CONFIRMED" if (key, day) in confirmed else "TENTATIVE"),
                      "TRANSP:TRANSPARENT", "END:VEVENT"])
    lines.append("END:VCALENDAR")
    return "".join(part + "\r\n" for line in lines for part in fold(line)).encode("utf-8")
