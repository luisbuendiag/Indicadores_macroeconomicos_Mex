"""Mide tiempos de un corte terminado a partir de los logs descargados de Actions."""

import argparse
import json
from datetime import datetime
from pathlib import Path


def timestamp(line):
    return datetime.fromisoformat(line.split(" ", 1)[0].replace("Z", "+00:00"))


def read_lines(path):
    return path.read_text(encoding="utf-8-sig").splitlines()


def measure(update, deploy):
    groups = [line for line in update if " ##[group]Run " in line]
    stages = {
        "datos_s": "args=()",
        "excel_s": "python scripts/build_excel.py",
        "validacion_excel_s": "python -m pytest -q tests/test_excel_historico.py",
        "instalacion_renderer_s": "sudo apt-get update",
    }
    result = {}
    for key, command in stages.items():
        matches = [i for i, line in enumerate(groups)
                   if line.partition(" ##[group]Run ")[2] == command]
        if len(matches) != 1 or matches[0] + 1 >= len(groups):
            raise ValueError(f"Etapa ausente, repetida o incompleta: {command}")
        i = matches[0]
        result[key] = seconds(timestamp(groups[i]), timestamp(groups[i + 1]))
    success = [line for line in deploy if line.rstrip().endswith(" Reported success!")]
    if len(success) != 1:
        raise ValueError("El log debe acreditar un único despliegue exitoso")
    result["runner_a_pages_s"] = seconds(timestamp(update[0]), timestamp(success[0]))
    return result


def seconds(start, end):
    elapsed = (end - start).total_seconds()
    if elapsed < 0:
        raise ValueError("Los registros no siguen el orden temporal esperado")
    return round(elapsed, 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("update", type=Path, help="Log de texto del job update")
    parser.add_argument("deploy", type=Path, help="Log de texto del job deploy del mismo intento")
    args = parser.parse_args()
    print(json.dumps(measure(read_lines(args.update), read_lines(args.deploy)), indent=2))
