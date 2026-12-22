import lib_metrics as metrics
from lib_format import per_long


def test_remesas_distingue_mes_acumulado_y_serie():
    assert per_long("Ene 80") == "enero de 1980"
    assert per_long("4T-99") == "cuarto trimestre de 1999"
    ind = {"key": "REMESAS", "observations": [
        {"period": "Feb 95", "values": [248.0605, None, None, None]},
        {"period": "Oct 26", "values": [6068.6605, .06277, 53255.2866, .02623]}]}
    k = metrics.compute_kpi(ind, metrics._kpicfg_and_colors()[0])
    for lines in (metrics.resumen(ind, k, None), metrics.analysis(ind, k)):
        assert "$6,069 millones de dólares" in lines[0] and "6.3%" in lines[0]
        assert "$53,255 millones de dólares" in lines[1] and "2.6%" in lines[1]
        assert "$248 millones de dólares (febrero de 1995)" in lines[2]
    ind["observations"][-1]["values"] = [6068.6605, 0, None, None]
    result = " ".join(metrics.resumen(ind, k, None))
    assert "0.0%" in result and "acumulado" not in result
