"""Motor de métricas determinista en Python.

Replica exactamente la lógica de assets/js/metrics.js y usa lib_format
(puerto de assets/js/format.js) para la presentación es-MX.

El módulo lee la configuración desde assets/js/config.js a través de
lib_kpicfg, lee data/indicadores.json y expone compute_all_metrics() para
que build_data.py, build_excel.py y build_notes.py compartan los mismos
números y textos que el dashboard.
"""
from __future__ import annotations

import json
import math
import re
import socket
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

import lib_format as F
from lib_kpicfg import get_cfg
from sources import inegi

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DATA_FILE = DATA_DIR / "indicadores.json"
METRICS_FILE = DATA_DIR / "metrics.json"

# Orden de compatibilidad con build_notes.py
__all__ = [
    "fmt_val",
    "primary_series",
    "compute_var",
    "annual_var",
    "compute_kpi",
    "analysis",
    "resumen",
    "prose_val",
    "per_long",
    "en_frase",
    "resp_frase",
    "is_trim",
    "period_to_date",
    "compute_all_metrics",
    "save_metrics",
    "load_metrics",
]

# Alias con mayúsculas/camelCase para quien prefiera el nombre original del JS
fmtVal = fmt_val = F.fmt_val
perLong = per_long = F.per_long
enFrase = en_frase = F.en_frase
respFrase = resp_frase = F.resp_frase
isTrim = is_trim = F.is_trim
periodToDate = period_to_date = F.period_to_date


def _kpicfg_and_colors():
    cfg = get_cfg()
    return cfg.get("KPICFG", {}), cfg.get("COLORS", {})


def prose_val(key: str, v: float | int | None) -> str:
    """proseVal equivalente."""
    if v is None:
        return "—"
    if key == "PIB":
        # El PIB oportuno publica variaciones, no nivel. Si el valor es una fracción,
        # se presenta como porcentaje; el nivel histórico se conserva como respaldo.
        if abs(v) < 1:
            return F._to_fixed(v * 100, 1, 1) + "%"
        return F._to_fixed(v / 1e6, 2, 2) + " billones de pesos de 2018"
    if key == "PIBSEC":
        return F._to_fixed(v / 1e6, 2, 2) + " billones de pesos"
    if key == "RESERVAS":
        return F._to_fixed(F._js_round(v), 0, 0) + " mdd"
    if key in ("IED", "BALANZA", "BCMM", "REMESAS"):
        sign = "−" if v < 0 else ""
        return sign + "$" + F._to_fixed(abs(F._js_round(v)), 0, 0) + " millones de dólares"
    if key in ("IMOAM", "IGAE", "IMAI", "CONSUMO", "EMIM", "EMOE"):
        return F._to_fixed(v, 1, 1) + " puntos"
    if key == "DESOCUP":
        return F._to_fixed(v, 1, 1) + "%"
    if key == "INPC":
        return F.fmt_val(v, "pct-rate")
    if key in ("INPP", "TASA"):
        return F._to_fixed(v, 1, 1) + "%"
    if key == "IOAE":
        return F._to_fixed(v * 100, 1, 1) + "%"
    if key == "TIPOCAMBIO":
        return "$" + F._to_fixed(v, 2, 2)
    return str(v)


def primary_series(ind: dict, cfg: dict) -> list[float | None]:
    """primarySeries equivalente."""
    obs = ind.get("observations", [])
    if cfg.get("derived") == "total":
        return [
            None if all(v is None for v in o["values"][:3]) else sum((v or 0) for v in o["values"][:3])
            for o in obs
        ]
    if cfg.get("derived") == "saldo":
        return [
            None if o["values"][0] is None or o["values"][1] is None else o["values"][0] - o["values"][1]
            for o in obs
        ]
    val_col = cfg.get("valCol", 0)
    return [o["values"][val_col] if val_col < len(o.get("values", [])) else None for o in obs]


def _val_at(ind: dict, i: int, col: int | None) -> float | None:
    if col is None or i < 0 or i >= len(ind.get("observations", [])):
        return None
    vals = ind["observations"][i].get("values", [])
    return vals[col] if col < len(vals) else None


def _var_val_fmt(mag: float | None, cfg: dict) -> str:
    """varValFmt equivalente (formato para análisis textual)."""
    if mag is None:
        return "—"
    s = "+" if mag > 0 else ""
    if cfg.get("varMode") == "abs-prev":
        return s + F._to_fixed(F._js_round(mag), 0, 0) + " mdd"
    if cfg.get("varMode") == "pp-prev":
        d = 1 if cfg.get("ppLong") else 2
        unit = " puntos porcentuales" if cfg.get("ppLong") else " pp"
        return s + F._to_fixed(mag, d, d) + unit
    # Si no hay varMode, respetar el formato numérico del valor.
    vfmt = cfg.get("varFmt") or cfg.get("valFmt")
    if vfmt == "num":
        return s + F._to_fixed(mag, 2, 2)
    if vfmt in ("pct-raw", "pct-frac"):
        return s + F._to_fixed(mag, 2, 2) + "%"
    return s + F._to_fixed(mag, 2, 2) + "%"


def compute_var(ind: dict, cfg: dict, vals: list, last_i: int, prev_i: int | None) -> dict[str, Any]:
    """computeVar equivalente."""
    var_col = cfg.get("varCol")
    if var_col is not None:
        raw = _val_at(ind, last_i, var_col)
        if raw is None:
            return {"mag": None, "text": "—", "pos": True, "label": cfg.get("varLabel")}
        mag = raw * 100 if cfg.get("varFmt") == "pct-frac" else raw
        text = ("+" if raw > 0 else "") + F.fmt_val(raw, cfg.get("varFmt"))
        if cfg.get("unit"):
            text += " " + cfg["unit"]
        return {"mag": mag, "text": text, "pos": raw >= 0, "label": cfg.get("varLabel")}

    cur = vals[last_i]
    lag = 4 if ind.get("frecuencia") == "Trimestral" else 12

    if cfg.get("varMode") == "pct-yoy":
        b = vals[last_i - lag] if last_i - lag >= 0 else None
        if cur is not None and b is not None and b != 0:
            d = (cur - b) / abs(b) * 100
            return {
                "mag": d,
                "text": ("+" if d >= 0 else "") + F._to_fixed(d, 1, 1) + "%",
                "pos": d >= 0,
                "label": cfg.get("varLabel"),
            }
        if prev_i is not None and vals[prev_i] is not None and vals[prev_i] != 0:
            d = (cur - vals[prev_i]) / abs(vals[prev_i]) * 100
            return {
                "mag": d,
                "text": ("+" if d >= 0 else "") + F._to_fixed(d, 1, 1) + "%",
                "pos": d >= 0,
                "label": "Variación vs. periodo previo",
            }
        return {"mag": None, "text": "—", "pos": True, "label": cfg.get("varLabel")}

    if cfg.get("varMode") == "pct-prev" and prev_i is not None and vals[prev_i] is not None and vals[prev_i] != 0:
        d = (cur - vals[prev_i]) / abs(vals[prev_i]) * 100
        return {
            "mag": d,
            "text": ("+" if d >= 0 else "") + F._to_fixed(d, 1, 1) + "%",
            "pos": d >= 0,
            "label": cfg.get("varLabel"),
        }

    if cfg.get("varMode") == "pp-prev" and prev_i is not None and vals[prev_i] is not None:
        d = cur - vals[prev_i]
        if cfg.get("valFmt") == "pct-frac":
            d *= 100
        unit = " puntos porcentuales" if cfg.get("ppLong") else " pp"
        return {
            "mag": d,
            "text": ("+" if d >= 0 else "") + F._to_fixed(d, 1, 1) + unit,
            "pos": d >= 0,
            "label": cfg.get("varLabel"),
        }

    if cfg.get("varMode") == "abs-prev" and prev_i is not None and vals[prev_i] is not None:
        d = cur - vals[prev_i]
        return {
            "mag": d,
            "text": ("+" if d >= 0 else "") + F._to_fixed(F._js_round(d), 0, 0) + " mdd",
            "pos": d >= 0,
            "label": cfg.get("varLabel"),
        }

    return {"mag": None, "text": "—", "pos": True, "label": cfg.get("varLabel")}


def compute_kpi(ind: dict, kpicfg: dict | None = None) -> dict[str, Any] | None:
    """computeKPI equivalente."""
    full_kpicfg, colors = _kpicfg_and_colors()
    kpicfg = kpicfg if kpicfg is not None else full_kpicfg
    cfg = kpicfg.get(ind["key"])
    if not cfg:
        return None

    periods = [o["period"] for o in ind.get("observations", [])]
    vals = primary_series(ind, cfg)
    idxs = [i for i, v in enumerate(vals) if v is not None]
    if not idxs:
        return None

    last_i = idxs[-1]
    prev_i = idxs[-2] if len(idxs) >= 2 else None
    ultimo = vals[last_i]
    var_info = compute_var(ind, cfg, vals, last_i, prev_i)

    max_i = max(idxs, key=lambda i: vals[i])
    min_i = min(idxs, key=lambda i: vals[i])

    assess = cfg.get("assess") or (
        "growth"
        if cfg.get("goodSign", 0) > 0
        else "unemployment"
        if cfg.get("goodSign", 0) < 0
        else "neutral"
    )
    mag = var_info["mag"]
    if mag is None:
        dir_ = "flat"
    elif mag > 0.05:
        dir_ = "up"
    elif mag < -0.05:
        dir_ = "down"
    else:
        dir_ = "flat"

    assessment = "neutral"
    if mag is not None and assess == "growth":
        assessment = "favorable" if dir_ == "up" else ("adverso" if dir_ == "down" else "neutral")
    elif mag is not None and assess == "unemployment":
        assessment = "favorable" if dir_ == "down" else ("adverso" if dir_ == "up" else "neutral")

    semaforo = (
        "bueno"
        if assessment == "favorable"
        else "malo"
        if assessment == "adverso"
        else ("neutral" if mag is None else "estable")
    )

    unit = cfg.get("unit")
    out = {
        "assessment": assessment,
        "dir": dir_,
        "ultimoFmt": F.fmt_val(ultimo, cfg.get("valFmt")) + (f" {unit}" if unit else ""),
        "ultimoRaw": ultimo,
        "ultimoP": periods[last_i],
        "varText": var_info["text"],
        "varMag": var_info["mag"],
        "pos": var_info["pos"],
        "varColor": colors.get("GREEN") if var_info["pos"] else colors.get("CRIMSON"),
        "varLabel": var_info.get("label") or cfg.get("varLabel"),
        "maxFmt": F.fmt_val(vals[max_i], cfg.get("valFmt")) + (f" {unit}" if unit else ""),
        "maxRaw": vals[max_i],
        "maxP": periods[max_i],
        "minFmt": F.fmt_val(vals[min_i], cfg.get("valFmt")) + (f" {unit}" if unit else ""),
        "minRaw": vals[min_i],
        "minP": periods[min_i],
        "lastI": last_i,
        "series": vals,
        "periods": periods,
        "semaforo": semaforo,
    }

    # Métricas adicionales del IOAE: intervalo de confianza, observado y error.
    if ind["key"] == "IOAE":
        comparable = ind.get("observed_basis") == "annual_seasonally_adjusted"
        last_obs = ind["observations"][last_i]
        if last_obs:
            v = last_obs.get("values", [])
            lower = v[1] if len(v) > 1 and v[1] is not None else None
            upper = v[2] if len(v) > 2 and v[2] is not None else None
            observed = v[12] if comparable and len(v) > 12 and v[12] is not None else None
            monthly = v[3] if len(v) > 3 and v[3] is not None else None
            if lower is not None and upper is not None:
                w = (upper - lower) * 100
                out["icWidth"] = w
                out["icWidthText"] = ("±" if w > 0 else "") + F._to_fixed(w, 2, 2) + " pp"
            if monthly is not None:
                out["monthlyText"] = ("+" if monthly > 0 else "") + F.fmt_val(monthly, "pct-frac")
            if observed is not None:
                out["observedRaw"] = observed
                out["observedText"] = ("+" if observed > 0 else "") + F.fmt_val(observed, "pct-frac")
                err = observed - ultimo
                out["errorRaw"] = err
                out["errorText"] = ("+" if err > 0 else "-") + F.fmt_val(abs(err) * 100, "pp")
                out["errorPP"] = err * 100
        # IGAE observado más reciente (puede ser dos meses atrás).
        for i in range(last_i, -1, -1):
            v = ind["observations"][i].get("values", [])
            if comparable and len(v) > 12 and v[12] is not None:
                observed = v[12]
                now = v[0]
                out["latestObservedP"] = ind["observations"][i]["period"]
                out["latestObservedText"] = ("+" if observed > 0 else "") + F.fmt_val(observed, "pct-frac")
                if now is not None:
                    err = observed - now
                    out["latestErrorPP"] = err * 100
                    out["latestErrorText"] = ("+" if err > 0 else "-") + F.fmt_val(abs(err) * 100, "pp")
                break
        n = 0
        sse = 0.0
        for o in ind.get("observations", []):
            v = o.get("values", [])
            if comparable and len(v) > 12 and v[0] is not None and v[12] is not None:
                e = v[12] - v[0]
                sse += e * e
                n += 1
        if n > 0:
            rmse = math.sqrt(sse / n) * 100
            out["rmseN"] = n
            out["rmseText"] = F._to_fixed(rmse, 2, 2) + " pp"

    return out


def _var_at(ind: dict, cfg: dict, vals: list, idx: int) -> float | None:
    """varAt equivalente."""
    if idx < 0:
        return None

    var_col = cfg.get("varCol")
    if var_col is not None:
        raw = _val_at(ind, idx, var_col)
        if raw is None:
            return None
        return raw * 100 if cfg.get("varFmt") == "pct-frac" else raw

    lag = 4 if ind.get("frecuencia") == "Trimestral" else 12
    a = vals[idx]

    if cfg.get("varMode") == "pct-yoy":
        b = vals[idx - lag] if idx - lag >= 0 else None
        if a is not None and b is not None and b != 0:
            return (a - b) / abs(b) * 100
        p = vals[idx - 1] if idx - 1 >= 0 else None
        if a is not None and p is not None and p != 0:
            return (a - p) / abs(p) * 100
        return None

    if cfg.get("varMode") == "pct-prev":
        b = vals[idx - 1] if idx - 1 >= 0 else None
        if a is not None and b is not None and b != 0:
            return (a - b) / abs(b) * 100
        return None

    if cfg.get("varMode") == "pp-prev":
        b = vals[idx - 1] if idx - 1 >= 0 else None
        if a is not None and b is not None:
            d = a - b
            if cfg.get("valFmt") == "pct-frac":
                d *= 100
            return d
        return None

    if cfg.get("varMode") == "abs-prev":
        b = vals[idx - 1] if idx - 1 >= 0 else None
        if a is not None and b is not None:
            return a - b
        return None

    return None


