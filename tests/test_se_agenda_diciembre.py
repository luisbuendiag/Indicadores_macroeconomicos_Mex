"""F-019. Una semana distinta del mismo mes no confirma la agenda."""
from datetime import date, datetime
import json
import pytest
import build_calendar as cal
import calendar_ics as ics
import lib_freshness as freshness

DAY = date(2026, 12, 22)
ROW = {"period": "2026-12-18", "values": [250000.0]}


def event():
    return {"indicator": "RESERVAS", "institution": "Banco de México",
            "date": DAY, "period": "18 de diciembre de 2026", "product": "Reservas",
            "publication_evidence": True}


def series(rows):
    return {"RESERVAS": {"fuente": {"serie": "SF43707"}, "observations": rows}}


@pytest.mark.parametrize("rows", [[], [dict(ROW, period="2026-12-11")], [ROW, ROW],
                                 *[[dict(ROW, values=[v])] for v in
                                   (None, True, "250000", float("nan"), float("inf"), 0, -1)]])
def test_sin_saldo_comprobable(rows):
    e = event()
    cal._confirm_reserves([e], series(rows), DAY)
    assert cal._new_status(e, DAY) == cal._legacy_status(e, DAY) == "por_confirmar"
    assert not cal._to_legacy_item(e, DAY)["publication_confirmed"]


def test_fuente_y_fecha():
    e = event()
    other = series([ROW])
    other["RESERVAS"]["fuente"]["serie"] = "OTRA"
    cal._confirm_reserves([e], other, DAY)
    assert not e["publication_evidence"]
    yesterday = date(2026, 12, 21)
    cal._confirm_reserves([e], series([ROW]), yesterday)
    assert cal._new_status(e, yesterday) == "próximo"
    assert not cal._to_new_event(e, yesterday)["publication_confirmed"]


def test_corte_actual_prevalece_y_conserva_uid(tmp_path, monkeypatch):
    monkeypatch.setattr(cal, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cal, "NEW_OUT", tmp_path / "calendario.json")
    monkeypatch.setattr(cal, "LEGACY_OUT", tmp_path / "legacy.json")
    monkeypatch.setattr(cal, "_build_events", lambda *_: ([event()], [], {}))
    uids = []
    for rows, status, flag in [([], "por_confirmar", "TENTATIVE"), ([ROW], "publicado", "CONFIRMED")]:
        data = cal.build(DAY, True, indicators=series(rows))
        new = json.loads(cal.NEW_OUT.read_text())["events"][0]
        old = data["items"][0]
        assert new["status"] == old["estatus"] == status
        assert new["publication_confirmed"] == old["publication_confirmed"] == bool(rows)
        output = ics.calendar_bytes(json.loads(cal.NEW_OUT.read_text())).decode()
        assert "STATUS:" + flag in output
        uids.append(next(s for s in output.splitlines() if s.startswith("UID:")))
    assert uids[0] == uids[1]
    (tmp_path / "indicadores.json").write_text(json.dumps({"indicators": series([ROW])}))
    assert cal.build(DAY, True)["items"][0]["publication_confirmed"]
    assert not cal.build(DAY, True, indicators={})["items"][0]["publication_confirmed"]


def test_plazo_se_conserva_al_cambiar_mes():
    items = [{"clave": "RESERVAS", "fecha_iso": "2026-12-01", "estatus": "por_confirmar",
              "periodo_referencia": "27 de noviembre de 2026"}]
    now = datetime(2026, 12, 1, 15)
    assert freshness._expected_reserves(items, now.date(), now, "Semanal")[0] == "2026-11"


def test_imoam_respaldo_completo(monkeypatch):
    for source in (cal.calendar_inegi, cal.calendar_se, cal.calendar_banxico):
        monkeypatch.setattr(source, "fetch", lambda *_a, **_kw: ([], {}))
    events, _, _ = cal._build_events(DAY, offline=True)
    items = [e for e in events if e["indicator"] == "IMOAM" and e["date"].year == 2026]
    assert len(items) == len({e["period"] for e in items}) == 12
    for item in items:
        assert item["url"].endswith(item["date"].strftime("/imoam2026_%m.pdf"))
        assert not cal._publication_evidence(item, DAY, {}, {}).get("publication_confirmed")
