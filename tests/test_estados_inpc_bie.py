import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_estados import assemble_estados  # noqa: E402
from build_estados_inpc_bie import SERIE_NACIONAL, SERIES_ESTATALES, build_inpc_bie  # noqa: E402

NOW = datetime(2026, 11, 27, 13, 0, tzinfo=timezone.utc)
CATALOG = {"entidades": [{"clave": f"{n:02d}", "nombre": f"Entidad {n}"} for n in range(1, 33)]}
# Cifras oficiales de octubre de 2026 (boletín INEGI 684/26): 147.026, +0.65 % mensual, 3.75 % anual.
NAC = {"2025-10": 141.708, "2026-09": 146.075, "2026-10": 147.026}


def indicadores(last=("Oct 26", [147.026, 0.65, 3.75]), periodo="Octubre de 2026", fecha="9 de noviembre de 2026"):
    return {"indicators": {"INPC": {"observations": [{"period": "Sep 26", "values": [146.075, 0.42, 3.45]},
                                                      {"period": last[0], "values": last[1]}],
                                     "periodo_referencia_oficial": periodo, "fecha_publicacion_oficial": fecha}}}


def series(overrides=None):
    data = {SERIE_NACIONAL: NAC}
    for clave, serie in SERIES_ESTATALES.items():
        k = int(clave)
        data[serie] = {"2025-10": 140.0 + k / 10, "2026-09": 145.0 + k / 10, "2026-10": 145.5 + k / 10}
    data.update(overrides or {})

    def fetch(serie):
        if serie not in data:
            raise RuntimeError(f"BIE {serie}: sin observaciones")
        return [{"ym": ym, "value": v} for ym, v in sorted(data[serie].items())]
    return fetch


def test_edicion_completa_y_compatible_con_la_ficha_estatal():
    edition = build_inpc_bie(CATALOG, indicadores(), series(), NOW)
    assert edition["indicadores"][0]["periodo"] == "2026-10"
    assert edition["indicadores"][0]["publicado_en"] == "2026-11-09"
    assert edition["indicadores"][0]["boletin_mensual"]["url"].endswith("/2026/inpc/inpc_2q2026_11.pdf")
    assert edition["nacional"]["INPC"]["valor"] == 3.75
    assert edition["nacional"]["INPC"]["variacion_mensual"] == 0.65
    assert len(edition["entidades"]) == 32
    ags = edition["entidades"][0]["ind"]["INPC"]
    assert ags["serie"] == "894950" and ags["valor"] == round((145.6 / 140.1 - 1) * 100, 2)
    snapshot = assemble_estados(CATALOG, [edition])
    assert snapshot["nacional"]["INPC"]["valor"] == 3.75


def test_series_oficiales_del_arbol():
    assert SERIES_ESTATALES["01"] == "894950"
    assert SERIES_ESTATALES["21"] == "903550"
    assert SERIES_ESTATALES["32"] == "908280"
    assert len(set(SERIES_ESTATALES.values())) == 32


def test_nacional_distinto_al_de_la_ficha_se_rechaza():
    with pytest.raises(ValueError, match="no coincide con la ficha"):
        build_inpc_bie(CATALOG, indicadores(), series({SERIE_NACIONAL: {**NAC, "2026-10": 147.100}}), NOW)


def test_falta_el_mes_en_una_entidad():
    falta = {"2025-10": 140.0, "2026-09": 145.0}
    with pytest.raises(ValueError, match="Serie 908280 sin 2026-10"):
        build_inpc_bie(CATALOG, indicadores(), series({"908280": falta}), NOW)


def test_falla_de_consulta_se_propaga_para_conservar_la_edicion_anterior():
    def roto(serie):
        raise RuntimeError("BIE: timeout")
    with pytest.raises(RuntimeError):
        build_inpc_bie(CATALOG, indicadores(), roto, NOW)


def test_fecha_oficial_de_otro_periodo_se_rechaza():
    with pytest.raises(ValueError, match="no corresponde al periodo"):
        build_inpc_bie(CATALOG, indicadores(periodo="Septiembre de 2026"), series(), NOW)


def test_periodo_no_retrocede():
    with pytest.raises(ValueError, match="retrocede"):
        build_inpc_bie(CATALOG, indicadores(), series(), NOW, previo_periodo="2026-11")


def test_diciembre_publica_en_enero():
    nac = {"2025-12": 140.0, "2026-11": 147.5, "2026-12": 148.0}
    ind = indicadores(last=("Dic 26", [148.0, round((148 / 147.5 - 1) * 100, 2), round((148 / 140 - 1) * 100, 2)]),
                      periodo="Diciembre de 2026", fecha="9 de enero de 2027")
    datos = {s: {"2025-12": 140.0, "2026-11": 147.0, "2026-12": 147.5} for s in SERIES_ESTATALES.values()}
    edition = build_inpc_bie(CATALOG, ind, series({SERIE_NACIONAL: nac, **datos}), NOW)
    assert edition["indicadores"][0]["boletin_mensual"]["url"].endswith("/2027/inpc/inpc_2q2027_01.pdf")
