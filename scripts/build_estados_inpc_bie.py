"""N-039: INPC por entidad federativa, automático en cada corte (decisión de Luis, 27-nov-2026).

Consulta por la API del BIE (misma llave INEGI_TOKEN y mismo endpoint que el INPC nacional)
las 32 series «Índice general» por entidad federativa y la serie nacional equivalente del
árbol oficial de índices de precios del INEGI (base 2Q julio 2018 = 100, canasta 2024).

Validaciones (si alguna falla se lanza ValueError y refresh_estados conserva la edición anterior):
  1. Las 33 series traen el periodo de la ficha INPC nacional del sitio y sus comparables
     (mes anterior y mismo mes del año anterior).
  2. La serie nacional del árbol coincide con la ficha INPC del sitio, que ya se coteja contra
     el boletín mensual: mismo nivel (3 decimales) y mismas tasas mensual y anual (2 decimales).
  3. Ningún periodo retrocede respecto de la edición estatal ya publicada.

No escribe archivos ni publica: devuelve la edición en el contrato v1 de build_estados.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

ARBOL = "https://www.inegi.org.mx/app/indicesdepreciosv2/Estructura.aspx?idEstructura="
GRUPO = "112001700070"
BOLETIN = "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/{year}/inpc/inpc_2q{year}_{month:02d}.pdf"
SERIE_NACIONAL = "865586"
# «Índice general» de cada entidad en el árbol 112001700070 (verificado en el sitio del INEGI el
# 27-nov-2026: 01 Aguascalientes = 894950 … 32 Zacatecas = 908280, una cada 430).
SERIES_ESTATALES = {f"{n:02d}": str(894950 + 430 * (n - 1)) for n in range(1, 33)}
ABBR = "Ene Feb Mar Abr May Jun Jul Ago Sep Oct Nov Dic".split()
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def _q(value, places):
    return Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP)


def _ym_shift(ym, months):
    y, m = map(int, ym.split("-"))
    total = y * 12 + (m - 1) + months
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def periodo_nacional(indicadores):
    """Periodo, nivel y tasas de la ficha INPC publicada en el sitio (validada contra el boletín)."""
    inpc = indicadores["indicators"]["INPC"]
    last = inpc["observations"][-1]
    label = last["period"]
    mon, yy = label.split()
    ym = f"20{yy}-{ABBR.index(mon) + 1:02d}"
    nivel, mensual, anual = last["values"][:3]
    if None in (nivel, mensual, anual):
        raise ValueError("La ficha INPC nacional no trae nivel y tasas del último mes")
    return ym, Decimal(str(nivel)), Decimal(str(mensual)), Decimal(str(anual))


def fecha_publicacion(indicadores, ym):
    """Fecha oficial del boletín (de la ficha INPC) y su URL; solo si corresponde al periodo."""
    inpc = indicadores["indicators"]["INPC"]
    year, month = map(int, ym.split("-"))
    if (inpc.get("periodo_referencia_oficial") or "").casefold() != f"{MESES[month - 1]} de {year}":
        raise ValueError("La fecha oficial de la ficha INPC no corresponde al periodo")
    day, _, mes, _, anio = inpc["fecha_publicacion_oficial"].split()
    publicado = date(int(anio), MESES.index(mes.casefold()) + 1, int(day))
    py, pm = (year + 1, 1) if month == 12 else (year, month + 1)
    if (publicado.year, publicado.month) != (py, pm):
        raise ValueError("La publicación no es del mes posterior al periodo INPC")
    return publicado, BOLETIN.format(year=py, month=pm)


def _tres(obs, ym, serie):
    by_ym = {o["ym"]: o["value"] for o in obs}
    need = [ym, _ym_shift(ym, -1), _ym_shift(ym, -12)]
    vals = [by_ym.get(p) for p in need]
    if any(v is None or not v > 0 for v in vals):
        raise ValueError(f"Serie {serie} sin {', '.join(p for p, v in zip(need, vals) if v is None)}")
    return [Decimal(str(v)) for v in vals]


def _registro(serie, vals, publicado):
    ahora, mes, anio = vals
    anual = (ahora / anio - 1) * 100
    mensual = (ahora / mes - 1) * 100
    return {"valor": float(_q(anual, ".01")), "variacion_mensual": float(_q(mensual, ".01")),
            "nivel_indice": float(ahora), "nivel_mes_anterior": float(mes), "nivel_anio_anterior": float(anio),
            "serie": serie, "url": f"{ARBOL}{GRUPO}", "publicado_en": publicado.isoformat()}


def build_inpc_bie(catalog, indicadores, fetch_series, now: datetime, previo_periodo=None):
    """fetch_series(serie) -> lista de {ym, value} (inegi._parse_series del BIE)."""
    ym, nivel, mensual, anual = periodo_nacional(indicadores)
    if previo_periodo and previo_periodo > ym:
        raise ValueError("El periodo INPC estatal retrocede")
    publicado, boletin = fecha_publicacion(indicadores, ym)

    nacional = _tres(fetch_series(SERIE_NACIONAL), ym, SERIE_NACIONAL)
    reg_nac = _registro(SERIE_NACIONAL, nacional, publicado)
    if (_q(nacional[0], ".001") != _q(nivel, ".001")
            or _q(reg_nac["variacion_mensual"], ".01") != _q(mensual, ".01")
            or _q(reg_nac["valor"], ".01") != _q(anual, ".01")):
        raise ValueError("La serie nacional del árbol no coincide con la ficha INPC del sitio")

    claves = [e["clave"] for e in catalog["entidades"]]
    if sorted(claves) != sorted(SERIES_ESTATALES):
        raise ValueError("El catálogo no tiene las 32 entidades esperadas")
    registros = {}
    for clave in claves:
        serie = SERIES_ESTATALES[clave]
        registros[clave] = _registro(serie, _tres(fetch_series(serie), ym, serie), publicado)

    return {"version": 1, "estado": "oficial", "actualizado": now.isoformat(timespec="seconds"),
        "indicadores": [{"clave": "INPC", "sigla": "INPC", "nombre": "Inflación anual (INPC)",
            "fuente": "INEGI (INPC)", "url": f"{ARBOL}{GRUPO}", "url_fuente": f"{ARBOL}{GRUPO}", "periodo": ym,
            "medida": "Variación anual (%) · desagregación informativa por entidad federativa",
            "formato": "pct", "escala": "secuencial", "lugar_por": "no_aplica", "estatus": "oficial",
            "publicado_en": publicado.isoformat(),
            "boletin_mensual": {"url": boletin, "publicado_en": publicado.isoformat(),
                                "cotejo": "nivel y tasas nacionales iguales a la ficha INPC del sitio"},
            "base_indice": "2Q julio 2018 = 100",
            "aviso": "Los datos por entidad son informativos y no se agregan para calcular el nacional."}],
        "nacional": {"INPC": reg_nac},
        "entidades": [{"clave": c, "ind": {"INPC": registros[c]}} for c in claves]}