def annual_var(ind: dict, kpi: dict, kpicfg: dict | None = None) -> dict[str, Any] | None:
    """annualVar equivalente."""
    kpicfg = _kpicfg_and_colors()[0] if kpicfg is None else kpicfg
    cfg = kpicfg.get(ind["key"])
    if not cfg or not kpi:
        return None

    if cfg.get("yoyCol") is not None:
        raw = _val_at(ind, kpi["lastI"], cfg["yoyCol"])
        if raw is None:
            return None
        mag = raw * 100 if cfg.get("yoyFmt") == "pct-frac" else raw
        text = ("+" if raw > 0 else "") + F.fmt_val(raw, cfg.get("yoyFmt"))
        if cfg.get("unit"):
            text += " " + cfg["unit"]
        return {
            "mag": mag,
            "pos": raw >= 0,
            "text": text,
            "label": cfg.get("yoyLabel", "Var. anual"),
        }

    if ind["key"] in ("INPC", "INPP", "TASA", "DESOCUP", "IED", "BALANZA", "IOAE", "IMOAM"):
        return None

    vals = kpi["series"]
    lag = 4 if ind.get("frecuencia") == "Trimestral" else 12
    last_i = kpi["lastI"]
    cur = vals[last_i]
    base = vals[last_i - lag] if last_i - lag >= 0 else None
    if cur is None or base is None or base == 0:
        return None
    d = (cur - base) / abs(base) * 100
    return {
        "mag": d,
        "pos": d >= 0,
        "text": ("+" if d >= 0 else "") + F._to_fixed(d, 1, 1) + "%",
        "label": "Var. anual",
    }


def _remesas_summary(ind, kpi):
    monthly, annual, total, growth = ind["observations"][kpi["lastI"]]["values"][:4]

    def comparison(value, base):
        if value is None:
            return "."
        return f", con una variación de {F.fmt_val(value, 'pct-frac')} frente {base}."

    money = lambda v: prose_val("REMESAS", v)
    bullets = [f"En {per_long(kpi['ultimoP'])}, México recibió {money(monthly)} en remesas"
               + comparison(annual, "al mismo mes del año anterior")]
    if total is not None:
        bullets.append(f"El acumulado del año hasta ese mes fue de {money(total)}"
                       + comparison(growth, "a igual periodo del año anterior"))
    bullets.append(f"En la serie mensual, el máximo fue de {money(kpi['maxRaw'])} ({per_long(kpi['maxP'])}) "
                   f"y el mínimo de {money(kpi['minRaw'])} ({per_long(kpi['minP'])}).")
    return bullets


def analysis(ind: dict, kpi: dict, kpicfg: dict | None = None) -> list[str]:
    """analysis equivalente: bullets de análisis deterministas."""
    if not kpi:
        return []
    if ind["key"] == "REMESAS":
        return _remesas_summary(ind, kpi)
    kpicfg = _kpicfg_and_colors()[0] if kpicfg is None else kpicfg
    cfg = kpicfg.get(ind["key"])
    if not cfg:
        return []

    key = ind["key"]
    if key == "IMOAM":
        v = ind["observations"][kpi["lastI"]]["values"]
        return [f"En {en_frase(kpi['periods'][kpi['lastI']])}, el IMOAM estima un índice de {fmt_val(v[0], 'idx')} puntos y una variación anual de {fmt_val(v[3], 'pct-frac')}.", f"El intervalo de confianza al 95% de la variación anual va de {fmt_val(v[4], 'pct-frac')} a {fmt_val(v[5], 'pct-frac')}.", "Estimación experimental con cifras originales; anticipa el IMAI manufacturero y está sujeta a incertidumbre. No representa crecimiento mensual desestacionalizado."]
    valid = [v for v in kpi["series"] if v is not None]
    if not valid:
        return []
    promedio = sum(valid) / len(valid)
    cur_var = kpi["varMag"]
    prev_var = _var_at(ind, cfg, kpi["series"], kpi["lastI"] - 1)
    prev_p = kpi["periods"][kpi["lastI"] - 1]
    a_mag = abs(cur_var or 0)
    g = cfg.get("vg", "m")

    if cfg.get("grupo") in ("balanza", "inpc", "desoc", "fx", "tasa"):
        mag_adj = ""
    elif a_mag < 0.5:
        mag_adj = "marginal"
    elif a_mag < 1.5:
        mag_adj = "moderado" if g == "m" else "moderada"
    elif a_mag < 4:
        mag_adj = "sólido" if g == "m" else "sólida"
    else:
        mag_adj = "elevado" if g == "m" else "elevada"

    ORIG = ("PIB", "PIBSEC", "IGAE", "EMIM")
    big = abs(cur_var - prev_var) if (cur_var is not None and prev_var is not None) else a_mag

    trend = ""
    if cfg.get("grupo") == "growth":
        if cur_var is not None and cur_var < 0:
            trend = ("una marcada" if a_mag >= 1 else "una") + " contracción"
        elif prev_var is not None and cur_var is not None and cur_var < prev_var - 0.05:
            trend = ("una marcada" if big >= 1 else "una ligera") + " desaceleración"
        elif prev_var is not None and cur_var is not None and cur_var > prev_var + 0.05:
            trend = ("una marcada" if big >= 1 else "una ligera") + " aceleración"
        else:
            trend = "un ritmo de expansión estable"
    elif cfg.get("grupo") == "desoc":
        if cur_var is not None and cur_var > 0.001:
            trend = ("un marcado" if a_mag >= 0.3 else "un ligero") + " repunte del desempleo"
        elif cur_var is not None and cur_var < -0.001:
            trend = ("un marcado" if a_mag >= 0.3 else "un ligero") + " descenso del desempleo"
        else:
            trend = "estabilidad en el mercado laboral"
    elif cfg.get("grupo") == "inpc":
        if cur_var is not None and cur_var > 0.001:
            trend = ("un marcado" if a_mag >= 0.3 else "un ligero") + " repunte inflacionario"
        elif cur_var is not None and cur_var < -0.001:
            trend = ("una marcada" if a_mag >= 0.3 else "una ligera") + " moderación de la inflación"
        else:
            trend = "estabilidad en los precios"
    elif cfg.get("grupo") == "balanza":
        if cur_var is not None and cur_var > 0:
            trend = "una mejora del saldo comercial"
        elif cur_var is not None and cur_var < 0:
            trend = "un deterioro del saldo comercial"
        else:
            trend = "un saldo prácticamente estable"
    elif cfg.get("grupo") == "fx":
        if cur_var is not None and cur_var > 0.05:
            trend = "una depreciación del peso"
        elif cur_var is not None and cur_var < -0.05:
            trend = "una apreciación del peso"
        else:
            trend = "estabilidad cambiaria"
    elif cfg.get("grupo") == "tasa":
        if cur_var is not None and cur_var > 0.001:
            trend = "un alza en la tasa de referencia"
        elif cur_var is not None and cur_var < -0.001:
            trend = "un recorte en la tasa de referencia"
        else:
            trend = "una tasa de referencia sin cambios"

    same_round = prose_val(key, kpi["ultimoRaw"]) == prose_val(key, promedio)
    avg_phrase = (
        "en línea con el promedio del periodo mostrado"
        if same_round
        else ("por encima" if kpi["ultimoRaw"] > promedio else "por debajo")
        + " del promedio del periodo mostrado"
    )
    art = "un" if cfg.get("vg") == "m" else "una"

    if prev_var is not None and cfg.get("grupo") != "balanza":
        prev_clause = f" respecto {resp_frase(prev_p)} ({_var_val_fmt(prev_var, cfg)})"
    elif prev_var is not None:
        prev_clause = f" respecto {resp_frase(prev_p)}"
    else:
        prev_clause = ""

    skel_mag_adj = "" if (cfg.get("grupo") == "growth" and key in ORIG) else mag_adj
    mag_adj_fragment = f" {skel_mag_adj}" if skel_mag_adj else ""

    b1 = (
        f"En {en_frase(kpi['ultimoP'])}, {cfg.get('art')} {cfg.get('noun')} "
        f"se ubicó en {prose_val(key, kpi['ultimoRaw'])}{cfg.get('ctx', '')}, "
        f"con {art} {cfg.get('vw')}{mag_adj_fragment} "
        f"de {_var_val_fmt(cur_var, cfg)} {cfg.get('comp', '')}."
    )

    if cfg.get("grupo") == "growth" and key in ORIG:
        if ind.get("frecuencia") == "Trimestral":
            label = (
                "crecimiento anual"
                if "anual" in cfg.get("varLabel", "").lower()
                else "variación trimestral"
            )
            read = f"El {label} fue {mag_adj or 'marginal'}. La comparación entre trimestres debe considerar el comportamiento estacional de la serie original."
        else:
            if cur_var is None:
                verb = "se mantuvo sin cambio"
            elif cur_var > 0.05:
                verb = "aumentó"
            elif cur_var < -0.05:
                verb = "disminuyó"
            else:
                verb = "se mantuvo prácticamente sin cambio"
            read = (
                f"La variación mensual publicada por el INEGI muestra que el indicador {verb} "
                "respecto del mes previo. El nivel mostrado es la serie original; "
                "la variación mensual se calcula sobre cifras desestacionalizadas."
            )
    elif cfg.get("grupo") == "inpc":
        if cur_var is None:
            verb = "se mantuvo"
        elif cur_var > 0.001:
            verb = "aumentó"
        elif cur_var < -0.001:
            verb = "disminuyó"
        else:
            verb = "no cambió"
        noun = "La variación anual de precios productor" if key == "INPP" else "La inflación anual"
        read = f"{noun} {verb} respecto del mes previo. Se ubicó {avg_phrase} ({prose_val(key, promedio)})."
    else:
        read = f"Este resultado refleja {trend}{prev_clause}, y deja al indicador {avg_phrase} de {prose_val(key, promedio)}."

    b1 += " " + read

    tail = valid[-4:]
    direccion = "lateral"
    if len(tail) >= 2:
        ch = tail[-1] - tail[0]
        rel = abs(ch) / (abs(tail[0]) or 1)
        if rel >= 0.01:
            direccion = "ascendente" if ch > 0 else "descendente"

    pos_avg = (
        "por encima del promedio del periodo mostrado"
        if kpi["ultimoRaw"] > promedio
        else (
            "por debajo del promedio del periodo mostrado"
            if kpi["ultimoRaw"] < promedio
            else "en línea con el promedio del periodo mostrado"
        )
    )

    if kpi["ultimoRaw"] == kpi["maxRaw"]:
        extremo = " y fue el registro más alto de la serie mostrada"
    elif kpi["ultimoRaw"] == kpi["minRaw"]:
        extremo = " y fue el registro más bajo de la serie mostrada"
    else:
        extremo = ""

    if len(tail) >= 2:
        if direccion == "lateral":
            cmp = " El último dato se mantuvo cercano al del inicio del periodo mostrado."
        elif direccion == "ascendente":
            cmp = " El último dato fue superior al del inicio del periodo mostrado."
        else:
            cmp = " El último dato fue inferior al del inicio del periodo mostrado."
    else:
        cmp = ""

    b2 = (
        f"A lo largo de la serie mostrada, el indicador osciló entre un máximo de "
        f"{prose_val(key, kpi['maxRaw'])} ({per_long(kpi['maxP'])}) y un mínimo de "
        f"{prose_val(key, kpi['minRaw'])} ({per_long(kpi['minP'])}). "
        f"El resultado más reciente se ubicó {pos_avg}{extremo}.{cmp}"
    )
    if key in ORIG and direccion != "lateral":
        b2 += " Esta comparación se realiza sobre la serie original, que incorpora efectos estacionales."

    extra = ""
    if key == "INPC":
        lvl = kpi["ultimoRaw"]
        if lvl > 4:
            extra = (
                " En este nivel, la inflación se mantiene por encima del límite superior del "
                "objetivo del Banco de México (3 % ±1 punto), lo que limita el margen para "
                "relajar la política monetaria."
            )
        elif lvl >= 2:
            extra = (
                " Con ello, la inflación se mantiene dentro del intervalo de variabilidad del "
                "Banco de México (3 % ±1 punto), aunque todavía por encima de la meta puntual de 3 %."
            )
        else:
            extra = " Este nivel se sitúa por debajo de la meta de 3 % del Banco de México."
    elif key == "IED":
        v = ind["observations"][kpi["lastI"]].get("values", [])
        comps = [
            ["nuevas inversiones", v[1] if len(v) > 1 else None],
            ["reinversión de utilidades", v[2] if len(v) > 2 else None],
            ["cuentas entre compañías", v[3] if len(v) > 3 else None],
        ]
        comps = [c for c in comps if c[1] is not None]
        comps.sort(key=lambda c: c[1], reverse=True)
        if comps:
            dom = comps[0]
            share = F._js_round(dom[1] / kpi["ultimoRaw"] * 100) if kpi["ultimoRaw"] else 0
            if dom[0] == "reinversión de utilidades":
                rest = "refleja sobre todo la permanencia de capital ya instalado más que la llegada de proyectos nuevos"
            else:
                rest = "apunta a la captación de capital fresco"
            extra = (
                f" En su composición, el rubro predominante fue {dom[0]} "
                f"(≈{share}% del total), lo que {rest}."
            )
    elif key == "BALANZA":
        sup = kpi["ultimoRaw"] >= 0
        extra = (
            f" El saldo del último mes corresponde a un "
            f"{'superávit comercial, con exportaciones por encima de las importaciones' if sup else 'déficit comercial, con importaciones por encima de las exportaciones'}."
        )
    elif key == "DESOCUP":
        extra = (
            " La tasa se mantiene en niveles históricamente bajos para la economía mexicana. "
            "Su lectura debe acompañarse de la población ocupada y de las condiciones de informalidad, "
            "que la tasa de desocupación por sí sola no captura."
        )

    return [b1, b2 + extra]


