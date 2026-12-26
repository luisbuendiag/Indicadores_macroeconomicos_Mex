"""La fecha de difusión y el cierre de la semana de Banxico pueden pertenecer a años distintos."""
from datetime import date, datetime

import build_calendar as cal
from calendar_ics import calendar_bytes
from lib_freshness import _expected_reserves
from sources import calendar_banxico as bx


def event(pub, title="Estado de cuenta del Banco de México", link=""):
    row = bx._normalize_reservas(dict(referenceDate=pub, title=title, linkText=link))
    return dict(row, product="Estado de cuenta del Banco de México")


def confirm(row, day, week, code="SF43707"):
    ind = {"fuente": {"serie": code}, "observations": [{"period": week, "values": [101.5]}]}
    cal._confirm_reserves([row], {"RESERVAS": ind}, day)
    return cal._to_new_event(row, day)


def test_calendar_does_not_supply_a_holiday_balance():
    day = date(2027, 1, 5)
    for pub, expected, suggested in [
        ("29/12/2026", "2026-12-29", "2026-12-25"),
        ("05/01/2027", "2027-01-05", "2027-01-01"),
    ]:
        row = event(pub)
        new = confirm(row, day, suggested)
        legacy = cal._to_legacy_item(row, day)
        assert new["publication_date"] == legacy["fecha_iso"] == expected
        assert new["reference_period"] == legacy["periodo_referencia"] == "Semana por confirmar"
        assert new["status"] == legacy["estatus"] == "por_confirmar"
        assert not new["publication_confirmed"]


def test_confirm_explicit_cutoff_only_against_the_same_week_in_sf43707():
    day = date(2021, 1, 5)
    title = "Estado de cuenta del Banco de México de la semana al 31 de diciembre y del mes de diciembre de 2020"
    row = event("05/01/2021", link=title)
    assert row["period"] == "31 de diciembre de 2020"
    assert not confirm(row, day, "2021-01-01")["publication_confirmed"]
    assert not confirm(row, day, "2020-12-31", "otra")["publication_confirmed"]
    assert not confirm(row, date(2021, 1, 4), "2020-12-31")["publication_confirmed"]
    assert confirm(row, day, "2020-12-31")["publication_confirmed"]
    assert event("05/01/2027", "Semana al 8 de enero de 2027")["period"] == "Semana por confirmar"


def test_calendar_preserves_distinct_reserve_events_and_weekly_uid():
    day = date(2027, 1, 5)
    rows = [event("29/12/2026"), event("05/01/2027"), event("12/01/2027")]
    verified = event("05/01/2027", "Estado de cuenta del Banco de México al 31 de diciembre de 2026")
    assert cal._dedup_events([rows[1], verified]) == [verified]
    assert cal._dedup_events([verified, rows[1]]) == [verified]
    assert confirm(verified, day, "2026-12-31")["publication_confirmed"]

    def read(events):
        payload = dict(as_of=day.isoformat(), events=[cal._to_new_event(e, day) for e in events])
        return calendar_bytes(payload).decode().replace("\r\n ", "")

    pending = read(rows)
    active = read([rows[0], verified, rows[2]])
    assert pending.count("STATUS:TENTATIVE") == 3
    assert pending.count("SUMMARY:RESERVAS · Semana por confirmar") == 3
    assert active.count("STATUS:CONFIRMED") == 1
    assert "SUMMARY:RESERVAS · 31 de diciembre de 2026" in active
    assert "1 de enero de 2027" not in active
    for prefix in ("UID:", "DTSTART;"):
        assert [s for s in pending.splitlines() if s.startswith(prefix)] == [
            s for s in active.splitlines() if s.startswith(prefix)]


def test_agenda_without_cutoff_does_not_require_a_january_balance():
    now = datetime(2027, 1, 5, 15)
    day = now.date()
    earlier = event("29/12/2026", "Estado de cuenta al 24 de diciembre de 2026")
    confirm(earlier, day, "2026-12-24")
    items = [cal._to_legacy_item(e, day) for e in [earlier, event("05/01/2027")]]
    assert _expected_reserves(items, day, now, "Semanal")[0] == "2026-12"
    assert _expected_reserves(items[1:], day, now, "Semanal") == (None, None)
