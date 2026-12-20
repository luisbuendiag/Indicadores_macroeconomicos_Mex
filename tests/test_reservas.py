"""Tests para el indicador RESERVAS (reservas internacionales)."""
from __future__ import annotations

import json
import re
import socket
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib import error as urllib_error
from urllib import request as urllib_request

import openpyxl
import pytest

import lib_format as F
import lib_kpicfg

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "indicadores.json"
META_FILE = ROOT / "config" / "indicadores_meta.json"
XLSX_FILE = ROOT / "downloads" / "Indicadores_Macroeconomicos_Mexico_Actualizado.xlsx"


def _payload():
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def _meta():
    return json.loads(META_FILE.read_text(encoding="utf-8"))


def test_reservas_is_complementario():
    """RESERVAS pertenece a Entorno financiero, no al Panorama."""
    meta = _meta()
    assert "RESERVAS" in meta["complementario"]
    assert "RESERVAS" not in meta["principal"]
    cfg = lib_kpicfg.get_cfg()
    assert "RESERVAS" in cfg["COMPLEMENTARIOS"]
    assert "RESERVAS" not in cfg["PRINCIPAL"]


def test_reservas_meta_columns():
    """El perfil define 4 columnas con los formatos correctos.

    RESERVAS está en scaffolds (por convención del repo) y es copiado al
    profile en runtime por lib_data.apply_profile.
    """
    meta = _meta()
    prof = meta["scaffolds"].get("RESERVAS") or meta["profile"].get("RESERVAS")
    assert prof is not None
    cols = prof["columns"]
    assert len(cols) == 4
    assert cols[0]["label"] == "Reserva internacional"
    assert cols[0]["fmt"] == "mdd"
    assert cols[1]["label"] == "Cambio semanal"
    assert cols[1]["fmt"] == "mdd-signed"
    assert cols[2]["label"] == "Cambio YTD"
    assert cols[2]["fmt"] == "mdd-signed"
    assert cols[3]["label"] == "Variación anual"
    assert cols[3]["fmt"] == "pct-frac"


def test_reservas_kpi_format_and_values():
    """El KPI de RESERVAS sigue el rediseño: mdd sin $, signos correctos, YTD dual."""
    payload = _payload()
    r = payload["indicators"]["RESERVAS"]
    k = r["metrics"]["kpi"]

    assert k["ultimoFmt"].endswith(" mdd")
    assert "$" not in k["ultimoFmt"]
    assert k["varText"].endswith(" mdd")
    assert k["varLabel"] == "Cambio semanal"
    assert "%" in k["yoyText"]
    assert k["yoyLabel"] == "Variación anual"
    assert k["acumText"].endswith(" mdd")
    assert k["acumLabel"] == "Cambio YTD"
    assert k["acumPctText"] is None or "%" in k["acumPctText"]
    assert k["ultimoP"].startswith("Semana al")


def test_reservas_resumen_bullets():
    """El resumen genera 4 bullets coherentes."""
    payload = _payload()
    r = payload["indicators"]["RESERVAS"]
    resumen = r["metrics"]["resumen"]
    assert len(resumen) == 4
    # El saldo publicado se redondea al entero más cercano con .5 hacia arriba.
    saldo = Decimal(str(r["observations"][-1]["values"][0]))
    esperado = saldo.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    assert f"{esperado:,} mdd" in resumen[0]
    assert "variación semanal" in resumen[1].lower()
    assert "tasa anual" in resumen[2].lower() or "anual" in resumen[2].lower()
    assert "acumulado" in resumen[3].lower()


def test_reservas_observations_have_four_columns():
    """Cada observación enriquecida tiene 4 valores y los derivados son correctos."""
    payload = _payload()
    r = payload["indicators"]["RESERVAS"]
    obs = r["observations"]
    assert all(len(o["values"]) == 4 for o in obs)
    # Primera observación: sin cambio semanal, sin YTD, sin variación anual.
    assert obs[0]["values"][1] is None
    assert obs[0]["values"][2] is None
    assert obs[0]["values"][3] is None
    # Última observación: todos los derivados presentes.
    last = obs[-1]
    assert last["values"][0] is not None
    assert last["values"][1] is not None
    assert last["values"][2] is not None
    assert last["values"][3] is not None
    # El cambio semanal es la diferencia con la observación previa.
    assert round(last["values"][0] - obs[-2]["values"][0], 6) == pytest.approx(last["values"][1])


