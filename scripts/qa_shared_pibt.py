"""Ejecuta una corrida completa de datos en un checkout de QA."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import build_data
import shared_pibt
import shared_banxico
from pilot_shared_data import SCHEMA_FIELDS, SERIES_FIELDS
from qa.contar_consultas import install_counter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("directo", "compartido", "atrasado"))
    args = parser.parse_args()
    loader = shared_pibt.load_release

    observed = {}
    original = build_data.L.load_data()
    expected_routes = {}


    def observe_release(**kwargs):
        data, receipt = loader(**kwargs)
        observed.update(release_id=receipt["release_id"], data_checked_at=receipt["data_checked_at"])
        checked = {}
        _, decisions = shared_banxico.shared_decisions(
            original, shared_banxico.KEYS, checked, now=started_at, loader=lambda **_: (data, receipt))
        expected_routes.update({key: "captura compartida" if row["decision"] in ("equivalente", "adoptar")
                                else "Banxico directo" for key, row in decisions.items()})
        if args.mode == "atrasado":
            indicator = data["indicators"]["PIBSEC"]
            observed["corte_original"] = indicator["last_observation"]
            indicator["observations"].pop()
            indicator["last_observation"] = indicator["observations"][-1]["period"]
            observed["corte_simulado"] = indicator["last_observation"]
        return data, receipt

    counts = install_counter(json.loads(build_data.CONFIG.read_bytes()))
    started_at = datetime.now(shared_pibt.ZONE)
    start = perf_counter()
    use_shared = args.mode != "directo"
    with patch.object(shared_pibt, "load_release", observe_release):
        result = build_data.run(reuse_pibt=use_shared, shared_banxico_keys=shared_banxico.KEYS if use_shared else ())

    elapsed = round(perf_counter() - start, 3)
    if result:
        raise SystemExit(result)

    log = json.loads(build_data.LOG_FILE.read_bytes())
    data = json.loads((build_data.L.DATA_DIR / "indicadores.json").read_bytes())["indicators"]
    consulted = [row for row in log["consultas"]
                 if row.get("indicador") == "PIBSEC" and row.get("fuente") == "inegi"]
    report = {
        "modo": args.mode,
        "captura_verificada": observed or None,
        "rutas_banxico": log.get("shared_banxico", {}).get("rutas", {}),
        "release_banxico": log.get("shared_banxico", {}).get("release_id"),
        "historicos_financieros": {key: hashlib.sha256(json.dumps(
            {field: data[key][field] for field in (*SCHEMA_FIELDS, *SERIES_FIELDS[key])}, sort_keys=True, separators=(",", ":")
        ).encode()).hexdigest() for key in shared_banxico.KEYS},
        "inicio_cdmx": started_at.isoformat(),
        "solicitudes_urllib": dict(sorted(counts.items())),
        "procedencia": log.get("shared_pibt", {}).get("provenance"),
        "segundos": elapsed,
        "compartido": log.get("shared_pibt", {}).get("used", False),
        "consultas_PIBT_registradas": len(consulted),
        "corte": data["PIBSEC"]["last_observation"],
        "historico_sha256": hashlib.sha256(json.dumps(
            data["PIBSEC"]["observations"], sort_keys=True, separators=(",", ":"),
        ).encode()).hexdigest(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    Path("qa-pibt.json").write_text(json.dumps(report) + "\n", encoding="utf-8")
    morning = report["procedencia"] == "INEGI directo: el piloto de PIBT requiere una captura del mediodía"
    if use_shared:
        routes = report["rutas_banxico"]
        for key in shared_banxico.KEYS:
            if key in expected_routes and routes.get(key) != expected_routes[key]:
                raise SystemExit(f"El flujo no respetó la decisión sobre la edición publicada de {key}")
            expected = 0 if routes.get(key) == "captura compartida" else 1
            if routes.get(key) not in ("captura compartida", "Banxico directo") or counts["Banxico." + key] != expected:
                raise SystemExit(f"No coincide el tráfico observado con la ruta de {key}")
        if any(routes.get(key) != "Banxico directo" for key in ("TASA", "RESERVAS")):
            raise SystemExit("Tasa objetivo y reservas deben conservar su conector oficial")
        if report["compartido"] and report["release_banxico"] != report["procedencia"]:
            raise SystemExit("Los indicadores compartidos corresponden a ediciones distintas")
    exclusive = counts["INEGI.PIBT_exclusiva"]
    if report["compartido"] and exclusive:
        raise SystemExit("La captura aceptada todavía consultó series exclusivas de PIBT")
    if not report["compartido"] and not exclusive:
        raise SystemExit("No se observó tráfico oficial de las series exclusivas de PIBT")
    if args.mode == "atrasado" and not morning:
        if not observed.get("corte_simulado") or observed["corte_simulado"] == observed["corte_original"]:
            raise SystemExit("El ejercicio no llegó a inducir el atraso de PIBT en una captura verificada")
    if args.mode == "compartido" and not morning:
        if not report["compartido"] or consulted:
            raise SystemExit("Esta edición no acredita que el pipeline haya evitado INEGI para PIBT")
    elif report["compartido"] or not consulted:
        raise SystemExit("La ruta de consulta directa de PIBT no quedó acreditada")


if __name__ == "__main__":
    main()
