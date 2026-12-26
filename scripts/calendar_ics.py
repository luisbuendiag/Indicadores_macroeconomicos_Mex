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
    reserve_labels = {}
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
        if key[0] == "RESERVAS":
            # Mantener cada cita y su UID al sustituir la agenda por el
            # boletín, aunque el cierre se adelante por un día festivo.
            from sources.calendar_banxico import reserves_uid_period
            indicator, product, period = key
            key = (indicator, product, reserves_uid_period(day))
            reserve_labels[key] = period
        selected[key] = day
        if (event.get("publication_confirmed") is True and day <= today
                and not event.get("solo_agenda")):
            confirmed[key, day] = _release_link(event)
    if not selected:
        return b""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Secretaría de Economía//Indicadores//ES",
             "CALSCALE:GREGORIAN", "X-WR-CALNAME:Secretaría de Economía · Publicaciones",
             "X-WR-TIMEZONE:America/Mexico_City"]
    for key, day in sorted(selected.items(), key=lambda entry: (entry[1], entry[0])):
        uid = sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()
        indicator, product, period = key
        period = reserve_labels.get(key, period)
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
