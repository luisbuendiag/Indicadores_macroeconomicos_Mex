import copy
import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import estados_inegi_fuentes as fuentes


def test_periodos_sin_semestrales_ni_trimestres_futuros():
    h = ["Descriptores","2005|T1","2005|T2<P>","2005|6 Meses<P>","2005|T3","2005|Anual"]
    assert fuentes.columnas(h,2005,2) == (["2005-T1","2005-T2"],[1,2],["2005-T2"])
    with pytest.raises(ValueError,match="incompleta"):
        fuentes.columnas(h[2:],2005,2)


def test_geografias_unidades_e_indicadores():
    ids = fuentes.identificador
    assert ids("conjunto_de_datos_meitef_6 (pt_rem_ei_entidad)_chis2026 t2.csv","meitef")[:3] == ("pt_rem","ei","07")
    assert ids("conjunto_de_datos_pt_act_1_edomex2026 t2.csv","mtptref")[:3] == ("pt_rem","mtptref","15")
    assert ids("conjunto_de_datos_rem_ent_2_nacional2026 t2.csv","mtptref")[2] == "00"
    assert fuentes.medida("vab","Participación porcentual") is None
    assert fuentes.numero("0",True) == 0 and fuentes.numero("ND") is None
    with pytest.raises(ValueError):
        fuentes.numero("2.5",True)


def test_nueva_revision_sin_cambios_y_retencion(tmp_path):
    target = tmp_path/"edicion.json"
    base = {"trimestral":{"periodos":["2025-T1"]},"contrataciones":{"ejercicio":2025},"fuentes":{"zip":"A"}}
    assert fuentes.promover(target,copy.deepcopy(base),"2026-12-01") == "inicial"
    original = target.read_bytes()
    assert fuentes.promover(target,copy.deepcopy(base),"2026-12-02") == "sin cambios"
    assert target.read_bytes() == original
    rev = {**base,"fuentes":{"zip":"B"}}
    assert fuentes.promover(target,copy.deepcopy(rev),"2026-12-02") == "revisión de fuente"
    nueva = {**rev,"trimestral":{"periodos":["2025-T1","2025-T2"]},"fuentes":{"zip":"C"}}
    assert fuentes.promover(target,nueva,"2026-12-03") == "nueva edición"
    sealed = target.read_bytes()
    with pytest.raises(ValueError,match="retrocedieron"):
        fuentes.promover(target,base,"2026-12-04")
    assert target.read_bytes() == sealed
    assert json.loads(sealed)["fecha_consulta"] == "2026-12-03"


def test_archivo_historico_preserva_coberturas_y_faltantes():
    seed = Path(__file__).resolve().parents[1]/"data/source/n039/cnge_contratos_2020_2024.json"
    historia = json.loads(seed.read_text())
    assert list(historia["ejercicios"]) == ["2020","2021","2022","2023","2024"]
    assert all(set(geos)==fuentes.CLAVES for geos in historia["ejercicios"].values())
    assert historia["ejercicios"]["2020"]["00"]["contratos"]["valores"][3] is None
    oaxaca = historia["ejercicios"]["2024"]["20"]
    assert oaxaca["pesos"]["estatus"] == oaxaca["contratos"]["estatus"] == "Cobertura parcial"
    assert historia["ejercicios"]["2024"]["31"]["contratos"]["estatus"] == "Cobertura parcial"
    assert historia["ejercicios"]["2024"]["31"]["pesos"]["estatus"] == "Publicado"
    assert historia["ejercicios"]["2024"]["07"]["contratos"]["valores"][0] == 695


def test_el_cambio_de_ejercicio_no_borra_el_ultimo_cnge(tmp_path):
    seed = Path(__file__).resolve().parents[1]/"data/source/n039/cnge_contratos_2020_2024.json"
    initial = json.loads(seed.read_text())
    target = tmp_path/"edicion.json"

    def panel(year, total, source):
        return {
            "trimestral":{"periodos":["2026-T2"]},
            "contrataciones":{"ejercicio":year, "entidades":{"07":{"contratos":[total,0,0,total,0]}},
                              "procedimientos":initial["procedimientos"], "historico_inicial":initial},
            "fuentes":{"cnge":{"url":"https://www.inegi.org.mx/","sha256":source*64}},
        }

    # Migra el formato anterior, que solo tenía el último ejercicio fuera de 2020–2024.
    old = panel(2025,716,"a")
    fuentes.escribir(target,{**old,"fecha_consulta":"2026-12-03"})
    advance = panel(2026,700,"b")  # Ensayo de persistencia, no tabulado oficial de 2026.
    assert fuentes.promover(target,advance,"2027-12-03") == "nueva edición"
    result = json.loads(target.read_text())["contrataciones"]
    assert list(result["ejercicios_validados"]) == ["2025","2026"]
    assert result["ejercicios_validados"]["2025"] == {
        "entidades":old["contrataciones"]["entidades"], "fuente":old["fuentes"]["cnge"],
        "fecha_consulta":"2026-12-03"}
    assert result["historico_inicial"] == initial
    exact = target.read_bytes()
    assert fuentes.promover(target,advance,"2027-12-04") == "sin cambios"
    assert target.read_bytes() == exact
    assert fuentes.promover(target,panel(2026,701,"c"),"2027-12-05") == "revisión de fuente"
    rows = json.loads(target.read_text())["contrataciones"]["ejercicios_validados"]
    assert rows["2025"] == result["ejercicios_validados"]["2025"]
    assert rows["2026"]["entidades"]["07"]["contratos"][0] == 701
    assert rows["2026"]["fuente"]["sha256"] == "c"*64

    bad = panel(2026,701,"c")
    bad["contrataciones"]["procedimientos"] = ["total","otra"]
    sealed = target.read_bytes()
    with pytest.raises(ValueError, match="clasificación"):
        fuentes.promover(target,bad,"2027-12-06")
    assert target.read_bytes() == sealed
