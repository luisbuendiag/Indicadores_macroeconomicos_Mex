"""Compara dos corridas aisladas del pipeline institucional para FIX y remesas."""

import argparse
from collections import Counter
from datetime import datetime, timedelta
from http.client import HTTPException
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib import request
from zoneinfo import ZoneInfo

import build_data
import pilot_shared_data
from lib_freshness import latest_expected_business_date, load_calendar, period_to_ym
from pilot_shared_data import DATA, HEALTH, SERIES_FIELDS, checked_at, load_release, simulate
from sources.base import SourceResult

KEYS = ("TIPOCAMBIO", "REMESAS")
LOG = Path("data/update_log.json")


def shared_decisions(initial, selected, report, *, retrasar_fix, now):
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
        commercial, receipt = load_release(check_receipt=verify_time)
        if retrasar_fix:
            fix = commercial["indicators"]["TIPOCAMBIO"]
            local_cut = initial["indicators"]["TIPOCAMBIO"]["last_observation"]
            fix["observations"] = [row for row in fix["observations"] if row["period"] < local_cut]
            fix["last_observation"] = fix["observations"][-1]["period"]
            report["atraso_simulado"] = "TIPOCAMBIO"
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


def shared_source(initial, config, direct_fetch, report, *, retrasar_fix=False, now=None, direct_keys=()):
    """Selecciona la ruta para cada serie de la copia de QA."""
    selected = tuple(key for key in KEYS if key not in direct_keys)
    commercial, decisions = shared_decisions(initial, selected, report, retrasar_fix=retrasar_fix, now=now)
    for key in direct_keys:
        decisions[key] = {"decision": "directo", "motivo": "reversión solicitada"}
    report["decisiones"] = decisions
    report["rutas"] = {}
    report["pendientes"] = []
    result = {}
    fallback = {}
    for key in KEYS:
        if decisions[key]["decision"] not in ("adoptar", "equivalente"):
            fallback[key] = config["banxico"][key]
            continue
        indicator = commercial["indicators"][key]
        result[key] = {field: indicator[field] for field in SERIES_FIELDS[key]}
        result[key].update(last_observation=indicator["last_observation"],
                           fecha_ultima_observacion=indicator["last_observation"])
        report["rutas"][key] = "captura compartida"

    if not fallback:
        return SourceResult(True, result)
    direct = direct_fetch({**config, "banxico": fallback})
    for key in fallback:
        if direct.ok and key in direct.data:
            result[key] = direct.data[key]
            report["rutas"][key] = "Banxico directo"
        else:
            report["rutas"][key] = "última edición institucional"
            report["pendientes"].append(key)
    return SourceResult(bool(result), result, direct.warnings)


def measure(mode, *, retrasar_fix=False, direct_keys=()):
    initial = json.loads(Path(DATA).read_bytes())
    report = {"modo": mode}
    counts = Counter()
    open_url = request.urlopen
    fetch_banxico = build_data.banxico.fetch

    def track_url(resource, *args, **kwargs):
        url = resource if isinstance(resource, str) else resource.full_url
        host = urlsplit(url).hostname
        if host in ("www.banxico.org.mx", "macromexico.com"):
            counts[host] += 1
        return open_url(resource, *args, **kwargs)

    def source(config, *args, **kwargs):
        start = perf_counter()
        if mode == "directo":
            response = fetch_banxico(config, *args, **kwargs)
            if not response.ok or not set(KEYS) <= response.data.keys():
                raise ValueError("La consulta directa no devolvió FIX y remesas")
        else:
            response = shared_source(initial, config, lambda cfg: fetch_banxico(cfg, *args, **kwargs),
                                     report, retrasar_fix=retrasar_fix, direct_keys=direct_keys)
        report["segundos_fuente"] = round(perf_counter() - start, 3)
        return response

    start = perf_counter()
    with (
        patch.object(request, "urlopen", track_url),
        patch.object(pilot_shared_data, "urlopen", track_url),
        patch.object(build_data.banxico, "fetch", source),
    ):
        status = build_data.run(defer_product_validation=True, pilot_keys=KEYS)
    report.update(segundos_corrida=round(perf_counter() - start, 3), solicitudes=dict(counts))
    if status or "segundos_fuente" not in report:
        raise SystemExit(f"Corrida inválida: {mode}")
    log = json.loads(LOG.read_bytes())
    if report.get("pendientes"):
        print(json.dumps(report, ensure_ascii=False, indent=2))
        raise SystemExit("Hay series retenidas sin consulta válida; no se acredita paridad")
    if log.get("rejected_indicators"):
        raise SystemExit(f"La validación rechazó indicadores en la corrida {mode}")
    final = json.loads(Path(DATA).read_bytes())["indicators"]
    report["cortes"] = {key: final[key]["last_observation"] for key in KEYS}
    return report


def compare(args):
    direct, shared = [json.loads(p.read_bytes()) for p in (args.direct, args.shared)]
    left, right = [json.loads(p.read_bytes())["indicators"] for p in (args.data_direct, args.data_shared)]
    parity = {key: all(left[key][field] == right[key][field] for field in SERIES_FIELDS[key]) for key in KEYS}
    host = "www.banxico.org.mx"
    report = {
        "directo": direct, "compartido": shared, "paridad_historial": parity,
    }
    if all(parity.values()):
        report["solicitudes_banxico_evitadas"] = direct["solicitudes"].get(host, 0) - shared["solicitudes"].get(host, 0)
        report["minutos_de_fuente_ahorrados"] = round((direct["segundos_fuente"] - shared["segundos_fuente"]) / 60, 4)
        report["minutos_de_corrida_ahorrados"] = round((direct["segundos_corrida"] - shared["segundos_corrida"]) / 60, 4)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all(parity.values()) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("directo", "compartido"):
        cmd_parser = sub.add_parser(cmd)
        cmd_parser.add_argument("--report", type=Path, required=True)
        if cmd == "compartido":
            cmd_parser.add_argument("--simular-atraso-fix", action="store_true")
            cmd_parser.add_argument("--directa", choices=KEYS, action="append", default=[],
                                    help="Consultar este indicador directamente a Banxico")
    diff = sub.add_parser("comparar")
    for field in ("direct", "shared", "data-direct", "data-shared"):
        diff.add_argument(f"--{field}", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "comparar":
        return compare(args)
    direct_keys = set(getattr(args, "directa", ()))
    if getattr(args, "simular_atraso_fix", False) and direct_keys:
        parser.error("El atraso inducido y la reversión se prueban en corridas independientes")
    report = measure(args.command, retrasar_fix=getattr(args, "simular_atraso_fix", False), direct_keys=direct_keys)
    for key in direct_keys:
        if report["rutas"].get(key) != "Banxico directo":
            raise SystemExit(f"La reversión no confirmó la consulta directa de {key}")
    if getattr(args, "simular_atraso_fix", False):
        if not report.get("atraso_simulado"):
            raise SystemExit("La captura no estuvo disponible para simular el atraso del FIX")
        decisions = report["decisiones"]
        if (
            decisions["TIPOCAMBIO"]["decision"] != "conservar"
            or "atrasado" not in decisions["TIPOCAMBIO"]["motivo"]
            or decisions["REMESAS"]["decision"] not in ("equivalente", "adoptar")
            or report["solicitudes"].get("www.banxico.org.mx") != 1
        ):
            raise SystemExit("El respaldo no aisló correctamente el atraso del FIX")
    args.report.write_text(json.dumps(report, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
