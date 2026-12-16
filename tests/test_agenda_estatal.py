from datetime import date
from build_calendar import _map_inegi_events, _load_map, _to_new_event, _to_legacy_item
from calendar_ics import calendar_bytes


def mapped(*programs):
    rows = [dict(program=p, date=date(2026, 12, 3), period="2025") for p in programs]
    return _map_inegi_events(rows, _load_map(), [])


def test_agenda_separa_avance_y_reporte_y_no_activa_fichas():
    report = "(RAIAVL). Reporte del registro de la industria automotriz de vehículos ligeros"
    events = mapped(report, report, "(RAIAVL). Avance referente a las ventas",
                    "Mediciones por Entidad Federativa (MEITEF)",
                    "Remuneraciones por Entidad Federativa (MTPTREF)",
                    "Censo Nacional de Gobiernos Estatales (CNGE) 2026",
                    "Censo Nacional de Gobierno Federal (CNGF) 2026",
                    "Indicador por Entidad Federativa (IGAE)")
    assert sorted(e["indicator"] for e in events) == ["CNGE", "CNGF", "MEITEF", "MTPTREF", "RAIAVL"]
    for event in events:
        for convert in (_to_new_event, _to_legacy_item):
            value = convert(event, date(2026, 12, 15))
            assert value["solo_agenda"] and not value["usar_para_frescura"]


def test_ediciones_del_censo_con_igual_referencia_no_colisionan():
    def event(year):
        row, = mapped(f"Censo Nacional de Gobiernos Estatales (CNGE) {year}")
        return _to_new_event(row, date(2026, 12, 15))

    first, second = event(2025), event(2026)
    assert first["reference_period"] == second["reference_period"] == "2025"
    moved = dict(second, publication_date="2026-12-20")
    cal = calendar_bytes(dict(as_of="2026-12-15", events=[first, second, moved]))
    assert cal.count(b"BEGIN:VEVENT") == 2
    assert b"DTSTART;VALUE=DATE:20261220" in cal
