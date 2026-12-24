"""Semanas sin saldo y transición al primer corte disponible del año."""
from lib_metrics import _reservas_metrics
from sources.banxico import _raw_observations, _monthly_last


def test_sie_semana_incompleta():
    datos = [
        {"fecha": "24/12/2026", "dato": "1,200.5"},
        {"fecha": "31/12/2026", "dato": None},
        {"fecha": "01/01/2027", "dato": "N/E"},
        {"fecha": "08/01/2027", "dato": "NaN"},
        {"fecha": "15/01/2027", "dato": "1,205.5"},
    ]
    obs = _raw_observations(datos)
    assert [o["period"] for o in obs] == ["2026-12-24", "2027-01-15"]
    assert _monthly_last(datos) == [
        {"period": "Dic 26", "values": [1200.5]},
        {"period": "Ene 27", "values": [1205.5]},
    ]
    kpi = _reservas_metrics({"observations": obs}, {}, offline=True)["kpi"]
    assert kpi["acumBasePeriod"] == "2026-12-24"
    assert kpi["acumMag"] == 5
    assert kpi["varMag"] is None


def test_semana_sin_saldo_con_base_previa():
    ind = {"observations": [
        {"period": "2026-12-24", "values": [100]},
        {"period": "2026-12-31", "values": [105]},
        {"period": "2027-01-08", "values": [None]},
    ]}
    assert _reservas_metrics(ind, {}, offline=True) is None
    assert ind["observations"][-1]["values"] == [None] * 4
    ind["observations"].append({"period": "2027-01-15", "values": [107]})
    kpi = _reservas_metrics(ind, {}, offline=True)["kpi"]
    assert kpi["varMag"] is None
    assert kpi["acumBasePeriod"] == "2026-12-31"
    assert kpi["acumMag"] == 2
