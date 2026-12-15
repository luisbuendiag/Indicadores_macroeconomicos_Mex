from calendar_ics import calendar_bytes


def test_subscription():
    event = dict(indicator="PIB", product="Economía, México; " * 9,
                 reference_period="3T", publication_date="2026-12-15")
    def build(*events):
        return calendar_bytes(dict(as_of="2026-12-15", events=events))
    first = build(event)
    moved = dict(event, publication_date="2027-01-01")
    second = build(event, moved)
    assert second == build(moved)
    assert first.split(b"UID:")[1].split(b"DTSTAMP")[0] == second.split(b"UID:")[1].split(b"DTSTAMP")[0]
    assert second.count(b"BEGIN:VEVENT") == 1
    assert b"DTSTART;VALUE=DATE:20270101" in second
    assert b"DTEND;VALUE=DATE:20270102" in second
    assert max(map(len, second.split(b"\r\n"))) <= 75
    assert r"Economía\, México\;" in second.decode().replace("\r\n ", "")
    assert not build(dict(event, publication_date=None), dict(event, publication_date="2025-01-01"))
    assert build(event, dict(event, reference_period="4T")).count(b"BEGIN:VEVENT") == 2