def test_reservas_ytd_uses_previous_year_end():
    """Cambio YTD = saldo - última observación del año previo."""
    payload = _payload()
    obs = payload["indicators"]["RESERVAS"]["observations"]
    # Encontrar la primera observación de 2019.
    first_2019 = next(o for o in obs if o["period"].startswith("2019"))
    last_2018 = [o for o in obs if o["period"].startswith("2018-")][-1]
    if first_2019["values"][2] is not None:
        assert round(first_2019["values"][0] - last_2018["values"][0], 6) == pytest.approx(first_2019["values"][2])


def test_reservas_yoy_uses_52_week_lag():
    """Variación anual apunta a ~52 semanas atrás."""
    from datetime import date, timedelta
    payload = _payload()
    obs = payload["indicators"]["RESERVAS"]["observations"]
    last = obs[-1]
    last_date = date.fromisoformat(last["period"])
    target = last_date - timedelta(weeks=52)
    candidates = [o for o in obs if o["period"] <= target.isoformat()]
    assert candidates
    base = max(candidates, key=lambda o: o["period"])
    expected_pct = (last["values"][0] - base["values"][0]) / abs(base["values"][0])
    assert round(expected_pct, 6) == pytest.approx(last["values"][3])


def test_reservas_boletin_button():
    """El botón de producto apunta al estado de cuenta de Banxico."""
    payload = _payload()
    r = payload["indicators"]["RESERVAS"]
    assert r.get("boletin_label") == "ESTADO DE CUENTA"
    url = r.get("url_boletin_oficial", "")
    assert "banxico.org.mx" in url
    assert "/publicaciones-y-prensa/estado-de-cuenta-semanal/" in url
    assert "reservas-internacionales" not in url


def test_reservas_medio_millon_redondea_hacia_arriba():
    assert F.fmt_val(256232.5, "mdd") == "256,233 mdd"
    assert F.fmt_val(256232.49, "mdd") == "256,232 mdd"


def test_reservas_format_lib():
    """fmt_val soporta mdd y mdd-signed con signos Unicode."""
    assert F.fmt_val(258564.1, "mdd") == "258,564 mdd"
    assert F.fmt_val(256232.5, "mdd") == "256,233 mdd"
    assert F.fmt_val(1192, "mdd-signed") == "+1,192 mdd"
    assert F.fmt_val(-45, "mdd-signed") == "−45 mdd"
    assert F.fmt_val(0.057959, "pct-frac") == "5.8%"
    assert F.fmt_val(-0.012, "pct-frac") == "-1.2%"
    # El KPI agrega el signo + en los textos del resumen.
    assert F.fmt_val(0.057959, "pct-frac").startswith("5.8")
    assert F.fmt_val(-0.012, "pct-frac").startswith("-1.2")


def test_reservas_excel_sheet():
    """El libro Excel contiene la hoja de reservas con 4 columnas de datos."""
    wb = openpyxl.load_workbook(XLSX_FILE)
    assert "RESERVAS" in wb.sheetnames
    ws = wb["RESERVAS"]
    headers = {c.value for row in ws for c in row if isinstance(c.value,str)}
    assert {"Periodo", "Reserva internacional", "Cambio semanal", "Cambio YTD", "Variación anual"} <= headers


def test_reservas_url_responde_200():
    """El URL final del botón responde HTTP 200 y es un endpoint vigente."""
    payload = _payload()
    url = payload["indicators"]["RESERVAS"].get("url_boletin_oficial", "")
    assert url
    req = urllib_request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib_request.urlopen(req, timeout=20) as r:
            assert r.status == 200
    except urllib_error.HTTPError as e:
        if e.code in (404, 410):
            pytest.fail(f"URL final responde {e.code}")
        pytest.skip(f"HTTP {e.code} desde el endpoint (probable bloqueo temporal)")
    except (urllib_error.URLError, socket.timeout, OSError):
        pytest.skip("sin conectividad al endpoint externo")