def resumen(ind: dict, kpi: dict, yoy: dict | None, kpicfg: dict | None = None) -> list[str]:
    """Resumen ejecutivo de 3-4 bullets para la ficha y la nota."""
    if not kpi:
        return []
    if ind["key"] == "REMESAS":
        return _remesas_summary(ind, kpi)
    if kpicfg is None:
        kpicfg, _ = _kpicfg_and_colors()
    cfg = kpicfg.get(ind["key"], {})
    bullets = []
    ctx = (cfg.get("ctx") or "").strip(" \t()")
    ctx_text = f" ({ctx})" if ctx else ""
    bullets.append(
        f"En {F.per_long(kpi['ultimoP'])}, {cfg.get('art', 'el')} {cfg.get('noun', ind.get('nombre'))} "
        f"se ubicó en {prose_val(ind['key'], kpi['ultimoRaw'])}{ctx_text}. "
        f"El valor de {kpi['varLabel'].lower()} fue de {kpi['varText']} {cfg.get('comp', '')}."
    )
    if yoy:
        label = yoy.get("label", "variación anual").lower()
        art = "El" if label.split()[0] in ("cambio", "incremento", "descenso", "ajuste") else "La"
        bullets.append(f"{art} {label} se situó en {yoy['text']}, lo que refleja la comparación contra {F.per_long(kpi['ultimoP'])} del año previo.")
    if kpi["ultimoRaw"] == kpi["maxRaw"]:
        rango_pos = "coincide con el máximo de la serie mostrada."
    elif kpi["ultimoRaw"] == kpi["minRaw"]:
        rango_pos = "coincide con el mínimo de la serie mostrada."
    else:
        rango_pos = "se ubica dentro del rango observado en el periodo mostrado."
    bullets.append(
        f"En la serie mostrada, el indicador oscila entre un máximo de {prose_val(ind['key'], kpi['maxRaw'])} "
        f"({F.per_long(kpi['maxP'])}) y un mínimo de {prose_val(ind['key'], kpi['minRaw'])} ({F.per_long(kpi['minP'])}). "
        f"El último dato {rango_pos}"
    )
    if kpi["assessment"] == "favorable":
        bullets.append("La variación se clasifica como favorable según la lectura económica del indicador.")
    elif kpi["assessment"] == "adverso":
        bullets.append("La variación se clasifica como adversa según la lectura económica del indicador.")
    else:
        bullets.append("La variación no tiene una clasificación clara de favorable/adversa sin contexto adicional.")
    return bullets


def _eopibt_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen específico para el PIB oportuno (EOPIBT).

    El PIB oportuno publica variaciones, no nivel. Se exponen cuatro KPIs:
    variación trimestral, anual desestacionalizada, anual original y acumulado original,
    junto con un resumen ejecutivo que evita repetir las mismas cifras.
    """
    cfg = kpicfg.get(ind["key"])
    if not cfg:
        return None
    kpi = compute_kpi(ind, kpicfg)
    if not kpi:
        return None
    yoy = annual_var(ind, kpi, kpicfg)
    obs = ind.get("observations", [])
    if not obs:
        return None
    last_i = kpi["lastI"]
    prev_i = kpi["lastI"] - 1 if kpi["lastI"] > 0 else None

    qoq = _val_at(ind, last_i, 0)
    yoy_desest = _val_at(ind, last_i, 1)
    yoy_orig = _val_at(ind, last_i, 2)
    ytd = _val_at(ind, last_i, 4)
    prev_qoq = _val_at(ind, prev_i, 0) if prev_i is not None else None
    prev_yoy_desest = _val_at(ind, prev_i, 1) if prev_i is not None else None

    def _pct(v):
        if v is None:
            return "—"
        s = "+" if v > 0 else ""
        return s + F.fmt_val(v, "pct-frac")

    def _delta(v, prev):
        if v is None or prev is None:
            return None
        return v - prev

    def _delta_text(v, prev):
        d = _delta(v, prev)
        if d is None:
            return None
        if d > 0:
            return f"aceleró {d * 100:.1f} p.p."
        if d < 0:
            return f"desaceleró {-d * 100:.1f} p.p."
        return "se mantuvo sin cambio"

    # Campos amigables para el frontend.
    kpi["qoqRaw"] = qoq
    kpi["qoqText"] = _pct(qoq)
    kpi["qoqLabel"] = "Var. trimestral desest."
    kpi["yoyDesestRaw"] = yoy_desest
    kpi["yoyDesestText"] = _pct(yoy_desest)
    kpi["yoyDesestLabel"] = "Var. anual desest."
    kpi["yoyOrigRaw"] = yoy_orig
    kpi["yoyOrigText"] = _pct(yoy_orig)
    kpi["yoyOrigLabel"] = "Var. anual original"
    kpi["ytdRaw"] = ytd
    kpi["ytdText"] = _pct(ytd)
    kpi["ytdLabel"] = "Acumulado"
    kpi["ytdBasis"] = "Cifras originales"

    # Usar variación trimestral como "cifra actual" en tarjetas y matriz.
    kpi["ultimoFmt"] = kpi["qoqText"]
    kpi["varText"] = kpi["yoyOrigText"]
    kpi["varLabel"] = kpi["yoyOrigLabel"]
    if yoy:
        kpi["yoyText"] = kpi["yoyDesestText"]
        kpi["yoyLabel"] = kpi["yoyDesestLabel"]

    per = kpi["ultimoP"] or ""
    m = re.match(r"(\d)T-(\d{2})", per)
    if m:
        q = int(m.group(1))
        year = 2000 + int(m.group(2))
        same_q_prev_year = f"{q}T-{year - 1 - 2000:02d}"
        prev_q_num = q - 1 if q > 1 else 4
        prev_q_year = year if q > 1 else year - 1
        prev_q = f"{prev_q_num}T-{prev_q_year - 2000:02d}"
        ytd_labels = {
            1: "Acumulado enero–marzo",
            2: "Acumulado enero–junio",
            3: "Acumulado enero–septiembre",
            4: "Acumulado enero–diciembre",
        }
        kpi["ytdLabel"] = ytd_labels.get(q, "Acumulado")
    else:
        prev_q = None
        same_q_prev_year = None

    def _trend_verb(v):
        if v is None:
            return "registró"
        if v > 0:
            return "creció"
        if v < 0:
            return "disminuyó"
        return "se mantuvo sin cambio"

    # Resumen ejecutivo (máximo 4 bullets), sin frases genéricas ni próxima publicación.
    bullets = []
    per_long = F.per_long(per)
    prev_q_long = F.per_long(prev_q) if prev_q else "el trimestre previo"
    same_q_long = F.per_long(same_q_prev_year) if same_q_prev_year else "el mismo trimestre del año previo"

    # 1. Aceleración trimestral.
    if qoq is not None:
        b1 = f"En {per_long}, el PIB oportuno {_trend_verb(qoq)} {kpi['qoqText']} respecto a {prev_q_long}, con cifras desestacionalizadas"
        if prev_qoq is not None:
            b1 += f"; {_delta_text(qoq, prev_qoq)} respecto al trimestre previo"
        b1 += "."
        bullets.append(b1)

    # 2. Crecimiento anual.
    if yoy_orig is not None:
        b2 = f"La variación anual con cifras originales fue {kpi['yoyOrigText']}"
        if yoy_desest is not None:
            b2 += f" (desestacionalizada: {kpi['yoyDesestText']})"
        bullets.append(b2 + f" respecto a {same_q_long}.")
    elif yoy_desest is not None:
        bullets.append(f"La variación anual desestacionalizada fue {kpi['yoyDesestText']} respecto a {same_q_long}.")

    # 3. Avance generalizado.
    sectores = ind.get("sectores")
    if sectores and qoq is not None:
        parts = []
        for name in ("primarias", "secundarias", "terciarias"):
            if name in sectores:
                parts.append(f"{name} {_pct(sectores[name].get('qoq'))}")
        if parts:
            qoq_vals = [sectores[n].get("qoq") for n in ("primarias", "secundarias", "terciarias") if n in sectores]
            all_grew = all(v is not None and v > 0 for v in qoq_vals)
            if all_grew:
                bullets.append(f"Avance generalizado: las tres grandes actividades crecieron — {', '.join(parts)}.")
            else:
                bullets.append(f"El avance por actividad fue mixto — {', '.join(parts)}.")

    # 4. Balance acumulado.
    if ytd is not None and same_q_prev_year:
        bullets.append(f"El {kpi['ytdLabel'].lower()} de {year} {_trend_verb(ytd)} {kpi['ytdText']} frente al mismo periodo de {year - 1}, con cifras originales.")

    return {
        "kpi": kpi,
        "yoy": yoy,
        "annualVar": yoy,
        "resumen": bullets[:4],
        "analysis": bullets[:1],
    }


def _pibsec_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen específico para PIB por actividades económicas (PIBSEC).

    Expone el nivel del PIB total y las variaciones trimestrales/anuales del
    PIB y de cada gran actividad, evitando mostrar máximos/mínimos como KPIs.
    """
    cfg = kpicfg.get(ind["key"])
    if not cfg:
        return None
    kpi = compute_kpi(ind, kpicfg)
    if not kpi:
        return None
    yoy = annual_var(ind, kpi, kpicfg)
    obs = ind.get("observations", [])
    if not obs:
        return None
    last_i = kpi["lastI"]

    def _pct(v):
        if v is None:
            return "—"
        s = "+" if v > 0 else ""
        return s + F.fmt_val(v, "pct-frac")

    def _nivel(v):
        if v is None:
            return "—"
        return F.fmt_val(v, "bill")

    col_cards = [
        ("PIB total", 5, 6, 7, 12),
        ("Actividades primarias", 0, 8, 9, 13),
        ("Actividades secundarias", 1, 10, 11, 14),
        ("Actividades terciarias", 2, 3, 4, 15),
    ]
    cards = []
    for name, nivel_col, qoq_col, yoy_col, orig_col in col_cards:
        nivel = _val_at(ind, last_i, nivel_col)
        qoq = _val_at(ind, last_i, qoq_col)
        y = _val_at(ind, last_i, yoy_col)
        original = _val_at(ind, last_i, orig_col)
        short = "PIB" if name == "PIB total" else name.split()[-1]
        cards.append({
            "name": short,
            "full": name,
            "nivelRaw": nivel,
            "nivelText": _nivel(nivel),
            "qoqRaw": qoq,
            "qoqText": _pct(qoq),
            "yoyRaw": original,
            "yoyText": _pct(original),
            "yoyDesestRaw": y,
            "yoyDesestText": _pct(y),
        })

    pib_card = cards[0]
    per = kpi["ultimoP"]
    per_long = F.per_long(per)

    # Resumen ejecutivo (máximo 4 bullets).
    bullets = []
    bullets.append(
        f"En {per_long}, el {ind.get('nombre')} se ubicó en {pib_card['nivelText']}. "
        f"La variación trimestral desestacionalizada fue {pib_card['qoqText']} y la anual original {pib_card['yoyText']} "
        "frente al mismo trimestre del año previo."
    )

    qoq_parts = [
        f"{c['name']} {c['qoqText']}" for c in cards[1:] if c['qoqRaw'] is not None
    ]
    if qoq_parts:
        bullets.append(
            f"El desempeño por actividad a tasa trimestral desestacionalizada fue: {', '.join(qoq_parts)}."
        )

    yoy_parts = [
        f"{c['name']} {c['yoyText']}" for c in cards[1:] if c['yoyRaw'] is not None
    ]
    if yoy_parts:
        # Si hay contracciones, el verbo se adapta.
        verbs = ["contrajo" if c['yoyRaw'] and c['yoyRaw'] < 0 else "creció" for c in cards[1:]]
        # Frase: "Las actividades terciarias crecieron..., las primarias... y las secundarias contrajeron..."
        parts = []
        for c in cards[1:]:
            if c['yoyRaw'] is None:
                continue
            verb = "contrajo" if c['yoyRaw'] < 0 else "creció"
            parts.append(f"{c['name']} {verb} {c['yoyText']}")
        if parts:
            bullets.append(
                "A tasa anual con cifras originales, " + ", ".join(parts[:-1]) +
                (f" y {parts[-1]}" if len(parts) > 1 else parts[0]) + "."
            )

    subsectores = ind.get("subsectores") or {}
    # Filtra agregados (PIB y las 3 grandes actividades) y toma los 14 sectores.
    sectores = {
        k: v for k, v in subsectores.items()
        if not k.lower().startswith("pib") and "actividades" not in k.lower()
    }
    if sectores:
        top = sorted(sectores.items(), key=lambda x: x[1], reverse=True)[:3]
        bottom = sorted(sectores.items(), key=lambda x: x[1])[:3]

        def _short_sector(label):
            # Quita código numérico inicial y toma el primer fragmento.
            s = re.sub(r"^[\d\-]+\s+", "", label)
            s = s.split(",")[0].split(" y ")[0]
            # Limita longitud sin romper palabras.
            words = s.split()
            if len(words) > 8:
                s = " ".join(words[:8]) + "..."
            return s.strip()

        top_txt = ", ".join(f"{_short_sector(k)} ({_pct(v)})" for k, v in top)
        bot_txt = ", ".join(f"{_short_sector(k)} ({_pct(v)})" for k, v in bottom)
        bullets.append(
            f"A nivel subsectorial, con cifras originales, los mayores dinamismos anuales fueron {top_txt}; "
            f"los mayores retrocesos: {bot_txt}."
        )

    kpi["cards"] = cards
    if yoy:
        kpi["yoyText"] = yoy["text"]
        kpi["yoyLabel"] = yoy["label"]
    return {
        "kpi": kpi,
        "yoy": yoy,
        "annualVar": yoy,
        "resumen": bullets[:4],
        "analysis": bullets[:1],
    }


