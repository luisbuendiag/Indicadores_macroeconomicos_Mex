"""Reutilización opcional por serie del FIX y las remesas, con respaldo de Banxico."""
from datetime import datetime, timedelta
from http.client import HTTPException
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from lib_freshness import latest_expected_business_date, load_calendar, period_to_ym
from pilot_shared_data import HEALTH, SCHEMA_FIELDS, SERIES_FIELDS, checked_at, load_release, simulate
from sources.base import SourceResult

KEYS = ("TIPOCAMBIO", "REMESAS")


def shared_decisions(initial, selected, report, *, now, loader):
    if not selected:
        return {}, {}
    zone = ZoneInfo("America/Mexico_City")
    started = (now or datetime.now(zone)).astimezone(zone)

    def verify_time(receipt):
        checked = checked_at(receipt["data_checked_at"]).astimezone(started.tzinfo)
        if checked.date() != started.date():
            raise ValueError("el comprobante corresponde a otro día de consulta")
        if checked > started:
            raise ValueError("el comprobante es posterior al inicio de la consulta")

    try:
        health = json.loads(Path(HEALTH).read_bytes())
        if not isinstance(health, dict) or health.get("data_error") is not False:
            raise ValueError("comprobante institucional inválido")
        commercial, receipt = loader(check_receipt=verify_time)
        decisions = simulate(initial, commercial, health["data_checked_at"], receipt["data_checked_at"], keys=selected)
        # La tolerancia de frescura en pantalla no garantiza que Banxico siga sin publicar.
        fix = decisions.get("TIPOCAMBIO")
        expected_day = latest_expected_business_date(started, tolerance=timedelta(0)).isoformat()
        if fix and fix["decision"] != "conservar" and fix["corte"] < expected_day:
            decisions["TIPOCAMBIO"] = {"decision": "conservar", "corte": fix["corte"],
                                       "motivo": "FIX atrasado para la ventana de consulta de Banxico"}
        remittances = decisions.get("REMESAS")
        if remittances and remittances["decision"] in ("adoptar", "equivalente"):
            due = [row for row in load_calendar() if row.get("clave") == "REMESAS"
                   and row.get("usar_para_frescura", True)
                   and row.get("fecha_iso") and row["fecha_iso"] <= started.date().isoformat()]
            newest = max(due, key=lambda row: row["fecha_iso"], default={})
            expected = period_to_ym(newest.get("periodo_referencia"))
            cut = commercial["indicators"]["REMESAS"]["last_observation"]
            reported = period_to_ym(cut)
            if not expected or not reported or reported < expected:
                decisions["REMESAS"] = {"decision": "conservar", "corte": cut,
                                       "motivo": "la captura no acredita el periodo de remesas exigible"}
        report.update(release_id=receipt["release_id"], captura_consultada=receipt["data_checked_at"])
    except (OSError, HTTPException, IndexError, KeyError, ValueError, TypeError):
        return {}, {key: {"decision": "conservar", "motivo": "captura no acreditada"} for key in selected}
    return commercial, decisions


def fetch(initial, config, direct_fetch, report, *, enabled=KEYS, now=None, loader=None):
    """Reutiliza solo las series elegidas y envía las otras al conector oficial."""
    configured = {key: meta for key, meta in config["banxico"].items() if not key.startswith("_")}
    selected = tuple(key for key in KEYS if key in enabled and key in configured)
    commercial, decisions = shared_decisions(initial, selected, report, now=now, loader=loader or load_release)
    for key in configured.keys() - decisions.keys():
        decisions[key] = {"decision": "directo", "motivo": "fuente oficial configurada"}
    report["decisiones"] = decisions
    report["rutas"] = {}
    report["pendientes"] = []
    result = {}
    fallback = {}
    for key in configured:
        if decisions[key]["decision"] not in ("adoptar", "equivalente"):
            fallback[key] = configured[key]
            continue
        indicator = commercial["indicators"][key]
        result[key] = {field: indicator[field] for field in SERIES_FIELDS[key]}
        # Restituye los metadatos ya validados de la edición institucional.
        published = initial.get("indicators", {}).get(key, {})
        result[key].update({field: published[field] for field in SCHEMA_FIELDS if field in published})
        result[key].update(last_observation=indicator["last_observation"],
                           fecha_ultima_observacion=indicator["last_observation"])
        result[key]["api_meta"] = {"serie": configured[key].get("serie"), "n_obs": len(indicator["observations"]),
                                   "ultimo_valor": indicator["observations"][-1]["values"][0]}
        report["rutas"][key] = "captura compartida"

    if not fallback:
        return SourceResult(True, result)
    try:
        direct = direct_fetch({**config, "banxico": fallback})
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        direct = SourceResult(False, warnings=["No se completó la consulta de respaldo a Banxico."])
    for key in fallback:
        if direct.ok and key in direct.data:
            result[key] = direct.data[key]
            report["rutas"][key] = "Banxico directo"
        else:
            report["rutas"][key] = "última edición institucional"
            report["pendientes"].append(key)
    return SourceResult(bool(result), result, direct.warnings)