def test_reservas_periodo_sin_doble_semana():
    """El periodo no repite 'Semana al' ni 'SEMANA AL'."""
    payload = _payload()
    r = payload["indicators"]["RESERVAS"]
    per = r.get("periodo_referencia", "")
    assert per
    assert per.lower().count("semana al") == 1


def test_reservas_css_herencia_color_claro():
    """El valor .num hereda color; en tarjetas oscuras es blanco."""
    css = (ROOT / "assets" / "css" / "styles.css").read_text(encoding="utf-8")
    assert ".mini .num {" in css and "color: inherit" in css
    assert ".mini.dark .num { color: #fff !important; }" in css


def test_reservas_no_inline_color_oscuro_saldo():
    """El mini KPI oscuro de RESERVAS no fuerza color oscuro en el saldo."""
    app = (ROOT / "assets" / "js" / "app.js").read_text(encoding="utf-8")
    reservas_block = re.search(r'else if \(ind\.key === "RESERVAS"\) \{.*?\);\s*\}', app, re.DOTALL)
    assert reservas_block
    block = reservas_block.group(0)
    assert 'style: `color:${saldoColor}`' not in block
    assert "COLORS.INK" not in block


def test_reservas_distingue_base_semanal_del_cierre_oficial_y_conserva_datos():
    from lib_metrics import _reservas_metrics

    ind = {"key": "RESERVAS", "observations": [
        {"period": "2025-12-26", "values": [252129.6]},
        {"period": "2026-01-02", "values": [251827.6]},
        {"period": "2026-11-27", "values": [256112.8]},
        {"period": "2026-12-04", "values": [256232.5]},
    ]}
    metric = _reservas_metrics(ind, {})
    kpi = metric["kpi"]
    assert kpi["acumBasePeriod"] == "2025-12-26"
    assert kpi["acumMag"] == pytest.approx(4102.9)
    assert kpi["varMag"] == pytest.approx(119.7)
    assert "26 de diciembre de 2025" in metric["resumen"][-1]
    assert "cierre" not in metric["resumen"][-1]
    assert [o["values"][0] for o in ind["observations"]] == [252129.6, 251827.6, 256112.8, 256232.5]
    assert [c["label"] for c in ind["columns"]] == ["Reserva internacional", "Cambio semanal", "Cambio YTD", "Variación anual"]


def test_reservas_no_inventa_base_al_faltar_el_anio_previo():
    from lib_metrics import _reservas_metrics

    ind = {"key": "RESERVAS", "observations": [
        {"period": "2024-12-27", "values": [210000]},
        {"period": "2026-01-02", "values": [251827.6]},
    ]}
    metric = _reservas_metrics(ind, {})
    assert metric["kpi"]["acumBasePeriod"] is None
    assert metric["kpi"]["acumMag"] is None
    assert not any("cambio acumulado" in t for t in metric["resumen"])


def test_excel_individual_reservas_anota_base_sin_cambiar_tabla_ni_libro_maestro(tmp_path):
    from build_excel import build_workbook

    ind = _payload()["indicators"]["RESERVAS"]
    individual = build_workbook([ind]).wb
    individual.save(tmp_path / "reservas.xlsx")
    ws = openpyxl.load_workbook(tmp_path / "reservas.xlsx")["Reservas internacionales"]
    assert "última observación semanal del año anterior" in ws["A5"].value
    assert "no al cierre oficial" in ws["A5"].value
    assert ws["D9"].value == "Cambio YTD"
    table = next(t for t in ws.tables.values() if t.ref.startswith("A9:"))
    assert table.tableColumns[3].name == "Cambio YTD"
    last_row = int(table.ref.split(":")[1][1:])
    assert ws.cell(last_row, 4).value == ind["observations"][-1]["values"][2]
    assert ws.cell(last_row, 4).data_type == "n"
    general = build_workbook([ind], general=True).wb["RESERVAS"]
    assert not general["A5"].value
    assert general["D9"].value == "Cambio YTD"
