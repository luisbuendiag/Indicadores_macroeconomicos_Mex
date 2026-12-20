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


def test_ical_estado_se_actualiza_sin_crear_otro_uid():
    from calendar_ics import calendar_bytes
    event = dict(indicator="TASA", product="Decisión", publication_date="2026-12-17",
                 reference_period="Diciembre de 2026", publication_confirmed=False)
    data = {"as_of":"2026-12-18", "events":[event]}
    pending = calendar_bytes(data).decode()
    event["publication_confirmed"] = True
    final = calendar_bytes(data).decode()
    assert "STATUS:TENTATIVE" in pending and "STATUS:CONFIRMED" in final
    assert pending.replace("TENTATIVE","CONFIRMED") == final
    event["solo_agenda"] = True
    assert calendar_bytes(data).decode() == pending


def test_ical_enlace_oficial_solo_en_edicion_confirmada():
    url = "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/2026/imoam/imoam2026_11.pdf"
    event = dict(indicator="IMOAM", product="Actividad", reference_period="Oct 26",
                 publication_date="2026-11-26", publication_evidence_url=url)
    def read(**changes):
        data = {"as_of":"2026-12-19", "events":[{**event, **changes}]}
        return calendar_bytes(data).decode().replace("\r\n ", "")
    assert "URL:" + url in read(publication_confirmed=True)
    assert "#calendario" in read()
    assert "#calendario" in read(publication_confirmed=True, solo_agenda=True)
    assert "#calendario" in read(publication_confirmed=True, publication_evidence_url=url+"?otro")
    rate = "https://www.banxico.org.mx/publicaciones-y-prensa/anuncios-de-las-decisiones-de-politica-monetaria/{14AC4FB4-390E-3B0C-BA3D-C035E78959FF}.pdf"
    assert "%7B14AC4FB4" in read(indicator="TASA", publication_confirmed=True, url=rate)
