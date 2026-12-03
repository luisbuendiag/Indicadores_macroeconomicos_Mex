"""QA aislada: python scripts/qa/contar_consultas.py [opciones de build_data.py].

Ejecutar en una copia de trabajo desechable: build_data escribe sus productos
habituales. El resumen INST-020 cuenta eventos urllib en este proceso, incluidos
reintentos y redirecciones. No cuenta subprocesos ni tráfico de otros clientes.
"""
import json
import re
import runpy
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit


def bie_owners(config):
    owners = {}
    for key, specs in config["inegi"].items():
        if key.startswith("_"):
            continue
        for spec in specs if isinstance(specs, list) else [specs]:
            if isinstance(spec, dict) and spec.get("serie"):
                item = (str(spec["serie"]), spec.get("geo", "00"), spec.get("db", "BIE-BISE"))
                label = "PIBT" if key == "PIBSEC" or spec.get("pibt") else "otros"
                owners.setdefault(item, set()).add(label)
    return owners


def install_counter(config):
    owners = bie_owners(config)
    sie = {str(config["banxico"][key]["serie"]): key for key in ("REMESAS", "TIPOCAMBIO")}
    counts = Counter()

    def observe(event, args):
        if event != "urllib.Request":
            return
        url = urlsplit(args[0])
        host = url.hostname or ""
        if host == "inegi.org.mx" or host.endswith(".inegi.org.mx"):
            label = "INEGI.otros"
            match = re.search(r"/INDICATOR/(\d+)/es/([^/]+)/false/([^/]+)/", url.path)
            if match:
                uses = owners.get(match.groups(), set())
                if uses == {"PIBT"}:
                    label = "INEGI.PIBT_exclusiva"
                elif "PIBT" in uses:
                    label = "INEGI.PIBT_compartida"
        elif host == "banxico.org.mx" or host.endswith(".banxico.org.mx"):
            match = re.search(r"/series/([^/]+)/datos(?:/|$)", url.path)
            label = "Banxico." + (sie.get(match[1], "otros") if match else "otros")
        elif host == "macromexico.com":
            label = "captura_compartida"
        else:
            label = "otros_dominios"
        counts[label] += 1

    sys.addaudithook(observe)
    return counts


if __name__ == "__main__":
    scripts = Path(__file__).resolve().parents[1]
    config = json.loads((scripts.parent / "config/series.json").read_text(encoding="utf-8"))
    counts = install_counter(config)
    target = scripts / "build_data.py"
    sys.path.insert(0, str(scripts))
    sys.argv[0] = str(target)
    try:
        runpy.run_path(str(target), run_name="__main__")
    finally:
        print("INST-020 " + json.dumps(dict(sorted(counts.items()))))
