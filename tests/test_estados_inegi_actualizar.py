import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from estados_inegi_actualizar import agenda, corresponde
from estados_inegi_panel import porcentaje, resumen_contratos


def test_agenda_distingue_la_medicion_trimestral_y_la_anual(tmp_path):
    datos = tmp_path / "cache/saladeprensa"
    datos.mkdir(parents=True)
    (datos / "inegi_2026.json").write_text(
        json.dumps(
            [
                {
                    "fecha": "03/12/2026",
                    "programa": "Mediciones (MEITEF)",
                    "periodo": "Segundo trimestre de 2026",
                },
                {
                    "fecha": "03/12/2026",
                    "programa": "Puestos (MTPTREF)",
                    "periodo": "Segundo trimestre de 2026",
                },
                {"fecha": "03/12/2026", "programa": "Censo (CNGE)", "periodo": "2025"},
                {"fecha": "03/12/2026", "programa": "Censo (CNGF)", "periodo": "2025"},
                {
                    "fecha": "17/12/2026",
                    "programa": "Medición (MEI)",
                    "periodo": "2025",
                },
            ]
        )
    )
    hoy = date(2026, 12, 3)
    assert agenda(tmp_path, date(2026, 12, 2)) == {}
    fechas = agenda(tmp_path, hoy)
    assert fechas == {
        "meitef": (hoy, "2026-T2"),
        "mtptref": (hoy, "2026-T2"),
        "cnge": (hoy, 2025),
    }
    anterior = {
        "trimestral": {"periodos": ["2026-T1"]},
        "contrataciones": {"ejercicio": 2025},
    }
    control = {"trimestral": hoy.isoformat(), "anual": hoy.isoformat()}
    assert corresponde(anterior, control, fechas, "trimestral", hoy)
    assert not corresponde(anterior, control, fechas, "anual", hoy)
    assert corresponde(anterior, control, fechas, "anual", date(2026, 12, 10))


def test_cuotas_tienen_denominadores_independientes():
    texto = resumen_contratos(
        {
            "contratos": [716, 561, 96, 59, 0],
            "pesos": [5292552443, 0, 0, 3041048583, 0],
        },
        2025,
    )
    assert "8.2%" in texto and "57.5%" in texto
    assert (
        porcentaje(None, 100) is None
        and porcentaje(0, 0) is None
        and porcentaje(0, 2) == 0
    )


def test_corte_estatal_conserva_el_dia_civil_en_las_descargas():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from estados_inegi_panel import edicion

    niveles = {
        "totales": {
            "vab_real_ei": [100, 100, 100, 100, 104],
            "puestos_ei": [1, 1, 1, 1, 1],
        },
        "sectores": {"vab_real_ei": {"11": [100] * 5}, "puestos_ei": {"11": [1] * 5}},
    }
    panel = {
        "fecha_consulta": "2026-12-03",
        "fuentes": {"cnge": {"url": "CNGE"}, "meitef": {"url": "MEITEF"}},
        "trimestral": {
            "periodos": ["2025-T2", "2025-T3", "2025-T4", "2026-T1", "2026-T2"],
            "preliminares": [],
            "entidades": {"07": niveles, "00": niveles},
        },
        "contrataciones": {"ejercicio": 2025, "entidades": {"07": {}, "00": {}}},
    }
    resultado = edicion(panel)
    marca = datetime.fromisoformat(resultado["actualizado"]).astimezone(
        ZoneInfo("America/Mexico_City")
    )
    assert marca.date().isoformat() == panel["fecha_consulta"]
    assert resultado["nacional"]["MEITEF"]["valor"] == 4


def test_falla_de_origen_conserva_la_edicion_publicada(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from refresh_estados import panel_estatal
    import estados_inegi_actualizar as fuente

    def interrumpir(*args):
        raise TimeoutError("INEGI")

    monkeypatch.setattr(fuente, "consultar", interrumpir)
    now = datetime(2026, 12, 15, tzinfo=timezone.utc)
    assert panel_estatal(tmp_path, {}, now) is None
    anterior = {
        "estado": "oficial", "actualizado": now.isoformat(),
        "indicadores": [{"clave": "MEITEF"}],
        "nacional": {"MEITEF": {"valor": 1}},
        "entidades": [{"clave": f"{i:02}", "ind": {"MEITEF": {"valor": i}}}
                      for i in range(1, 33)],
    }
    path = tmp_path / "estados.json"
    path.write_text(json.dumps(anterior))
    recuperada = panel_estatal(tmp_path, {}, now)
    assert recuperada["entidades"] == anterior["entidades"]
    assert json.loads(path.read_text()) == anterior
