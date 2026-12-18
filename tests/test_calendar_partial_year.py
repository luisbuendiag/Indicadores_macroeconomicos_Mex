"""Una respuesta del año siguiente no acredita cobertura del año en curso."""
from datetime import date

import build_calendar as cal
from lib_freshness import compute_state


def test_adjacent_year_does_not_suppress_current_inegi_backup(monkeypatch):
    today = date(2026, 12, 18)
    cases = {"IGAE": ("Sep 26", 23), "BCMM": ("Oct 26", 23), "DESOCUP": ("Oct 26", 24)}
    backup = cal._load_fallback_events([2026])
    current = [e for e in backup if e["indicator"] in cases and e["date"] and e["date"].month >= 11]
    future = [dict(e, date=date(2027, 1, 25), period="Diciembre de 2026")
              for e in current if e["date"].month == 12]
    assert {e["indicator"] for e in future} == set(cases)
    for source in (cal.calendar_inegi, cal.calendar_banxico, cal.calendar_se):
        monkeypatch.setattr(source, "fetch", lambda *a, **kw: ([], {}))
    monkeypatch.setattr(cal, "_map_inegi_events", lambda *a: future)
    events, rules, status = cal._build_events(today, offline=True)
    items = cal._build_legacy_payload(events, rules, today, status)["items"]
    for key, (period, day) in cases.items():
        ind = {"frecuencia": "Mensual", "observations": [{"period": period}]}
        state = compute_state(key, period, manifest_row={"frecuencia": "Mensual"}, calendar=items, as_of=today, ind=ind, update_log={})
        assert state["estado"] == "ACTUALIZADO", (key, state)
        assert state["proxima_publicacion"] == f"{day} de diciembre de 2026"
        assert any(e["indicator"] == key and e["date"].year == 2027 for e in events)

    # Una fecha oficial cambiada dentro del año prevalece sobre el respaldo.
    moved = dict(next(e for e in current if e["indicator"] == "IGAE"), date=date(2026, 12, 22))
    future.append(moved)
    events, _, _ = cal._build_events(today, offline=True)
    assert [e["date"] for e in events if e["indicator"] == "IGAE" and e["date"].year == 2026] == [moved["date"]]
