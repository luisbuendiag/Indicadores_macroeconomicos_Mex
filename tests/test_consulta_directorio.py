"""Controles del directorio SE independientes de la edición del día."""
from consulta_se import indicator_detail, related_links


def test_fix_conserva_decimales_fecha_y_unidad():
    kpi = dict(ultimoP="24 Dic 26", ultimoRaw=19.851, ultimoFmt="$19.85", lastI=0)
    data = dict(metrics=dict(kpi=kpi), last_observation="2026-12-24",
                observations=[dict(period="2026-12-24", values=[19.851])])
    detail = indicator_detail("TIPOCAMBIO", data)
    assert detail == "24 de diciembre de 2026 · 19.8510 pesos por dólar"
    for change in [dict(ultimoRaw=None), dict(ultimoP="23 Dic 26"), dict(lastI=-1), dict(ultimoRaw=19.85)]:
        assert "sin dato" in indicator_detail("TIPOCAMBIO", dict(data, metrics=dict(kpi=kpi | change)))


def test_inpc_usa_variacion_del_indice_del_mismo_mes():
    kpi = dict(ultimoP="Nov 26", ultimoRaw=3.88, varMag=0.1)
    row = dict(period="Nov 26", values=[148.176, 0.78, 3.88])
    data = dict(metrics=dict(kpi=kpi), observations=[row],
                columns=[{},dict(label="INPC var. mensual (%)", fmt="pct-raw"),
                         dict(label="INPC inflación anual (%)", fmt="pct-raw")])
    def detail():
        return indicator_detail("INPC", data)
    assert detail() == "Noviembre de 2026 · Inflación anual de 3.88% · Variación mensual de 0.78%"
    for value, expected in [(0, "0.00%"), (-0.03, "-0.03%")]:
        row["values"][1] = value
        assert detail().endswith(expected)
    row["values"][1] = 0.78
    for rows in ([row, row], [dict(row, period="Oct 26")], [dict(row, values=[148, 2, 4])],
                 [dict(row, values=[148, None, 3.88])], []):
        data["observations"] = rows
        assert "mensual" not in detail() and "3.88%" in detail()
    data["observations"] = [row]
    data["columns"][1]["fmt"] = "pct-frac"
    assert "mensual" not in detail()


def test_desocupacion_identifica_serie_y_no_inventa_ajuste():
    data = dict(metrics=dict(kpi=dict(ultimoP="Nov 26", ultimoRaw=2.81389)))
    assert "originales" not in indicator_detail("DESOCUP", data)
    data["ajuste_estacional"] = "Cifras originales"
    assert indicator_detail("DESOCUP", data).endswith("Tasa de desocupación de 2.8% · Cifras originales")


def test_enlaces_sin_destinos_ausentes():
    for group, code, k in (("indicador", "INPC", "INPP"), ("estado", "07", "REMESAS"),
                           ("socio", "CAN", "TIPOCAMBIO")):
        nav = related_links(group, code, {k: {}})
        assert nav.count("href=") == 1 and f"../../indicador/{k}/" in nav
        assert not related_links(group, code, {})
