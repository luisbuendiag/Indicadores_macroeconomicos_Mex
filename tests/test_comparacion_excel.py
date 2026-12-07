"""Verifica las descargas reales de ambos comparadores sin navegador ni red."""
import gzip
import json
from pathlib import Path
import subprocess

import pytest
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]


def test_comparadores_js():
    subprocess.run(
        ["node", "--test", "tests/comparadores.test.mjs", "tests/comparacion-excel.test.mjs"],
        cwd=ROOT, check=True, timeout=60,
    )


def test_libros_comparadores(tmp_path):
    script = """
    import {readFileSync, writeFileSync} from "node:fs";
    import {gunzipSync} from "node:zlib";
    import {estados, socios, libro} from "./assets/js/comparacion-excel.mjs";
    import {filasComparador} from "./assets/js/estatal.mjs";
    import {resumir, filasCmpMundial, modeloIed, mesLargo} from "./assets/js/fichas-mundiales.mjs";
    const data = JSON.parse(readFileSync("data/estados.json"));
    const claves = ["19","07","14"];
    const comercio = JSON.parse(gunzipSync(readFileSync("downloads/mundial/historial.json.gz")));
    const ied = JSON.parse(readFileSync("data/mundial_ied.json"));
    const R = resumir({comercio}), sel = ["JPN","USA","CHN","AND"];
    const periodo = mesLargo(R.inicio)+"–"+mesLargo(R.fin);
    const filas = filasCmpMundial(R,sel,{ied});
    const local = estados(data,claves,filasComparador(data,claves));
    const mundo = socios(R,sel,filas,sel.map(k=>modeloIed(ied,k)),periodo,"Banxico");
    writeFileSync(process.argv[2],await libro(local));
    writeFileSync(process.argv[3],await libro(mundo));
    """
    local, mundo = tmp_path / "local.xlsx", tmp_path / "mundo.xlsx"
    subprocess.run(["node", "--input-type=module", "-", local, mundo],
                   input=script,
                   text=True, cwd=ROOT, timeout=60, check=True)
    data = json.loads((ROOT / "data/estados.json").read_bytes())
    entities = {e["clave"]: e for e in data["entidades"]}
    sheet = load_workbook(local).active
    assert sheet.freeze_panes == "B3"
    assert sheet["G2"].value == "Nacional"
    rows = {r[0].value: r for r in sheet.rows}
    for j, key in enumerate(["19", "07", "14"], 3):
        entity = entities[key]
        assert sheet.cell(2, j + 1).value == entity["nombre"]
        for ind in data["indicadores"]:
            if ind.get("estatus") == "pendiente":
                continue
            row = rows[ind["nombre"]]
            assert row[1].value
            value = entity["ind"].get(ind["clave"], {}).get("valor")
            if value is None:
                assert row[j].value == "Sin dato"
            else:
                pct = ind["formato"] == "pct"
                assert ("%" in row[j].number_format) == pct
                assert row[j].value == pytest.approx(value / (100 if pct else 1))

    with gzip.open(ROOT / "downloads/mundial/historial.json.gz") as src:
        trade = json.load(src)
    ied = json.loads((ROOT / "data/mundial_ied.json").read_bytes())
    sheet = load_workbook(mundo).active
    rows = {r[0]: r for r in sheet.values}
    months = sorted(trade["total_mexico"])[-12:]
    assert months[-1] == trade["periodo_ultimo"]
    for j, iso in enumerate(["JPN", "USA", "CHN", "AND"], 3):
        country = trade["paises"][iso]
        assert sheet.cell(2, j + 1).value == country["nombre"]
        x, m = [sum(country["mensual"][t][k] for t in months) / 1000 for k in "XM"]
        for label, expected in [("Comercio total", x + m), ("Saldo de México", x - m),
                                ("Exportaciones de México", x), ("Importaciones de México", m)]:
            assert rows[label][2] == "mdd"
            assert rows[label][j] == pytest.approx(expected)
        amount = ied["paises"].get(iso, {}).get("reciente", {}).get("total") or {}
        value = rows["IED en México"][j]
        if amount.get("estado") == "publicado":
            assert value == pytest.approx(amount["mdd"])
        elif amount.get("estado") == "confidencial":
            assert value == "Confidencial"
        else:
            assert value in ("Sin dato", "—")