def _igae_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen para IGAE con el esquema V3 de 9 columnas.

    El esquema V3 tiene:
      - col 0: IGAE (índice)
      - col 1: Var. mensual desest. (%)  (del boletín INEGI)
      - col 2: Var. anual original (%)   (calculada)
      - col 3 / 5 / 7: índices de actividades prim/sec/ter
      - col 4 / 6 / 8: var. anuales originales de actividades

    El KPI principal usa el índice global (col 0), la variación mensual
    desestacionalizada (col 1) y la variación anual original (col 2). Los
    componentes se conservan en las observaciones y en el Excel; el resumen
    se centra en el agregado para evitar sobrecargar la ficha.
    """
    cfg = (kpicfg.get(ind["key"]) or {}).copy()
    if not cfg:
        return None

    # Forzar las columnas correctas del esquema V3, independientemente de
    # la configuración de KPICFG (que puede estar desfasada hasta que el
    # frontend se actualice en el otro hilo).
    cfg["valCol"] = 0
    cfg["valFmt"] = "idx"
    cfg["varCol"] = 1
    cfg["varFmt"] = "pct-frac"
    cfg["varLabel"] = "Var. mensual desest."
    cfg["yoyCol"] = 2
    cfg["yoyFmt"] = "pct-frac"
    cfg["yoyLabel"] = "Var. anual original"
    cfg["ctx"] = " (índice base 2018=100)"
    cfg["comp"] = "frente al mes previo"
    cfg["vw"] = "variación mensual desestacionalizada"

    kpi = compute_kpi(ind, {ind["key"]: cfg})
    if not kpi:
        return None
    yoy = annual_var(ind, kpi, {ind["key"]: cfg})
    if yoy:
        kpi["yoyText"] = yoy["text"]
        kpi["yoyLabel"] = yoy["label"]
    else:
        kpi["yoyText"] = "—"
        kpi["yoyLabel"] = cfg.get("yoyLabel", "Var. anual")
    bullets = resumen(ind, kpi, yoy, {ind["key"]: cfg})
    return {
        "kpi": kpi,
        "yoy": yoy,
        "annualVar": yoy,
        "resumen": bullets,
        "analysis": analysis(ind, kpi, {ind["key"]: cfg}),
    }


def _imai_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen para IMAI con el esquema V3 de 18 columnas.

    Columnas:
      0-2: IMAI total desestacionalizado (índice, var. mensual, var. anual).
      3-5: IMAI total original (índice, var. anual, acumulado ene-mes).
      6-9: índices desest. de Minería, Energía, Construcción y Manufacturas.
      10-13: var. anual desest. de los cuatro sectores.
      14-17: var. mensual desest. de los cuatro sectores.
    """
    cfg = (kpicfg.get(ind["key"]) or {}).copy()
    if not cfg:
        return None

    cfg["valCol"] = 0
    cfg["valFmt"] = "idx"
    cfg["varCol"] = 1
    cfg["varFmt"] = "pct-frac"
    cfg["varLabel"] = "Var. mensual desest."
    cfg["yoyCol"] = 4
    cfg["yoyFmt"] = "pct-frac"
    cfg["yoyLabel"] = "Var. anual original"
    cfg["acumCol"] = 5
    cfg["acumFmt"] = "pct-frac"
    cfg["acumLabel"] = "Acumulado ene-mes"
    cfg["ctx"] = " (índice base 2018=100)"
    cfg["comp"] = "frente al mes previo"
    cfg["vw"] = "variación mensual desestacionalizada"

    kpi = compute_kpi(ind, {ind["key"]: cfg})
    if not kpi:
        return None

    yoy = annual_var(ind, kpi, {ind["key"]: cfg})
    if yoy:
        kpi["yoyText"] = yoy["text"]
        kpi["yoyLabel"] = yoy["label"]
    else:
        kpi["yoyText"] = "—"
        kpi["yoyLabel"] = cfg.get("yoyLabel", "Var. anual")

    # Acumulado ene-mes (col 5)
    acum_raw = _val_at(ind, kpi["lastI"], 5)
    if acum_raw is not None:
        kpi["acumRaw"] = acum_raw
        kpi["acumText"] = ("+" if acum_raw > 0 else "") + F.fmt_val(acum_raw, "pct-frac")
        kpi["acumLabel"] = "Acumulado ene-mes"
    else:
        kpi["acumRaw"] = None
        kpi["acumText"] = "—"
        kpi["acumLabel"] = "Acumulado ene-mes"

    # Componentes (índice, mensual y anual desestacionalizados).
    comp_cfg = [
        {"name": "Minería", "idxCol": 6, "momCol": 14, "yoyCol": 10},
        {"name": "Energía, agua y gas", "idxCol": 7, "momCol": 15, "yoyCol": 11},
        {"name": "Construcción", "idxCol": 8, "momCol": 16, "yoyCol": 12},
        {"name": "Industrias manufactureras", "idxCol": 9, "momCol": 17, "yoyCol": 13},
    ]
    cards = []
    for c in comp_cfg:
        idx = _val_at(ind, kpi["lastI"], c["idxCol"])
        mom = _val_at(ind, kpi["lastI"], c["momCol"])
        y = _val_at(ind, kpi["lastI"], c["yoyCol"])
        cards.append({
            "name": c["name"],
            "nivelRaw": idx,
            "nivelText": F.fmt_val(idx, "idx") if idx is not None else "—",
            "momRaw": mom,
            "momText": F.fmt_val(mom, "pct-frac") if mom is not None else "—",
            "yoyRaw": y,
            "yoyText": F.fmt_val(y, "pct-frac") if y is not None else "—",
        })
    kpi["cards"] = cards

    def _verb(mag: float | None) -> str:
        if mag is None:
            return "se mantuvo"
        if mag > 0.05:
            return "avanzó"
        if mag < -0.05:
            return "retrocedió"
        return "se mantuvo prácticamente sin cambio"

    def _composition(comp_cards: list[dict]) -> str | None:
        active = [c for c in comp_cards if c.get("yoyRaw") is not None]
        if not active:
            return None
        pos = [c for c in active if c["yoyRaw"] > 0.0005]
        neg = [c for c in active if c["yoyRaw"] < -0.0005]
        pos.sort(key=lambda c: c["yoyRaw"], reverse=True)
        neg.sort(key=lambda c: c["yoyRaw"])
        if pos and neg:
            top = pos[:2]
            bottom = neg[-2:][::-1]
            top_txt = " y ".join(f"{c['name']} ({c['yoyText']})" for c in top)
            bot_txt = " y ".join(f"{c['name']} ({c['yoyText']})" for c in bottom)
            return f"A tasa anual desestacionalizada, {top_txt} avanzaron, mientras que {bot_txt} retrocedieron."
        if pos:
            top = pos[:2]
            top_txt = " y ".join(f"{c['name']} ({c['yoyText']})" for c in top)
            return f"A tasa anual desestacionalizada, todos los componentes avanzaron; destacaron {top_txt}."
        if neg:
            bottom = neg[:2]
            bot_txt = " y ".join(f"{c['name']} ({c['yoyText']})" for c in bottom)
            return f"A tasa anual desestacionalizada, todos los componentes retrocedieron; la caída más contenida fue en {bot_txt}."
        return "A tasa anual desestacionalizada, los componentes se mantuvieron sin cambio significativo."

    period = per_long(kpi["ultimoP"])
    mes = (kpi["ultimoP"] or "").split()[0].lower() if (kpi["ultimoP"] or "").split() else "mes"
    bullets = [
        f"En {period}, el IMAI se ubicó en {prose_val('IMAI', kpi['ultimoRaw'])} (índice base 2018=100). "
        f"La variación mensual desestacionalizada fue de {kpi['varText']} respecto al mes previo, por lo que el indicador {_verb(kpi['varMag'])}."
    ]
    if yoy:
        bullets.append(f"A tasa anual con cifras originales, el IMAI {_verb(yoy['mag'])} {kpi['yoyText']}.")
    if kpi.get("acumText") and kpi["acumText"] != "—":
        bullets.append(f"El acumulado ene-{mes}, en cifras originales, fue de {kpi['acumText']}.")
    comp_text = _composition(cards)
    if comp_text:
        bullets.append(comp_text)

    return {
        "kpi": kpi,
        "yoy": yoy,
        "annualVar": yoy,
        "resumen": bullets[:4],
        "analysis": [],
    }


def _imfbcf_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen para IMFBCF con el esquema V3 de 40 columnas.

    Columnas:
      0-2: IMFBCF total desestacionalizado (índice, var. mensual, var. anual).
      3-5: Construcción (índice, var. mensual, var. anual).
      6-8: Maquinaria y equipo (índice, var. mensual, var. anual).
      9-12: Residencial / No residencial (índices, var. anual).
      13-24: Maquinaria y equipo nacional e importado (índices y var. anual).
      25-27: IMFBCF total original (índice, var. anual, acumulado ene-mes).
      28-39: Índices originales y variaciones anuales/acumuladas por componente.
    """
    cfg = (kpicfg.get(ind["key"]) or {}).copy()
    if not cfg:
        return None

    cfg["valCol"] = 0
    cfg["valFmt"] = "idx"
    cfg["varCol"] = 1
    cfg["varFmt"] = "pct-frac"
    cfg["varLabel"] = "Var. mensual desest."
    cfg["yoyCol"] = 26
    cfg["yoyFmt"] = "pct-frac"
    cfg["yoyLabel"] = "Var. anual original"
    cfg["acumCol"] = 27
    cfg["acumFmt"] = "pct-frac"
    cfg["acumLabel"] = "Acumulado ene-mes"
    cfg["ctx"] = " (índice base 2018=100)"
    cfg["comp"] = "frente al mes previo"
    cfg["vw"] = "variación mensual desestacionalizada"

    kpi = compute_kpi(ind, {ind["key"]: cfg})
    if not kpi:
        return None

    yoy = annual_var(ind, kpi, {ind["key"]: cfg})
    if yoy:
        kpi["yoyText"] = yoy["text"]
        kpi["yoyLabel"] = yoy["label"]
    else:
        kpi["yoyText"] = "—"
        kpi["yoyLabel"] = cfg.get("yoyLabel", "Var. anual")

    # Acumulado ene-mes total (col 27)
    acum_raw = _val_at(ind, kpi["lastI"], 27)
    if acum_raw is not None:
        kpi["acumRaw"] = acum_raw
        kpi["acumText"] = ("+" if acum_raw > 0 else "") + F.fmt_val(acum_raw, "pct-frac")
        kpi["acumLabel"] = "Acumulado ene-mes"
    else:
        kpi["acumRaw"] = None
        kpi["acumText"] = "—"
        kpi["acumLabel"] = "Acumulado ene-mes"

    # Componentes: índice, mensual (si existe) y anual desestacionalizados.
    comp_cfg = [
        {"name": "Construcción", "idxCol": 3, "momCol": 4, "yoyCol": 5},
        {"name": "Maquinaria y equipo", "idxCol": 6, "momCol": 7, "yoyCol": 8},
        {"name": "Residencial", "idxCol": 9, "yoyCol": 10},
        {"name": "No residencial", "idxCol": 11, "yoyCol": 12},
        {"name": "Maquinaria y equipo nacional", "idxCol": 13, "yoyCol": 14},
        {"name": "Equipo de transporte nacional", "idxCol": 15, "yoyCol": 16},
        {"name": "Maquinaria, equipo y otros nacionales", "idxCol": 17, "yoyCol": 18},
        {"name": "Maquinaria y equipo importado", "idxCol": 19, "yoyCol": 20},
        {"name": "Equipo de transporte importado", "idxCol": 21, "yoyCol": 22},
        {"name": "Maquinaria, equipo y otros importados", "idxCol": 23, "yoyCol": 24},
    ]
    cards = []
    for c in comp_cfg:
        idx = _val_at(ind, kpi["lastI"], c["idxCol"])
        mom = _val_at(ind, kpi["lastI"], c.get("momCol")) if c.get("momCol") is not None else None
        y = _val_at(ind, kpi["lastI"], c["yoyCol"])
        cards.append({
            "name": c["name"],
            "nivelRaw": idx,
            "nivelText": F.fmt_val(idx, "idx") if idx is not None else "—",
            "momRaw": mom,
            "momText": F.fmt_val(mom, "pct-frac") if mom is not None else "—",
            "yoyRaw": y,
            "yoyText": F.fmt_val(y, "pct-frac") if y is not None else "—",
        })
    kpi["cards"] = cards

    def _verb(mag: float | None) -> str:
        if mag is None:
            return "se mantuvo"
        if mag > 0.05:
            return "avanzó"
        if mag < -0.05:
            return "retrocedió"
        return "se mantuvo prácticamente sin cambio"

    def _composition(comp_cards: list[dict]) -> str | None:
        active = [c for c in comp_cards if c.get("yoyRaw") is not None]
        if not active:
            return None
        pos = [c for c in active if c["yoyRaw"] > 0.0005]
        neg = [c for c in active if c["yoyRaw"] < -0.0005]
        pos.sort(key=lambda c: c["yoyRaw"], reverse=True)
        neg.sort(key=lambda c: c["yoyRaw"])
        if pos and neg:
            top = pos[:2]
            bottom = neg[-2:][::-1]
            top_txt = " y ".join(f"{c['name']} ({c['yoyText']})" for c in top)
            bot_txt = " y ".join(f"{c['name']} ({c['yoyText']})" for c in bottom)
            return f"A tasa anual desestacionalizada, {top_txt} avanzaron, mientras que {bot_txt} retrocedieron."
        if pos:
            top = pos[:2]
            top_txt = " y ".join(f"{c['name']} ({c['yoyText']})" for c in top)
            return f"A tasa anual desestacionalizada, todos los componentes avanzaron; destacaron {top_txt}."
        if neg:
            bottom = neg[:2]
            bot_txt = " y ".join(f"{c['name']} ({c['yoyText']})" for c in bottom)
            return f"A tasa anual desestacionalizada, todos los componentes retrocedieron; la caída más contenida fue en {bot_txt}."
        return "A tasa anual desestacionalizada, los componentes se mantuvieron sin cambio significativo."

    period = per_long(kpi["ultimoP"])
    mes = (kpi["ultimoP"] or "").split()[0].lower() if (kpi["ultimoP"] or "").split() else "mes"
    bullets = [
        f"En {period}, la formación bruta de capital fijo se ubicó en {prose_val('IMFBCF', kpi['ultimoRaw'])} (índice base 2018=100). "
        f"La variación mensual desestacionalizada fue de {kpi['varText']} respecto al mes previo, por lo que el indicador {_verb(kpi['varMag'])}."
    ]
    if yoy:
        bullets.append(f"A tasa anual con cifras originales, el IMFBCF {_verb(yoy['mag'])} {kpi['yoyText']}.")
    if kpi.get("acumText") and kpi["acumText"] != "—":
        bullets.append(f"El acumulado ene-{mes}, en cifras originales, fue de {kpi['acumText']}.")
    comp_text = _composition(cards)
    if comp_text:
        bullets.append(comp_text)

    return {
        "kpi": kpi,
        "yoy": yoy,
        "annualVar": yoy,
        "resumen": bullets[:4],
        "analysis": [],
    }


def _emim_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen para EMIM con el esquema de 18 columnas.

    El esquema tiene:
      - cols 0-4: Producción (índice, mom orig, yoy orig, mom desest, yoy desest)
      - cols 5-9: Personal ocupado
      - cols 10-14: Horas trabajadas
      - cols 15-17: Remuneraciones medias reales (índice, mom desest, yoy desest)
    """
    cfg = (kpicfg.get(ind["key"]) or {}).copy()
    if not cfg:
        return None

    # La tarjeta combina la variación mensual ajustada y la anual original.
    cfg["valCol"] = 0
    cfg["valFmt"] = "idx"
    cfg["varCol"] = 3
    cfg["varFmt"] = "pct-frac"
    cfg["varLabel"] = "Var. mensual desest."
    cfg["yoyCol"] = 2
    cfg["yoyFmt"] = "pct-frac"
    cfg["yoyLabel"] = "Var. anual original"
    cfg["ctx"] = " (índice base 2018=100)"
    cfg["comp"] = "frente al mes previo"
    cfg["vw"] = "variación mensual desestacionalizada"

    kpi = compute_kpi(ind, {ind["key"]: cfg})
    if not kpi:
        return None
    yoy = annual_var(ind, kpi, {ind["key"]: cfg})
    if yoy:
        kpi["yoyText"] = yoy["text"]
        kpi["yoyLabel"] = yoy["label"]
    else:
        kpi["yoyText"] = "—"
        kpi["yoyLabel"] = cfg.get("yoyLabel", "Var. anual")

    def _pct(v: float | None) -> str:
        if v is None:
            return "—"
        return ("+" if v > 0 else "") + F.fmt_val(v, "pct-frac")

    def _idx(v: float | None) -> str:
        if v is None:
            return "—"
        return F.fmt_val(v, "idx")

    # Cards: una por cada una de las cuatro variables.
    cards_cfg = [
        {
            "name": "Producción",
            "idxCol": 0, "origMomCol": 1, "origYoyCol": 2,
            "desestMomCol": 3, "desestYoyCol": 4,
        },
        {
            "name": "Personal ocupado",
            "idxCol": 5, "origMomCol": 6, "origYoyCol": 7,
            "desestMomCol": 8, "desestYoyCol": 9,
        },
        {
            "name": "Horas trabajadas",
            "idxCol": 10, "origMomCol": 11, "origYoyCol": 12,
            "desestMomCol": 13, "desestYoyCol": 14,
        },
        {
            "name": "Remuneraciones medias reales",
            "idxCol": 15, "origMomCol": None, "origYoyCol": None,
            "desestMomCol": 16, "desestYoyCol": 17,
        },
    ]
    last_i = kpi["lastI"]
    cards = []
    for c in cards_cfg:
        idx = _val_at(ind, last_i, c["idxCol"])
        om = _val_at(ind, last_i, c["origMomCol"])
        oy = _val_at(ind, last_i, c["origYoyCol"])
        dm = _val_at(ind, last_i, c["desestMomCol"]) if c["desestMomCol"] is not None else None
        dy = _val_at(ind, last_i, c["desestYoyCol"]) if c["desestYoyCol"] is not None else None
        cards.append({
            "name": c["name"],
            "idxCol": c["idxCol"],
            "idxRaw": idx,
            "idxText": _idx(idx),
            "origMomCol": c["origMomCol"],
            "origMomRaw": om,
            "origMomText": _pct(om),
            "origYoyCol": c["origYoyCol"],
            "origYoyRaw": oy,
            "origYoyText": _pct(oy),
            "desestMomCol": c["desestMomCol"],
            "desestMomRaw": dm,
            "desestMomText": _pct(dm),
            "desestYoyCol": c["desestYoyCol"],
            "desestYoyRaw": dy,
            "desestYoyText": _pct(dy),
        })
    kpi["cards"] = cards

    per = kpi["ultimoP"]
    per_long = F.per_long(per)
    prod = cards[0]

    bullets = []
    b1 = (
        f"En {per_long}, el índice de producción se ubicó en {prod['idxText']} puntos. "
        f"La variación mensual desestacionalizada fue {prod['desestMomText']}"
    )
    if prod["origYoyRaw"] is not None:
        b1 += f" y la anual original {prod['origYoyText']}"
    if prod["desestYoyRaw"] is not None:
        b1 += f" (anual desest.: {prod['desestYoyText']})"
    b1 += "."
    bullets.append(b1)

    # Personal y horas
    pers = cards[1]
    horas = cards[2]
    parts = []
    if pers["idxRaw"] is not None:
        pers_part = f"el personal ocupado {pers['idxText']} puntos ({pers['origYoyText']} anual original"
        if pers["desestYoyRaw"] is not None:
            pers_part += f", {pers['desestYoyText']} desest."
        pers_part += ")"
        parts.append(pers_part)
    if horas["idxRaw"] is not None:
        horas_part = f"las horas trabajadas {horas['idxText']} puntos ({horas['origYoyText']} anual original"
        if horas["desestYoyRaw"] is not None:
            horas_part += f", {horas['desestYoyText']} desest."
        horas_part += ")"
        parts.append(horas_part)
    if parts:
        bullets.append(f"En el lado laboral, {' y '.join(parts)}.")

    rem = cards[3]
    if rem["idxRaw"] is not None:
        if rem["origYoyRaw"] is not None:
            rem_var = f"variación anual original de {rem['origYoyText']}"
        elif rem["desestYoyRaw"] is not None:
            rem_var = f"variación anual desestacionalizada de {rem['desestYoyText']}"
        else:
            rem_var = "variación anual no disponible"
        bullets.append(
            f"Las remuneraciones medias reales se ubicaron en {rem['idxText']} puntos, "
            f"con {rem_var}."
        )

    # Subsectores (variación anual original) si están disponibles.
    subsectores = ind.get("subsectores")
    if subsectores and isinstance(subsectores, dict) and len(subsectores) > 0:
        top = sorted(subsectores.items(), key=lambda x: x[1], reverse=True)[:3]
        bottom = sorted(subsectores.items(), key=lambda x: x[1])[:3]

        def _short_sector(label):
            s = re.sub(r"^[\d\-]+\s+", "", label)
            s = s.split(",")[0].split(" y ")[0]
            words = s.split()
            if len(words) > 8:
                s = " ".join(words[:8]) + "..."
            return s.strip()

        top_txt = ", ".join(f"{_short_sector(k)} ({_pct(v)})" for k, v in top)
        bot_txt = ", ".join(f"{_short_sector(k)} ({_pct(v)})" for k, v in bottom)
        bullets.append(
            f"A nivel subsectorial, los mayores dinamismos anuales fueron {top_txt}; "
            f"los mayores retrocesos: {bot_txt}."
        )

    return {
        "kpi": kpi,
        "yoy": yoy,
        "annualVar": yoy,
        "resumen": bullets[:4],
        "analysis": analysis(ind, kpi, {ind["key"]: cfg}),
    }


