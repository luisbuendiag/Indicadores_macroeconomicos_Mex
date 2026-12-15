"""Cierres bancarios reales simulados, sin consultas ni publicación."""
from datetime import date, datetime, timedelta
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lib_freshness import compute_state, latest_expected_business_date


def now(s):
    return datetime.fromisoformat(f"{s}:00-06:00")


@pytest.mark.parametrize(("instant", "fresca", "consulta"), [
    ("2026-12-24T14:00", "2026-12-24", "2026-12-24"),
    ("2026-12-25T14:00", "2026-12-24", "2026-12-24"),
    ("2026-12-28T11:59", "2026-12-24", "2026-12-24"),
    ("2026-12-28T12:00", "2026-12-24", "2026-12-28"),
    ("2026-12-28T13:59", "2026-12-24", "2026-12-28"),
    ("2026-12-28T14:00", "2026-12-28", "2026-12-28"),
    ("2026-12-31T14:00", "2026-12-31", "2026-12-31"),
    ("2027-01-01T14:00", "2026-12-31", "2026-12-31"),
    ("2027-01-04T06:10", "2026-12-31", "2026-12-31"),
    ("2027-01-04T12:00", "2026-12-31", "2027-01-04"),
    ("2027-01-04T14:00", "2027-01-04", "2027-01-04"),
    ("2027-03-26T15:00", "2027-03-24", "2027-03-24"),
])
def test_fix_espera_solo_dias_bancarios(instant, fresca, consulta):
    clock = now(instant)
    assert latest_expected_business_date(clock, banking=True) == date.fromisoformat(fresca)
    assert latest_expected_business_date(clock, tolerance=timedelta(0), banking=True) == date.fromisoformat(consulta)


@pytest.mark.parametrize(("instant", "expected"), [
    ("2027-01-01T14:00", "ACTUALIZADO"),
    ("2027-01-04T13:59", "ACTUALIZADO"),
    ("2027-01-04T14:00", "REZAGADO"),
])
def test_estado_fix_en_cambio_de_anio(instant, expected):
    result = compute_state(
        "TIPOCAMBIO", "2026-12-31", {"frecuencia": "Diaria (hábiles bancarios)"},
        calendar=[], update_log={}, now=now(instant),
    )
    assert result["estado"] == expected



def test_no_cambia_series_genericas_ni_se_inventan_cierres_para_otro_anio():
    assert latest_expected_business_date(now("2027-01-01T14:00")) == date(2027, 1, 1)
    assert latest_expected_business_date(now("2029-01-01T14:00"), banking=True) == date(2029, 1, 1)


@pytest.mark.parametrize(("instant", "observed", "state", "label", "expected_message"), [
    ("2026-12-25T14:00", "2026-12-24", "ACTUALIZADO", "Dic 26", "24 de diciembre de 2026"),
    ("2026-12-28T13:59", "2026-12-24", "ACTUALIZADO", "Dic 26", "24 de diciembre de 2026"),
    ("2026-12-28T14:00", "2026-12-24", "REZAGADO", "Dic 26", "28 de diciembre de 2026"),
    ("2026-12-28T14:00", "2026-12-28", "ACTUALIZADO", "Dic 26", "28 de diciembre de 2026"),
    ("2026-12-28T14:00", "Dic 26", "ACTUALIZADO", "Dic 26", "Dic 26"),
    ("2027-01-04T14:00", "2026-12-31", "REZAGADO", "Ene 27", "4 de enero de 2027"),
])
def test_estado_fix_distingue_dias_y_conserva_etiqueta_mensual(instant, observed, state, label, expected_message):
    result = compute_state(
        "TIPOCAMBIO", observed, {"frecuencia": "Diaria"},
        calendar=[], update_log={}, now=now(instant),
    )
    assert (result["estado"], result["periodo_oficial"]) == (state, label)
    assert expected_message in result["motivo"]

