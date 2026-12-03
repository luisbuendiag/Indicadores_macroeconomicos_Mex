"""Contrasta una edición candidata con las dos exportaciones XLSX originales del SIE."""
import argparse
import json
import re
from pathlib import Path

from openpyxl import load_workbook

MONTHS = "Ene Feb Mar Abr May Jun Jul Ago Sep Oct Nov Dic".split()


def table(path, code):
    with path.open("rb") as source:
        book = load_workbook(source, read_only=True, data_only=True)
        sheet = book.active
        sheet.reset_dimensions()
        rows = list(sheet.values)
        book.close()
    if not any(f"{code}, Mensual, Miles de Dólares, Flujos" in row for row in rows):
        raise ValueError(f"Cuadro o unidades incorrectos en {code}")
    header = next(i for i, row in enumerate(rows) if len(row) > 2 and re.fullmatch(r"[A-Z][a-z]{2} \d{4}", str(row[2])))
    periods = []
    for cell in rows[header][2:]:
        month, year = cell.split()
        periods.append(f"{year}-{MONTHS.index(month)+1:02}")
    if len(set(periods)) != len(periods):
        raise ValueError(f"Periodos duplicados en {code}")
    records = {}
    for row in rows[header+1:]:
        if len(row) < 3 or not any(isinstance(v, (float, int)) for v in row[2:]):
            continue
        name = re.sub(r"^[^\w]+", "", row[1]).strip()
        if name in records:
            raise ValueError(f"Nombre ambiguo en {code}: {name}")
        records[name] = dict(zip(periods, row[2:]))
    return periods, records


def verify(snapshot, ce86, ce85):
    data = json.loads(snapshot.read_text())["comercio"]
    partners = [p for group in ("paises", "residuales") for p in data[group].values()]
    expected = [(p["banxico"], p["mensual"]) for p in partners] + [("Total", data["total_mexico"])]
    if len(set(name for name, _ in expected)) != len(expected):
        raise ValueError("Socios duplicados en la edición candidata")
    count = 0
    for code, path, side in [("CE86", ce86, "X"), ("CE85", ce85, "M")]:
        months, records = table(path, code)
        if months != sorted(data["total_mexico"]) or months[-1] != data["periodo_ultimo"]:
            raise ValueError(f"La cobertura de {code} difiere de la edición")
        for name, values in expected:
            if name not in records or set(values) != set(months):
                raise ValueError(f"Cobertura incompleta en {code}: {name}")
            for month in months:
                if values[month].get(side) != records[name].get(month):
                    raise ValueError(f"Diferencia en {code}: {name}, {month}")
                count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("snapshot", "ce86", "ce85"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    print(f"{verify(args.snapshot, args.ce86, args.ce85):,} celdas coinciden con el SIE.")