def _pct(v: float | None) -> str:
    if v is None:
        return "—"
    return ("+" if v > 0 else "") + F._to_fixed(v * 100, 1, 1) + "%"


def _share(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0:
        return None
    return round(num / den, 6)


def _bcmm_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen para BCMM con el esquema de 29 columnas.

    4 KPIs principales:
      - Exportaciones (col 0)
      - Importaciones (col 1)
      - Saldo comercial (col 2)
      - Variación anual de las exportaciones (col 3)
    """
    cfg = kpicfg.get(ind["key"]) or {}
    _, colors = _kpicfg_and_colors()
    obs = ind.get("observations", [])
    if not obs:
        return None

    def val(i: int, col: int) -> float | None:
        if i < 0 or i >= len(obs):
            return None
        vals = obs[i].get("values", [])
        return vals[col] if col < len(vals) else None

    # Última y penúltima observación con saldo no nulo.
    idxs = [i for i, o in enumerate(obs) if val(i, 2) is not None]
    if not idxs:
        return None
    last_i = idxs[-1]
    prev_i = idxs[-2] if len(idxs) >= 2 else None
    periods = [o["period"] for o in obs]

    e = val(last_i, 0)
    m = val(last_i, 1)
    s = val(last_i, 2)
    y_e = val(last_i, 3)
    y_m = val(last_i, 4)
    y_s = val(last_i, 5)
    e_pet = val(last_i, 6)
    e_nopet = val(last_i, 8)
    m_pet = val(last_i, 7)
    m_nopet = val(last_i, 9)
    m_con = val(last_i, 14)
    m_int = val(last_i, 15)
    m_cap = val(last_i, 16)
    acum = val(last_i, 26)

    def _bal_text(v: float | None) -> str:
        if v is None:
            return "—"
        return ("superávit" if v >= 0 else "déficit") + " de " + F._to_fixed(abs(F._js_round(v)), 0, 0) + " mdd"

    def _yoy_text(v: float | None) -> str:
        if v is None:
            return "—"
        return ("+" if v > 0 else "") + F._to_fixed(v * 100, 1, 1) + "%"

    def _yoy_color(v: float | None) -> str:
        if v is None:
            return colors.get("INK", "#161a1d")
        return colors.get("GREEN") if v >= 0 else colors.get("CRIMSON")

    def _usd_text(v: float | None) -> str:
        if v is None:
            return "—"
        sgn = "−" if v < 0 else ""
        return sgn + "$" + F._to_fixed(abs(F._js_round(v)), 0, 0) + " mdd"

    cards = [
        {"name": "Exportaciones", "raw": e, "text": _usd_text(e), "yoy": y_e, "yoyText": _yoy_text(y_e), "yoyColor": _yoy_color(y_e)},
        {"name": "Importaciones", "raw": m, "text": _usd_text(m), "yoy": y_m, "yoyText": _yoy_text(y_m), "yoyColor": _yoy_color(y_m)},
        {"name": "Saldo comercial", "raw": s, "text": _bal_text(s), "yoy": y_s, "yoyText": _yoy_text(y_s), "yoyColor": _yoy_color(y_s)},
        {"name": "Var. anual exportaciones", "raw": y_e, "text": _yoy_text(y_e), "yoy": y_e, "yoyText": _yoy_text(y_e), "yoyColor": _yoy_color(y_e)},
    ]

    def _saldo_var_text(v: float | None) -> str:
        if v is None:
            return "—"
        sgn = "+" if v >= 0 else "−"
        return sgn + "$" + F._to_fixed(abs(F._js_round(v)), 0, 0) + " mdd"

    # Variación respecto al mes previo publicado (mdd; se distingue del déficit/superávit).
    prev_var = None
    if prev_i is not None:
        prev_s = val(prev_i, 2)
        if s is not None and prev_s is not None:
            prev_var = round(s - prev_s, 6)

    kpi = {
        "ultimoRaw": s,
        "ultimoFmt": _bal_text(s),
        "ultimoP": periods[last_i],
        "varText": _saldo_var_text(prev_var),
        "varMag": prev_var,
        "varLabel": "Variación mensual del saldo",
        "pos": prev_var is not None and prev_var >= 0,
        "varColor": _yoy_color(prev_var),
        "yoyText": _yoy_text(y_s),
        "yoyLabel": "Var. anual saldo",
        "yoyRaw": y_s,
        "acumText": _usd_text(acum) if acum is not None else "—",
        "acumLabel": "Acum. ene-mes exportaciones",
        "acumRaw": acum,
        "cards": cards,
        "lastI": last_i,
        "series": [val(i, 2) for i in range(len(obs))],
        "periods": periods,
        "assessment": "neutral",
        "semaforo": "estable",
    }

    bullets: list[str] = []
    p = kpi["ultimoP"]

    # 1. Saldo + var. mensual del saldo + var. anual del saldo.
    if s is not None:
        b1 = (
            f"En {F.en_frase(p)}, el saldo comercial registró un {_bal_text(s)}. "
            f"La variación mensual del saldo fue de "
            f"{('+' if (prev_var or 0) > 0 else '')}{F._to_fixed(F._js_round(prev_var or 0), 0, 0)} mdd "
            f"respecto al mes previo y la anual de {_yoy_text(y_s)}."
        )
        bullets.append(b1)

    # 2. Exportaciones e importaciones con yoy.
    if e is not None and m is not None:
        bullets.append(
            f"Las exportaciones se ubicaron en {_usd_text(e)} ({_yoy_text(y_e)}) y "
            f"las importaciones en {_usd_text(m)} ({_yoy_text(y_m)})."
        )

    # 3. Composición petrolera / no petrolera.
    if e and e != 0 and (e_pet is not None or e_nopet is not None):
        pet_share = _share(e_pet, e)
        nopet_share = _share(e_nopet, e)
        parts = []
        if pet_share is not None:
            parts.append(f"petroleras {_pct(pet_share)}")
        if nopet_share is not None:
            parts.append(f"no petroleras {_pct(nopet_share)}")
        if parts:
            bullets.append(f"De las exportaciones totales, {', '.join(parts)} proviene del comercio exterior.")

    # 4. Importaciones por tipo de bien.
    if m and m != 0 and (m_con is not None or m_int is not None or m_cap is not None):
        c_share = _share(m_con, m)
        i_share = _share(m_int, m)
        k_share = _share(m_cap, m)
        if c_share is not None and i_share is not None and k_share is not None:
            bullets.append(
                f"Las importaciones por tipo de bien se componen de "
                f"consumo {_pct(c_share)}, intermedios {_pct(i_share)} y capital {_pct(k_share)}."
            )

    return {
        "kpi": kpi,
        "yoy": {"mag": y_s, "pos": y_s is not None and y_s >= 0, "text": _yoy_text(y_s), "label": "Var. anual saldo"} if y_s is not None else None,
        "annualVar": {"mag": y_s, "pos": y_s is not None and y_s >= 0, "text": _yoy_text(y_s), "label": "Var. anual saldo"} if y_s is not None else None,
        "resumen": bullets[:4],
        "analysis": [bullets[0]] if bullets else [],
    }


def _desocup_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen para DESOCUP con el esquema de 6 columnas.

    Columnas:
      - 0: Tasa de desocupación (%)
      - 1: Tasa de participación (%)
      - 2: Tasa de informalidad laboral 1 (%)
      - 3: Tasa de subocupación (%)
      - 4: Población ocupada (millones de personas)
      - 5: Población ocupada (personas)

    El KPI principal es la tasa de desocupación. Las variaciones se expresan en
    puntos porcentuales (p.p.) para evitar confundir con variaciones relativas.
    La población mensual original y los cambios ajustados provienen del boletín.
    La evaluación usa el cambio anual original, comparable en todo el histórico.
    """

    _, colors = _kpicfg_and_colors()

    def _pp_text(d: float | None) -> str:
        if d is None:
            return "—"
        s = "+" if d > 0 else ""
        return s + F._to_fixed(d, 1, 1) + " p.p."

    def _last_not_null(col: int) -> int | None:
        for i in range(len(obs) - 1, -1, -1):
            vals = obs[i].get("values", [])
            if col < len(vals) and vals[col] is not None:
                return i
        return None

    def _val_at(col: int, i: int) -> float | None:
        if i is None or i < 0 or i >= len(obs):
            return None
        vals = obs[i].get("values", [])
        return vals[col] if col < len(vals) else None

    obs = ind.get("observations", [])
    cfg = kpicfg.get(ind["key"]) or kpicfg.get("DESOCUP", {})
    if not obs:
        return None

    official = ind.get("enoe_mensual") or {}
    rows_by_period = {row["period"]: row["values"] for row in obs}
    # --- Tarjetas de las cuatro tasas laborales ---
    rate_cols = [
        (0, "Desocupación", "la", "unemployment"),
        (1, "Participación", "la", "participation"),
        (2, "Informalidad", "la", "informality"),
        (3, "Subocupación", "la", "underemployment"),
    ]
    cards: list[dict[str, Any]] = []
    for col, name, art, key in rate_cols:
        last_i = _last_not_null(col)
        if last_i is None:
            continue
        cur = _val_at(col, last_i)
        period = obs[last_i].get("period", "")
        ym = inegi.label_to_ym(period)
        previous = None
        if ym:
            previous_period = inegi.ym_to_label(f"{int(ym[:4]) - 1}-{ym[5:]}", 8)
            previous_values = rows_by_period.get(previous_period, [])
            previous = previous_values[col] if col < len(previous_values) else None
        published_rates = (official.get("tasas", {}).get(key, {}) if official.get("periodo") == period else {})
        mom = published_rates.get("mensual_desest_pp")
        yoy_pp = published_rates.get("anual_original_pp")
        if yoy_pp is None and previous is not None:
            yoy_pp = round(cur - previous, 6)
        cards.append({
            "name": name,
            "art": art,
            "col": col,
            "nivelRaw": cur,
            "nivelText": F.fmt_val(cur, "pct-raw"),
            "momRaw": mom,
            "momText": _pp_text(mom),
            "yoyRaw": yoy_pp,
            "yoyText": _pp_text(yoy_pp),
            "ultimoP": period,
            "nivelDesest": published_rates.get("nivel_desest"),
        })

    if not cards:
        return None

    main_card = cards[0]
    last_i = _last_not_null(0) or 0
    periods = [o.get("period", "") for o in obs]
    series = [_val_at(0, i) for i in range(len(obs))]
    valid = [v for v in series if v is not None]
    max_i = min_i = None
    if valid:
        max_i = series.index(max(valid))
        min_i = series.index(min(valid))

    # La cabecera mensual solo usa población del boletín del mismo mes.
    # Las columnas trimestrales se conservan para su gráfica y descarga.
    poblacion = None
    if official.get("periodo") == main_card["ultimoP"] and type(official.get("ocupados")) is int:
        personas = official["ocupados"]
        millones = personas / 1e6
        poblacion = {"periodo": official["periodo"], "personas": personas, "millones": millones,
                     "frecuencia": "mensual", "textMillones": F._to_fixed(millones, 1, 1) + " millones de personas"}

    # --- KPI principal (desocupación) ---
    yoy_pp = main_card["yoyRaw"]
    good_sign = cfg.get("goodSign", -1)
    assess = cfg.get("assess", "unemployment")
    dir = "flat" if yoy_pp is None else ("up" if yoy_pp > 0.05 else ("down" if yoy_pp < -0.05 else "flat"))
    assessment = "neutral"
    if yoy_pp is not None and assess == "unemployment":
        assessment = "favorable" if yoy_pp < -0.05 else ("adverso" if yoy_pp > 0.05 else "neutral")
    elif yoy_pp is not None:
        assessment = "favorable" if (yoy_pp > 0.05 and good_sign > 0) or (yoy_pp < -0.05 and good_sign < 0) else (
            "adverso" if (yoy_pp > 0.05 and good_sign < 0) or (yoy_pp < -0.05 and good_sign > 0) else "neutral"
        )
    semaforo = "bueno" if assessment == "favorable" else ("malo" if assessment == "adverso" else (
        "neutral" if yoy_pp is None else "estable"
    ))

    kpi = {
        "ultimoP": main_card["ultimoP"],
        "ultimoRaw": main_card["nivelRaw"],
        "ultimoFmt": main_card["nivelText"],
        "varText": main_card["yoyText"],
        "varRaw": yoy_pp,
        "varMag": yoy_pp,
        "pos": yoy_pp is not None and yoy_pp >= 0,
        "varColor": colors.get("GREEN") if yoy_pp is not None and yoy_pp >= 0 else colors.get("CRIMSON"),
        "varLabel": "Cambio anual original",
        "yoyText": main_card["yoyText"],
        "yoyRaw": yoy_pp,
        "yoyMag": yoy_pp,
        "yoyPos": yoy_pp is not None and yoy_pp >= 0,
        "yoyColor": colors.get("GREEN") if (yoy_pp is not None and yoy_pp >= 0) else colors.get("CRIMSON"),
        "yoyLabel": cfg.get("yoyLabel", "Cambio anual"),
        "assessment": assessment,
        "dir": dir,
        "semaforo": semaforo,
        "maxRaw": _val_at(0, max_i) if max_i is not None else None,
        "maxP": periods[max_i] if max_i is not None else None,
        "minRaw": _val_at(0, min_i) if min_i is not None else None,
        "minP": periods[min_i] if min_i is not None else None,
        "maxFmt": F.fmt_val(_val_at(0, max_i), "pct-raw") if max_i is not None else "—",
        "minFmt": F.fmt_val(_val_at(0, min_i), "pct-raw") if min_i is not None else "—",
        "lastI": last_i,
        "series": series,
        "periods": periods,
        "cards": cards,
        "poblacion": poblacion,
    }

    # --- Análisis / resumen (máximo 4 bullets) ---
    bullets: list[str] = []
    p = main_card["ultimoP"]

    annual = "." if main_card["yoyRaw"] is None else f" ({main_card['yoyText']} anual)."
    bullets.append(f"En {F.en_frase(p)}, la tasa de desocupación fue {main_card['nivelText']} en cifras originales" + annual)
    if main_card["momRaw"] is not None:
        adjusted = F.fmt_val(main_card["nivelDesest"], "pct-raw")
        bullets.append(f"En cifras desestacionalizadas, la desocupación se ubicó en {adjusted} ({main_card['momText']} mensual).")
    other = ", ".join(f"{card['name'].lower()} {card['nivelText']}" for card in cards[1:])
    if other:
        bullets.append(f"Las demás tasas laborales originales se ubicaron en {other}.")
    if poblacion:
        bullets.append(f"La población ocupada se ubicó en {poblacion['textMillones']} en {F.en_frase(p)} (dato mensual original).")

    return {
        "kpi": kpi,
        "analysis": bullets[:4],
        "resumen": bullets[:4],
        "annualVar": None,
        "yoy": {"mag": yoy_pp, "pos": yoy_pp is not None and yoy_pp >= 0, "text": _pp_text(yoy_pp), "label": "Cambio anual"} if yoy_pp is not None else None,
    }


def _find_prev_by_date(periods: list[str], dates: list[date], target: date) -> int | None:
    """Mayor índice cuya fecha sea <= target."""
    best = None
    for i, d in enumerate(dates):
        if d <= target:
            best = i
    return best


def _fix_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen para tipo de cambio FIX (diario)."""
    obs = ind.get("observations", [])
    if not obs:
        return None
    _, colors = _kpicfg_and_colors()
    cfg = kpicfg.get(ind["key"]) or {}

    periods = [o.get("period", "") for o in obs]
    dates = [F.period_to_date(p) for p in periods]
    vals = [o["values"][0] if o.get("values") else None for o in obs]

    last_i = len(vals) - 1
    last = vals[last_i]
    if last is None:
        return None
    last_p = periods[last_i]
    last_dt = dates[last_i]

    # Variación diaria.
    prev = vals[last_i - 1] if last_i - 1 >= 0 else None
    daily = None
    if prev is not None and prev != 0:
        daily = round((last - prev) / abs(prev), 6)

    # Cambio mensual (último día hábil del mes previo).
    monthly = None
    if last_dt:
        # primer día del mes actual
        first_cur = date(last_dt.year, last_dt.month, 1)
        prev_month_end = first_cur - timedelta(days=1)
        j = _find_prev_by_date(periods, dates, prev_month_end)
        if j is not None and vals[j] is not None and vals[j] != 0:
            monthly = round((last - vals[j]) / abs(vals[j]), 6)

    # Cambio anual (misma fecha hábil aproximada, un año atrás).
    yoy = None
    if last_dt:
        target = last_dt.replace(year=last_dt.year - 1)
        j = _find_prev_by_date(periods, dates, target)
        if j is not None and vals[j] is not None and vals[j] != 0:
            yoy = round((last - vals[j]) / abs(vals[j]), 6)

    # Rango de los últimos 12 meses (min/max entre last_dt - 365 y last_dt).
    range_min = range_max = None
    if last_dt:
        start = last_dt - timedelta(days=365)
        slice_vals = [v for v, d in zip(vals, dates) if v is not None and d and d >= start]
        if slice_vals:
            range_min = min(slice_vals)
            range_max = max(slice_vals)

    def _pct(v: float | None) -> str:
        if v is None:
            return "—"
        return ("+" if v >= 0 else "") + F._to_fixed(v * 100, 2, 2) + "%"

    kpi = {
        "ultimoP": F.per_short(last_p),
        "ultimoRaw": last,
        "ultimoFmt": F.fmt_val(last, "fx"),
        "varText": _pct(daily),
        "varMag": daily,
        "varLabel": "Cambio diario",
        "pos": daily is not None and daily >= 0,
        "varColor": colors.get("GREEN") if (daily is not None and daily >= 0) else colors.get("CRIMSON"),
        "monthlyText": _pct(monthly),
        "monthlyLabel": "Cambio mensual",
        "yoyText": _pct(yoy),
        "yoyLabel": "Cambio anual",
        "yoyRaw": yoy,
        "yoyMag": yoy,
        "yoyPos": yoy is not None and yoy >= 0,
        "yoyColor": colors.get("GREEN") if (yoy is not None and yoy >= 0) else colors.get("CRIMSON"),
        "range12mText": (F.fmt_val(range_min, "fx") + " — " + F.fmt_val(range_max, "fx")) if range_min is not None and range_max is not None else "—",
        "range12mLabel": "Rango 12 meses mínimo — máximo",
        "maxRaw": max(v for v in vals if v is not None) if any(v is not None for v in vals) else None,
        "minRaw": min(v for v in vals if v is not None) if any(v is not None for v in vals) else None,
        "maxP": F.per_short(periods[vals.index(max(v for v in vals if v is not None))]) if any(v is not None for v in vals) else None,
        "minP": F.per_short(periods[vals.index(min(v for v in vals if v is not None))]) if any(v is not None for v in vals) else None,
        "maxFmt": F.fmt_val(max(v for v in vals if v is not None), "fx") if any(v is not None for v in vals) else "—",
        "minFmt": F.fmt_val(min(v for v in vals if v is not None), "fx") if any(v is not None for v in vals) else "—",
        "lastI": last_i,
        "series": vals,
        "periods": periods,
        "assessment": "neutral",
        "dir": "flat" if daily is None else ("up" if daily > 0.0005 else ("down" if daily < -0.0005 else "flat")),
        "semaforo": "estable",
    }

    bullets = [
        f"En {F.en_frase(last_p)}, el tipo de cambio FIX se ubicó en {prose_val('TIPOCAMBIO', last)} (pesos por dólar).",
    ]
    if daily is not None:
        bullets.append(f"El cambio diario fue de {kpi['varText']} respecto al día hábil previo.")
    if monthly is not None:
        bullets.append(f"Respecto al último día hábil del mes previo, el FIX registró un cambio mensual de {kpi['monthlyText']}.")
    if yoy is not None:
        bullets.append(f"A tasa anual, el FIX varió {kpi['yoyText']}; en los últimos 12 meses osciló entre {kpi['range12mText']}.")

    return {
        "kpi": kpi,
        "yoy": {"mag": yoy, "pos": yoy is not None and yoy >= 0, "text": kpi["yoyText"], "label": kpi["yoyLabel"]} if yoy is not None else None,
        "annualVar": {"mag": yoy, "pos": yoy is not None and yoy >= 0, "text": kpi["yoyText"], "label": kpi["yoyLabel"]} if yoy is not None else None,
        "resumen": bullets[:4],
        "analysis": [],
    }


def _tasa_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen para la tasa objetivo usando policy_decisions."""
    decisions = ind.get("policy_decisions", [])
    if not decisions:
        return None
    _, colors = _kpicfg_and_colors()

    last_dec = decisions[-1]
    last_adj = next((d for d in reversed(decisions) if d.get("decision") in ("alza", "recorte")), None)

    current_rate = last_dec.get("new_rate")
    current_p = last_adj.get("effective_date") if last_adj else last_dec.get("effective_date")
    last_announcement = last_dec.get("announcement_date")
    last_adj_p = last_adj.get("announcement_date") if last_adj else None
    last_adj_rate = last_adj.get("new_rate") if last_adj else None
    last_adj_change = last_adj.get("change_bp") if last_adj else None

    # Próxima decisión programada: del calendario de publicaciones
    next_decision = None
    for e in (ind.get("calendario_publicaciones") or []):
        status = (e.get("status") or "").lower()
        if status in ("próximo", "proximo", "programado"):
            pd = e.get("publication_date") or e.get("fecha_iso")
            if pd and (next_decision is None or pd < next_decision):
                next_decision = pd

    def _per_short(s: str) -> str:
        return F.per_short(s) if s else "—"

    def _en_frase(s: str) -> str:
        return F.en_frase(s) if s else "—"

    def _fmt_rate(v):
        return F._to_fixed(v, 2, 2) + "%" if v is not None else "—"

    def _fmt_bp(v):
        if v is None:
            return "—"
        sign = "+" if v > 0 else ""
        return f"{sign}{F._to_fixed(v, 0, 0)} pb"

    kpi = {
        "ultimoP": f"VIGENTE DESDE {_per_short(current_p)}",
        "ultimoRaw": current_rate,
        "ultimoFmt": _fmt_rate(current_rate),
        "decisionP": last_announcement,
        "decisionText": _per_short(last_announcement),
        "decisionLabel": "Última decisión",
        "decisionRaw": last_dec.get("decision"),
        "decisionDisplay": ("SIN CAMBIO" if last_dec.get("decision") == "sin cambio" else last_dec.get("decision", "").upper()),
        "varText": _fmt_bp(last_adj_change) if last_adj_change is not None else "—",
        "varMag": last_adj_change,
        "varLabel": "Último ajuste",
        "varColor": colors.get("GREEN") if (last_adj_change is not None and last_adj_change >= 0) else colors.get("CRIMSON"),
        "pos": last_adj_change is not None and last_adj_change >= 0,
        "yoyText": _per_short(last_adj_p) if last_adj_p else "—",
        "yoyLabel": "Fecha del último ajuste",
        "yoyRaw": None,
        "yoyMag": None,
        "yoyPos": None,
        "yoyColor": colors.get("INK"),
        "vigenteDesdeP": current_p,
        "vigenteDesdeText": _per_short(current_p),
        "vigenteDesdeLabel": "Vigente desde",
        "nextDecisionP": next_decision,
        "nextDecisionText": _per_short(next_decision) if next_decision else "—",
        "nextDecisionLabel": "Próxima decisión",
        "comunicado_url": last_dec.get("comunicado_url") or "",
        "lastI": len(decisions) - 1,
        "series": [d.get("new_rate") for d in decisions],
        "periods": [d.get("effective_date") for d in decisions],
        "assessment": "neutral",
        "dir": "flat" if not last_adj_change else ("up" if last_adj_change > 0 else "down"),
        "semaforo": "estable",
    }

    bullets = [
        f"La tasa objetivo de Banco de México se mantiene en {_fmt_rate(current_rate)}.",
    ]
    if last_dec.get("decision") == "sin cambio" and last_announcement:
        bullets.append(f"En su decisión del {_en_frase(last_announcement)}, la Junta de Gobierno mantuvo sin cambio el objetivo.")
    elif last_dec.get("decision") in ("alza", "recorte") and last_announcement:
        bullets.append(f"En su decisión del {_en_frase(last_announcement)}, la Junta de Gobierno {'aumentó' if last_dec.get('decision')=='alza' else 'redujo'} la tasa en {_fmt_bp(last_dec.get('change_bp'))}.")
    if last_adj and last_adj_p:
        adj_bp = abs(last_adj_change) if last_adj_change is not None else None
        bp_text = f"{F._to_fixed(adj_bp, 0, 0)} pb" if adj_bp is not None else "—"
        bullets.append(f"El último ajuste ocurrió el {_en_frase(last_adj_p)}, cuando {'aumentó' if last_adj.get('decision')=='alza' else 'redujo'} la tasa en {bp_text}; el nuevo nivel entró en vigor el {_en_frase(last_adj.get('effective_date'))}.")
    if next_decision:
        bullets.append(f"La próxima decisión programada es el {_en_frase(next_decision)}.")

    return {
        "kpi": kpi,
        "yoy": None,
        "annualVar": None,
        "resumen": bullets[:4],
        "analysis": [],
        "policy_decisions": decisions,
    }


RESERVAS_ESTADO_CUENTA_URL = "https://www.banxico.org.mx/publicaciones-y-prensa/estado-de-cuenta-semanal/estado-cuenta-semanal-reserva.html"


def _discover_reservas_url(timeout: int = 15) -> str:
    """Descubre el PDF más reciente del Estado de Cuenta Semanal de Banxico.

    Si no puede parsear/validar el PDF del último comunicado, responde 4xx/5xx o
    la red no está disponible, cae al URL estable de la lista de publicaciones.
    """
    req = urllib_request.Request(
        RESERVAS_ESTADO_CUENTA_URL,
        headers={"User-Agent": "Mozilla/5.0 (compatible; IndicadoresMacro/3.0)"},
    )
    try:
        with urllib_request.urlopen(req, timeout=timeout) as r:
            html = r.read().decode("utf-8", errors="replace")
    except (urllib_error.URLError, socket.timeout, OSError):
        return RESERVAS_ESTADO_CUENTA_URL

    # Primer enlace a PDF dentro de la ruta del estado de cuenta semanal.
    # La página lista los comunicados más recientes primero.
    m = re.search(
        r'<a[^>]*href="([^"]*publicaciones-y-prensa/estado-de-cuenta-semanal/[^"]+\.pdf)"',
        html,
        re.IGNORECASE,
    )
    if not m:
        return RESERVAS_ESTADO_CUENTA_URL

    pdf_url = urllib_parse.urljoin(RESERVAS_ESTADO_CUENTA_URL, m.group(1))
    req_pdf = urllib_request.Request(
        pdf_url,
        method="HEAD",
        headers={"User-Agent": "Mozilla/5.0 (compatible; IndicadoresMacro/3.0)"},
    )
    try:
        with urllib_request.urlopen(req_pdf, timeout=timeout) as r:
            if r.status == 200:
                return pdf_url
    except (urllib_error.URLError, socket.timeout, OSError):
        pass
    return RESERVAS_ESTADO_CUENTA_URL


def _reservas_metrics(ind: dict, kpicfg: dict, offline: bool = False) -> dict[str, Any] | None:
    """KPI y resumen para reservas internacionales (semanal).

    Enriquece las observaciones con 4 columnas:
      0: Reserva internacional (mdd)
      1: Cambio semanal (mdd)
      2: Cambio YTD respecto a la última observación semanal del año anterior (mdd)
      3: Variación anual (%)
    """
    obs = ind.get("observations", [])
    if not obs:
        return None
    _, colors = _kpicfg_and_colors()

    periods = [o.get("period", "") for o in obs]
    dates = [F.period_to_date(p) for p in periods]
    vals = [o["values"][0] if o.get("values") else None for o in obs]

    # Último valor de cada año para el cálculo YTD.
    last_by_year: dict[int, int] = {}
    for i, d in enumerate(dates):
        if d is not None and vals[i] is not None:
            last_by_year[d.year] = i

    # Enriquecer observaciones con métricas derivadas semanales.
    enriched = []
    for i, (o, d, v) in enumerate(zip(obs, dates, vals)):
        cambio_semanal = None
        # Los días de publicación varían por festivos. Comparar semanas consecutivas.
        prev = dates[i - 1] if i else None
        if (d and prev and v is not None and vals[i - 1] is not None
                and (d - prev).days + prev.weekday() - d.weekday() == 7):
            cambio_semanal = round(v - vals[i - 1], 6)

        cambio_ytd = None
        if d is not None and v is not None and d.year - 1 in last_by_year:
            j = last_by_year[d.year - 1]
            if vals[j] is not None:
                cambio_ytd = round(v - vals[j], 6)

        variacion_anual = None
        if d is not None and v is not None:
            target = d - timedelta(weeks=52)
            j = _find_prev_by_date(periods, dates, target)
            if j is not None and vals[j] is not None and vals[j] != 0:
                variacion_anual = round((v - vals[j]) / abs(vals[j]), 6)

        enriched.append({
            "period": o["period"],
            "values": [v, cambio_semanal, cambio_ytd, variacion_anual],
        })

    # Actualizar columnas del indicador para tabla, Excel y frontend.
    ind["columns"] = [
        {"label": "Reserva internacional", "index": 0, "fmt": "mdd"},
        {"label": "Cambio semanal", "index": 1, "fmt": "mdd-signed"},
        {"label": "Cambio YTD", "index": 2, "fmt": "mdd-signed"},
        {"label": "Variación anual", "index": 3, "fmt": "pct-frac"},
    ]
    ind["observations"] = enriched
    obs = enriched

    last_i = len(vals) - 1
    last = vals[last_i]
    if last is None:
        return None
    last_p = periods[last_i]
    last_dt = dates[last_i]

    weekly = obs[last_i]["values"][1]
    ytd_mdd = obs[last_i]["values"][2]
    yoy = obs[last_i]["values"][3]

    # La fecha base pertenece a la serie semanal; no es necesariamente el cierre oficial.
    base_i = last_by_year.get(last_dt.year - 1) if last_dt else None
    ytd_base = periods[base_i] if base_i is not None else None
    ytd_pct = None
    if base_i is not None and vals[base_i] != 0:
        ytd_pct = round((last - vals[base_i]) / abs(vals[base_i]), 6)

    def _mdd(v: float | None) -> str:
        if v is None:
            return "—"
        return F.fmt_val(v, "mdd-signed")

    def _pct(v: float | None) -> str:
        if v is None:
            return "—"
        return ("+" if v >= 0 else "") + F.fmt_val(v, "pct-frac")

    periodo = f"Semana al {F.per_short(last_p)}"
    kpi = {
        "ultimoP": periodo,
        "ultimoRaw": last,
        "ultimoFmt": F.fmt_val(last, "mdd"),
        "varText": _mdd(weekly),
        "varMag": weekly,
        "varLabel": "Cambio semanal",
        "pos": weekly is not None and weekly >= 0,
        "varColor": colors.get("GREEN") if (weekly is not None and weekly >= 0) else colors.get("CRIMSON"),
        "yoyText": _pct(yoy),
        "yoyLabel": "Variación anual",
        "yoyRaw": yoy,
        "yoyMag": yoy,
        "yoyPos": yoy is not None and yoy >= 0,
        "yoyColor": colors.get("GREEN") if (yoy is not None and yoy >= 0) else colors.get("CRIMSON"),
        "acumText": _mdd(ytd_mdd) if ytd_mdd is not None else "—",
        "acumPctText": _pct(ytd_pct) if ytd_pct is not None else None,
        "acumMag": ytd_mdd,
        "acumBasePeriod": ytd_base,
        "acumLabel": "Cambio YTD",
        "lastI": last_i,
        "series": vals,
        "periods": periods,
        "assessment": "neutral",
        "dir": "flat" if weekly is None else ("up" if weekly > 0.5 else ("down" if weekly < -0.5 else "flat")),
        "semaforo": "estable",
    }

    bullets = [
        f"Al {F.per_long(last_p)}, la reserva internacional se ubicó en {kpi['ultimoFmt']}.",
    ]
    if weekly is not None:
        bullets.append(f"La variación semanal fue de {kpi['varText']} respecto a la semana previa.")
    if yoy is not None:
        bullets.append(f"A tasa anual, la reserva varió {kpi['yoyText']}.")
    if ytd_mdd is not None and ytd_base:
        ytd_bullet = f"En lo que va del año, el cambio acumulado fue de {kpi['acumText']}"
        if kpi["acumPctText"]:
            ytd_bullet += f" ({kpi['acumPctText']})"
        ytd_bullet += f" respecto a la última observación semanal del año anterior ({F.per_long(ytd_base)})."
        bullets.append(ytd_bullet)

    # Botón de producto: usar la página estable del estado de cuenta semanal de
    # Banxico. El PDF dinámico resulta frágil (algunos clientes son redirigidos a
    # un `anterior.banxico.org.mx` que responde 404), por lo que preferimos el
    # endpoint de publicaciones vigente.
    ind["boletin_label"] = "ESTADO DE CUENTA"
    ind["url_boletin_oficial"] = RESERVAS_ESTADO_CUENTA_URL
    ind["periodo_referencia"] = kpi["ultimoP"]
    ind["last_observation"] = last_p
    fuente = ind.get("fuente") or {}
    fuente["nombre"] = "Banco de México — SIE / Estado de cuenta semanal"
    fuente["link"] = RESERVAS_ESTADO_CUENTA_URL
    ind["fuente"] = fuente
    ind["url_fuente_oficial"] = RESERVAS_ESTADO_CUENTA_URL

    return {
        "kpi": kpi,
        "yoy": {"mag": yoy, "pos": yoy is not None and yoy >= 0, "text": kpi["yoyText"], "label": kpi["yoyLabel"]} if yoy is not None else None,
        "annualVar": {"mag": yoy, "pos": yoy is not None and yoy >= 0, "text": kpi["yoyText"], "label": kpi["yoyLabel"]} if yoy is not None else None,
        "resumen": bullets[:4],
        "analysis": [],
    }

def _ied_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    if ind.get('data_variant') == 'originalmente_publicadas':
        from ied_original import metrics
        return metrics(ind)
    """KPI y resumen específico para IED: acumulado comparable como principal.

    Si metrics no está completo (p. ej. build_data no ejecutó el conector),
    lee directamente de observations_acumulado y observations.
    """
    m = ind.get("metrics") or {}
    ac = m.get("acumulado") or {}
    fl = m.get("flujo_trimestral") or {}
    comp_tipo = m.get("composicion_tipo") or []
    comp_sector = m.get("composicion_sector") or []

    # Fallback a observations si metrics no está poblado
    obs_ac = (ind.get("observations_acumulado") or [])[-1] if ind.get("observations_acumulado") else None
    obs_fl = (ind.get("observations") or [])[-1] if ind.get("observations") else None
    if not ac and obs_ac:
        vals = obs_ac.get("values") or []
        ac = {
            "valor": vals[0] if len(vals) > 0 else None,
            "variacion_anual_pct": vals[4] if len(vals) > 4 else None,
            "periodo": obs_ac.get("period_acumulado"),
            "corte": (obs_ac.get("period_acumulado") or "").split()[0] or "Ene-Jun",
        }
    if not fl and obs_fl:
        vals = obs_fl.get("values") or []
        fl = {
            "valor": vals[0] if len(vals) > 0 else None,
            "variacion_anual_pct": vals[4] if len(vals) > 4 else None,
            "periodo": obs_fl.get("period"),
        }
    if not comp_tipo and m.get("componentes_acumulado"):
        comp = m["componentes_acumulado"]
        total = sum((v or 0) for v in comp.values()) or 1
        comp_tipo = [{"concepto": k, "mdd": v, "participacion_pct": (v or 0) / total} for k, v in comp.items() if v is not None]
    if not comp_sector and m.get("composicion_sector"):
        comp_sector = m["composicion_sector"]

    if not ac or ac.get("valor") is None:
        return None

    acum_val = ac.get("valor")
    acum_var = ac.get("variacion_anual_pct")
    flujo_val = fl.get("valor")
    flujo_var = fl.get("variacion_anual_pct")
    corte = ac.get("corte") or "Ene-Jun"
    periodo = ac.get("periodo") or "Ene-Jun 26"
    anio = periodo.split()[-1]
    anio = ("20" + anio) if len(anio) == 2 else anio
    # Convertir corte a texto legible (Ene-Jun -> enero y junio)
    M = {"Ene": "enero", "Feb": "febrero", "Mar": "marzo", "Abr": "abril", "May": "mayo",
         "Jun": "junio", "Jul": "julio", "Ago": "agosto", "Sep": "septiembre", "Oct": "octubre",
         "Nov": "noviembre", "Dic": "diciembre"}
    meses = [M.get(x, x.lower()) for x in corte.split("-")]
    corte_text = " y ".join(meses) if len(meses) > 1 else meses[0]
    flujo_periodo = fl.get("periodo") or "2T-26"

    lectura = f"Entre {corte_text} de {anio}, México recibió {prose_val('IED', acum_val)} de IED"
    if acum_var is not None:
        signo = "+" if acum_var >= 0 else "−"
        tasa = F._to_fixed(abs(acum_var) * 100, 1, 1)
        base = "la cifra originalmente publicada para el mismo periodo del año anterior"
        lectura += f" ({signo}{tasa}% frente a {base})"
    bullets = [lectura + "."]
    if flujo_val is not None:
        q_raw = flujo_periodo or "2T-26"
        q_num = q_raw.split("-")[0] if "-" in q_raw else q_raw[:2]
        q_long = {
            "1T": "primer trimestre", "2T": "segundo trimestre",
            "3T": "tercer trimestre", "4T": "cuarto trimestre",
        }.get(q_num, "trimestre")
        bullets.append(
            f"Durante el {q_long} de {anio}, el flujo exclusivo fue de aproximadamente {prose_val('IED', flujo_val)}."
        )
    if comp_tipo:
        # Incluir todos los componentes principales en un solo bullet
        partes = [
            f"{c['concepto']} {F._to_fixed(c.get('participacion_pct', 0) * 100, 1, 1)}%"
            for c in sorted(comp_tipo, key=lambda x: x.get('mdd', 0) or 0, reverse=True)
        ]
        if partes:
            bullets.append(
                f"La IED acumulada se compone de {', '.join(partes[:-1]) + ' y ' + partes[-1] if len(partes) > 1 else partes[0]} del acumulado."
            )
    if comp_sector:
        top = comp_sector[0]
        bullets.append(
            f"{top['sector']} concentró {F._to_fixed(top.get('participacion_pct', 0) * 100, 1, 1)}% de la IED acumulada."
        )

    # KPI para Panorama/ficha: acumulado como principal, flujo como yoy secundario
    cfg = kpicfg.get("IED") or {}
    full_cfg = get_cfg()
    colors = full_cfg.get("COLORS", {})
    acum_var_pct = (acum_var or 0) * 100
    flujo_var_pct = (flujo_var or 0) * 100
    acum_dir = "flat" if acum_var is None else ("up" if acum_var_pct > 0.05 else ("down" if acum_var_pct < -0.05 else "flat"))
    acum_assess = "favorable" if acum_dir == "up" else ("adverso" if acum_dir == "down" else "neutral")
    flujo_var_text = ("" if flujo_var is None else ("+" if flujo_var >= 0 else "-") + F._to_fixed(abs(flujo_var_pct), 1, 1) + "%")

    # Serie de sparkline y max/min deben ser flujo trimestral
    flujo_periods = [o.get("period") for o in ind.get("observations", [])]
    flujo_vals = [o.get("values", [None])[0] for o in ind.get("observations", [])]
    flujo_idxs = [i for i, v in enumerate(flujo_vals) if v is not None]
    max_i = max(flujo_idxs, key=lambda i: flujo_vals[i]) if flujo_idxs else 0
    min_i = min(flujo_idxs, key=lambda i: flujo_vals[i]) if flujo_idxs else 0

    kpi = {
        "assessment": acum_assess,
        "dir": acum_dir,
        "ultimoFmt": F.fmt_val(acum_val, cfg.get("valFmt", "usd")),
        "ultimoRaw": acum_val,
        "ultimoP": periodo,
        "varText": ("" if acum_var is None else ("+" if acum_var >= 0 else "-") + F._to_fixed(abs(acum_var_pct), 1, 1) + "%"),
        "varMag": acum_var_pct,
        "pos": (acum_var or 0) >= 0,
        "varColor": colors.get("GREEN") if (acum_var or 0) >= 0 else colors.get("CRIMSON"),
        "varLabel": "Var. anual del acumulado",
        "maxFmt": F.fmt_val(flujo_vals[max_i], "usd"),
        "maxRaw": flujo_vals[max_i],
        "maxP": flujo_periods[max_i],
        "minFmt": F.fmt_val(flujo_vals[min_i], "usd"),
        "minRaw": flujo_vals[min_i],
        "minP": flujo_periods[min_i],
        "lastI": flujo_idxs[-1] if flujo_idxs else 0,
        "series": flujo_vals,
        "periods": flujo_periods,
        "semaforo": {"favorable": "bueno", "adverso": "malo"}.get(acum_assess, "estable"),
        "flujoRaw": flujo_val,
        "flujoText": F.fmt_val(flujo_val, "usd"),
        "flujoP": flujo_periodo,
    }
    yoy = {
        "mag": flujo_var_pct,
        "pos": (flujo_var or 0) >= 0,
        "text": flujo_var_text,
        "label": "Var. anual del flujo",
    }

    return {
        "kpi": kpi,
        "yoy": yoy,
        "annualVar": yoy,
        "resumen": bullets[:4],
        "analysis": bullets[:4],
    }



def _sic_metrics(ind: dict, kpicfg: dict) -> dict[str, Any] | None:
    """KPI y resumen del SIC: Coincidente como principal, Adelantado como secundario.

    Los dos indicadores compuestos se miden en puntos (componente cíclico
    referenciado a la tendencia de largo plazo = 100). Las diferencias mensual
    y a 12 meses se almacenan en puntos, como las reporta el boletín oficial.
    """
    cfg = kpicfg.get("SIC") or {}
    colors = get_cfg().get("COLORS", {})
    obs = ind.get("observations", [])
    if not obs:
        return None

    def _last(col: int):
        for i in range(len(obs) - 1, -1, -1):
            v = obs[i].get("values", [])
            if len(v) > col and v[col] is not None:
                return i, v[col]
        return None, None

    def _prev_period_of(i: int | None) -> str | None:
        return obs[i - 1].get("period") if i is not None and i > 0 else None

    def _pts(v: float | None) -> str:
        if v is None:
            return "—"
        if abs(v) < 0.005:
            return "0.00 puntos"
        return ("+" if v > 0 else "−") + F._to_fixed(abs(v), 2, 2) + " puntos"

    def _pos_trend(v: float | None) -> str:
        if v is None:
            return ""
        if F._to_fixed(v, 2, 2) == "100.00":
            return "en"
        if v > 100:
            return "por encima de"
        if v < 100:
            return "por debajo de"
        return "en"

    def _movement(v: float | None, previous: str | None) -> str:
        if v is None:
            return "La diferencia mensual no está disponible."
        base = per_long(previous) if previous else "el mes anterior"
        if v == 0:
            return f"Se mantuvo sin cambio respecto a {base}."
        if abs(v) < 0.005:
            return f"La diferencia respecto a {base} fue inferior a 0.005 puntos en valor absoluto."
        verb = "Aumentó" if v > 0 else "Disminuyó"
        return f"{verb} {F._to_fixed(abs(v), 2, 2)} puntos respecto a {base}."

    i_c, val_c = _last(0)
    i_a, val_a = _last(1)
    if val_c is None and val_a is None:
        return None
    dm_c = _val_at(ind, i_c, 2) if i_c is not None else None
    da_c = _val_at(ind, i_c, 3) if i_c is not None else None
    dm_a = _val_at(ind, i_a, 4) if i_a is not None else None
    da_a = _val_at(ind, i_a, 5) if i_a is not None else None
    p_c = obs[i_c].get("period") if i_c is not None else None
    p_a = obs[i_a].get("period") if i_a is not None else None
    p_c_prev = _prev_period_of(i_c)
    p_a_prev = _prev_period_of(i_a)

    bullets = []
    if val_c is not None:
        bullets.append(
            f"En {en_frase(p_c)}, el Indicador Coincidente se ubicó en "
            f"{F._to_fixed(val_c, 2, 2)} puntos, {_pos_trend(val_c)} su tendencia "
            f"de largo plazo (100 puntos). {_movement(dm_c, p_c_prev)}"
        )
    if val_a is not None:
        bullets.append(
            f"En {en_frase(p_a)}, el Indicador Adelantado se ubicó en "
            f"{F._to_fixed(val_a, 2, 2)} puntos, {_pos_trend(val_a)} su tendencia "
            f"de largo plazo. {_movement(dm_a, p_a_prev)}"
        )

    # Componentes del Coincidente con mayor alza/baja mensual (diferencia en puntos).
    comp_names = {
        6: "el IGAE", 7: "el indicador de la actividad industrial",
        8: "los ingresos por suministro al por menor",
        9: "los asegurados permanentes en el IMSS",
        10: "la tasa de desocupación urbana", 11: "las importaciones totales",
    }
    comp_diffs = []
    for col, name in comp_names.items():
        i, v = _last(col)
        if i is None or v is None:
            continue
        for j in range(i - 1, -1, -1):
            pv = obs[j].get("values", [])
            if len(pv) > col and pv[col] is not None:
                comp_diffs.append((name, v - pv[col], col == 10))
                break
    if comp_diffs:
        alza = max(comp_diffs, key=lambda t: t[1])
        baja = min(comp_diffs, key=lambda t: t[1])
        partes = []
        if alza[1] >= 0.005:
            partes.append(f"el mayor aumento mensual correspondió a {alza[0]} (+{F._to_fixed(alza[1], 2, 2)} puntos)")
        if baja[1] <= -0.005:
            nota = " (serie inversa a la actividad económica)" if baja[2] else ""
            partes.append(f"el mayor descenso fue el de {baja[0]} (−{F._to_fixed(abs(baja[1]), 2, 2)} puntos){nota}")
        if partes:
            bullets.append(
                "Entre los componentes del Coincidente, " + " y ".join(partes) + "."
            )

    # KPI: Coincidente como cifra principal.
    ref_i = i_c if i_c is not None else i_a
    ref_val = val_c if val_c is not None else val_a
    ref_p = p_c if p_c is not None else p_a
    ref_dm = dm_c if i_c is not None else dm_a
    series = [o.get("values", [None])[0] if o.get("values") else None for o in obs]
    periods = [o.get("period") for o in obs]
    idxs = [i for i, v in enumerate(series) if v is not None]
    max_i = max(idxs, key=lambda i: series[i]) if idxs else 0
    min_i = min(idxs, key=lambda i: series[i]) if idxs else 0
    dm_dir = "flat" if ref_dm is None else ("up" if ref_dm >= 0.005 else ("down" if ref_dm <= -0.005 else "flat"))
    assess = "favorable" if dm_dir == "up" else ("adverso" if dm_dir == "down" else "neutral")

    kpi = {
        "assessment": assess,
        "dir": dm_dir,
        "ultimoFmt": F._to_fixed(ref_val, 2, 2) + " puntos",
        "ultimoRaw": ref_val,
        "ultimoP": ref_p,
        "varText": _pts(ref_dm),
        "varMag": ref_dm,
        "pos": (ref_dm or 0) >= 0,
        "varColor": colors.get({"flat": "INK", "up": "GREEN", "down": "CRIMSON"}[dm_dir]),
        "varLabel": "Dif. mensual",
        "maxFmt": (F._to_fixed(series[max_i], 2, 2) + " puntos") if idxs else "—",
        "maxRaw": series[max_i] if idxs else None,
        "maxP": periods[max_i],
        "minFmt": (F._to_fixed(series[min_i], 2, 2) + " puntos") if idxs else "—",
        "minRaw": series[min_i] if idxs else None,
        "minP": periods[min_i],
        "lastI": ref_i,
        "series": series,
        "periods": periods,
        "semaforo": {"favorable": "bueno", "adverso": "malo"}.get(assess, "estable"),
        "coincidente": {
            "valor": val_c, "valorFmt": F._to_fixed(val_c, 2, 2) + " puntos", "periodo": p_c,
            "difMensual": dm_c, "difMensualText": _pts(dm_c),
            "difAnual": da_c, "difAnualText": _pts(da_c),
        },
        "adelantado": {
            "valor": val_a, "valorFmt": F._to_fixed(val_a, 2, 2) + " puntos", "periodo": p_a,
            "difMensual": dm_a, "difMensualText": _pts(dm_a),
            "difAnual": da_a, "difAnualText": _pts(da_a),
        },
    }
    yoy = {
        "mag": da_c,
        "pos": (da_c or 0) >= 0,
        "text": _pts(da_c),
        "label": "Dif. a 12 meses",
    }
    return {
        "kpi": kpi,
        "yoy": yoy,
        "annualVar": yoy,
        "resumen": bullets[:4],
        "analysis": bullets[:4],
    }


def compute_all_metrics(payload: dict | None = None, kpicfg: dict | None = None, offline: bool = False) -> dict[str, dict[str, Any]]:
    """Calcula kpi, analysis y annualVar para todos los indicadores."""
    if payload is None:
        payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    if kpicfg is None:
        kpicfg, _ = _kpicfg_and_colors()

    out: dict[str, dict[str, Any]] = {}
    for key, ind in payload.get("indicators", {}).items():
        if key == "PIB":
            eopibt = _eopibt_metrics(ind, kpicfg)
            if eopibt:
                out[key] = eopibt
                continue
        if key == "PIBSEC":
            pibsec = _pibsec_metrics(ind, kpicfg)
            if pibsec:
                out[key] = pibsec
                continue
        if key == "IGAE" and len(ind.get("columns", [])) >= 9:
            igae = _igae_metrics(ind, kpicfg)
            if igae:
                out[key] = igae
                continue
        if key == "IMAI" and len(ind.get("columns", [])) >= 18:
            imai = _imai_metrics(ind, kpicfg)
            if imai:
                out[key] = imai
                continue
        if key == "IMFBCF" and len(ind.get("columns", [])) >= 40:
            imfbcf = _imfbcf_metrics(ind, kpicfg)
            if imfbcf:
                out[key] = imfbcf
                continue
        if key == "EMIM" and len(ind.get("columns", [])) >= 18:
            emim = _emim_metrics(ind, kpicfg)
            if emim:
                out[key] = emim
                continue
        if key == "BCMM" and len(ind.get("columns", [])) >= 29:
            bcmm = _bcmm_metrics(ind, kpicfg)
            if bcmm:
                out[key] = bcmm
                continue
        if key == "DESOCUP" and len(ind.get("columns", [])) >= 6:
            desocup = _desocup_metrics(ind, kpicfg)
            if desocup:
                out[key] = desocup
                continue
        if key == "TIPOCAMBIO" and len(ind.get("observations", [])) > 0:
            fix = _fix_metrics(ind, kpicfg)
            if fix:
                out[key] = fix
                continue
        if key == "TASA" and len(ind.get("observations", [])) > 0:
            tasa = _tasa_metrics(ind, kpicfg)
            if tasa:
                out[key] = tasa
                continue
        if key == "RESERVAS" and len(ind.get("observations", [])) > 0:
            reservas = _reservas_metrics(ind, kpicfg, offline=offline)
            if reservas:
                out[key] = reservas
                continue
        if key == "SIC" and len(ind.get("columns", [])) >= 18:
            sic = _sic_metrics(ind, kpicfg)
            if sic:
                out[key] = sic
                continue
        if key == "IED":
            ied = _ied_metrics(ind, kpicfg)
            if ied:
                out[key] = ied
                continue
        kpi = compute_kpi(ind, kpicfg)
        yoy = annual_var(ind, kpi, kpicfg) if kpi else None
        bullets = resumen(ind, kpi, yoy, kpicfg) if kpi else []
        if kpi:
            if yoy:
                kpi["yoyText"] = yoy["text"]
                kpi["yoyLabel"] = yoy["label"]
            else:
                kpi["yoyText"] = "—"
                kpi["yoyLabel"] = "—"
        out[key] = {"kpi": kpi, "analysis": analysis(ind, kpi, kpicfg) if kpi else [], "resumen": bullets, "annualVar": yoy}
    return out


def save_metrics(metrics: dict[str, dict[str, Any]], path: Path = METRICS_FILE, last_update_ct: str | None = None) -> None:
    payload = {
        "indicators": metrics,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "last_update_ct": last_update_ct,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_metrics(path: Path = METRICS_FILE) -> dict[str, dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    metrics = compute_all_metrics(payload)
    out = {
        "indicators": metrics,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "last_update_ct": payload.get("meta", {}).get("last_update_ct") or payload.get("meta", {}).get("generated_at"),
    }
    METRICS_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: {METRICS_FILE.relative_to(ROOT)} con {len(metrics)} indicadores.")
