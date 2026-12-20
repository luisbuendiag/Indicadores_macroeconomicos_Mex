"""Tests de integridad para el indicador INPP."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "indicadores.json"


@pytest.fixture(scope="module")
def payload():
    return json.loads(DATA.read_text(encoding="utf-8"))


def test_inpp_in_principal_and_order(payload):
    assert "INPP" in payload["order"], "INPP debe estar en el orden"
    pos = payload["order"].index("INPP")
    inpc_pos = payload["order"].index("INPC")
    assert pos == inpc_pos + 1, "INPP debe ir inmediatamente después de INPC"


def test_inpp_has_columns_and_observations(payload):
    ind = payload["indicators"].get("INPP")
    assert ind, "INPP debe existir en indicadores"
    assert ind["columns"], "INPP debe tener columnas"
    assert ind["observations"], "INPP debe tener observaciones"
    assert len(ind["observations"][0]["values"]) == len(ind["columns"])


def test_inpp_main_variations_are_pct_raw(payload):
    ind = payload["indicators"]["INPP"]
    cols = ind["columns"]
    # Las columnas 1-3 y 5-7 son variaciones (pct-raw).
    for i in range(8):
        assert cols[i]["fmt"] in ("idx", "pct-raw")


def test_inpp_last_observation_consistent(payload):
    ind = payload["indicators"]["INPP"]
    last = ind["observations"][-1]
    assert last["period"]
    assert last["values"][0] is not None, "índice con petróleo presente"
    assert last["values"][2] is not None, "variación anual con petróleo presente"
    assert last["values"][4] is not None, "índice sin petróleo presente"


def test_inpp_rotulo_sin_petroleo_conserva_cifras_en_csv_y_excel(monkeypatch, payload, tmp_path):
    import csv
    import sys
    from copy import deepcopy
    from datetime import datetime
    from openpyxl import load_workbook
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_excel
    import lib_data
    from sources.inegi_inpp import SPECS

    current = deepcopy(payload["indicators"]["INPP"])
    original_series = deepcopy(current["observations"])
    old_columns = deepcopy(current["columns"])
    data = {"indicators": {"INPP": current}}
    lib_data.apply_profile(data)
    ind = data["indicators"]["INPP"]
    label = "Mercancías y servicios de uso intermedio sin petróleo var. anual (%)"
    assert ind["columns"][8] == {"label":label, "index":8, "fmt":"pct-raw"}
    assert [c for c in ind["columns"] if c["index"] != 8] == [c for c in old_columns if c["index"] != 8]
    assert ind["observations"] == original_series
    source = next(row for row in SPECS if row["columna_objetivo"] == 8)
    assert (source["serie"], source["transform"], source["factor"], source["nombre"]) == ("910493","yoy",1,label)
    monkeypatch.setattr(lib_data, "DATA_DIR", tmp_path)
    lib_data.write_csvs(data)
    with (tmp_path / "csv" / "INPP.csv").open(encoding="utf-8",newline="") as f:
        rows = list(csv.DictReader(f))
    i = next(n for n,c in enumerate(ind["columns"]) if c["index"] == 8)
    assert all((float(r[label]) if r[label] else None) == (o["values"][i] if len(o["values"])>i else None)
               for r,o in zip(rows,original_series))
    assert len(rows)==len(original_series)
    path=tmp_path / "INPP.xlsx"
    build_excel._save_single(ind,path)
    wb=load_workbook(path,read_only=True,data_only=True)
    try:
        column = None
        for row in wb["INPP"].values:
            if label in row:
                column=row.index(label)
            elif column is not None and isinstance(row[0],datetime):
                if row[0].strftime("%Y-%m")=="2026-11":
                    published=next(o["values"][i] for o in original_series if o["period"]=="Nov 26")
                    assert row[column] == published
                    break
        else:
            pytest.fail("No se encontró noviembre en la columna identificada del Excel")
    finally:
        wb.close()
