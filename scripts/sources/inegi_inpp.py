"""Conector INPP: consulta niveles, variaciones y componentes del BIE de INEGI.

Fuentes:
  - Nivel total con/sin petróleo y variaciones: BIE-BISE 910492, 910491,
    1800002/1801002/1802002 (con) y 1800001/1801001/1802001 (sin).
  - Uso intermedio sin petróleo y actividades primarias: BIE-BISE 910493, 1700003.
  - Subsectores: variaciones anuales del BIE 1801003-1801009.

Las variaciones porcentuales vienen de INEGI como números en porcentaje
(p. ej. 3.12) y se almacenan con fmt pct-raw. Los niveles son índices.
"""
from __future__ import annotations

import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime

from .base import SourceResult, USER_AGENT
from . import inegi

INPP_LINK = "https://www.inegi.org.mx/programas/inpp/2019a/"

# Especificaciones BIE. Los porcentajes se leen tal cual (pct-raw).
SPECS = [
    # Total con petróleo
    {"serie": "910492", "columna_objetivo": 0, "nombre": "INPP con petróleo (índice)", "link": INPP_LINK},
    {"serie": "1800002", "columna_objetivo": 1, "nombre": "INPP con petróleo var. mensual (%)", "link": INPP_LINK},
    {"serie": "1801002", "columna_objetivo": 2, "nombre": "INPP con petróleo var. anual (%)", "link": INPP_LINK},
    {"serie": "1802002", "columna_objetivo": 3, "nombre": "INPP con petróleo var. acumulada (%)", "link": INPP_LINK},
    # Total sin petróleo (bienes y servicios finales)
    {"serie": "910491", "columna_objetivo": 4, "nombre": "INPP sin petróleo (índice)", "link": INPP_LINK},
    {"serie": "1800001", "columna_objetivo": 5, "nombre": "INPP sin petróleo var. mensual (%)", "link": INPP_LINK},
    {"serie": "1801001", "columna_objetivo": 6, "nombre": "INPP sin petróleo var. anual (%)", "link": INPP_LINK},
    {"serie": "1802001", "columna_objetivo": 7, "nombre": "INPP sin petróleo var. acumulada (%)", "link": INPP_LINK},
    # Uso intermedio sin petróleo y actividades primarias (se computa yoy desde nivel)
    {"serie": "910493", "columna_objetivo": 8, "transform": "yoy", "factor": 1, "nombre": "Mercancías y servicios de uso intermedio sin petróleo var. anual (%)", "link": INPP_LINK},
    {"serie": "1700003", "columna_objetivo": 9, "transform": "yoy", "factor": 1, "nombre": "Actividades primarias var. anual (%)", "link": INPP_LINK},
    # Subsectores: variación anual oficial del BIE
    {"serie": "1801003", "columna_objetivo": 10, "nombre": "Agricultura var. anual (%)", "link": INPP_LINK},
    {"serie": "1801005", "columna_objetivo": 11, "nombre": "Minería con petróleo var. anual (%)", "link": INPP_LINK},
    {"serie": "1801007", "columna_objetivo": 12, "nombre": "Construcción var. anual (%)", "link": INPP_LINK},
    {"serie": "1801008", "columna_objetivo": 13, "nombre": "Manufacturas var. anual (%)", "link": INPP_LINK},
    {"serie": "1801009", "columna_objetivo": 14, "nombre": "Transportes var. anual (%)", "link": INPP_LINK},
]


def _head_ok(url: str, timeout: int = 15) -> bool:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout) as r:
                ctype = r.headers.get("Content-Type", "")
                return "pdf" in ctype.lower() or r.headers.get("Content-Length") is not None
        except Exception:
            return False


def expected_bulletin_url(period: str | None) -> str | None:
    """El archivo se fecha por publicación: referencia diciembre -> enero siguiente."""
    ym=inegi.label_to_ym(period) if period else None
    if not ym:return None
    year,month=map(int,ym.split('-'));year+=month//12;month=month%12+1
    return f'https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/inpp/inpp{year}_{month:02d}.pdf'


def _first_page(url: str) -> str:
    import io,pdfplumber
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':USER_AGENT}),timeout=25) as response:
        if response.url!=url:raise ValueError('Destino de boletín distinto al solicitado')
        data=response.read(20_000_001)
    if len(data)>20_000_000 or not data.startswith(b'%PDF'):raise ValueError('PDF no válido')
    with pdfplumber.open(io.BytesIO(data)) as doc:return doc.pages[0].extract_text() or ''


def _discover_bulletin(period: str | None) -> dict | None:
    """Nunca atribuir al periodo solicitado un PDF de otro mes por existir su URL."""
    from . import inegi_bulletin as B
    url=expected_bulletin_url(period)
    if not url:return None
    try:
        text=_first_page(url);ref=B._extract_data_month(text)
        if '(INPP)' not in text or not ref or f'{ref[0]:04d}-{ref[1]:02d}'!=inegi.label_to_ym(period):return None
        metadata = B._extract_bulletin_meta(text, B._extract_pub_date(text))
        return dict(url=url, periodo_boletin=period,
                    producto_boletin='Índice Nacional de Precios Productor',
                    metodo='INEGI boletín PDF', **metadata)
    except Exception:return None


def fetch(config: dict | None = None, start_year: int = 2018) -> SourceResult:
    """Consulta el BIE para el INPP y devuelve un SourceResult."""
    token = os.environ.get("INEGI_TOKEN")
    if not token:
        return SourceResult(False, warnings=["inegi_inpp: INEGI_TOKEN ausente; se omite"])

    # Usa el motor genérico del conector inegi con las especificaciones propias.
    res = inegi.fetch({"inegi": {"INPP": SPECS}}, start_year=start_year)
    if not res.ok or "INPP" not in res.data:
        return res

    items = res.data["INPP"]
    if not isinstance(items, list):
        items = [items]

    # Cambiar metodo para que build_data no sobrescriba la serie principal del
    # perfil y para identificar el origen específico del INPP.
    for it in items:
        it["metodo"] = "INEGI BIE API (INPP)"

    # Descubrir boletín oficial para el último periodo con datos.
    last_item = items[0]
    last_period = last_item.get("api_meta", {}).get("ultima_observacion")
    if last_period:
        bulletin = _discover_bulletin(last_period)
        if bulletin:
            items.append({
                "target_column": -1,
                "api_total": [],
                "serie": "inpp_boletin",
                "metodo": "INEGI BIE API (INPP)",
                "link": bulletin["url"],
                "periodo_boletin": bulletin["periodo_boletin"],
                "tipo_documento": bulletin["tipo_documento"],
                "numero_boletin": bulletin.get("numero_boletin"),
                "fecha_publicacion": bulletin["fecha_publicacion"],
                "producto_boletin": bulletin["producto_boletin"],
            })

    res.data["INPP"] = items
    return res
