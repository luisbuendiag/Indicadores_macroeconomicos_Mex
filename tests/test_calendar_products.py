from datetime import date

import build_calendar as b


def test_trimestral_enoe_no_actualiza_ficha_mensual():
    ev = b._precise_event({'indicator': 'DESOCUP', 'period': 'Tercer trimestre de 2026', 'frequency': 'Mensual'})
    assert ev['frequency'] == 'Trimestral'
    assert not ev['usar_para_frescura']
    assert 'trimestrales' in ev['product']


def test_bcmm_sin_boletin_no_se_confunde_con_nota_mensual():
    ev = b._precise_event({'indicator': 'BCMM', 'comentario': 'No se elabora comunicado de prensa, boletín de indicador ni reporte de resultados.'})
    assert ev['product'] == 'BCMM · Difusión de datos sin boletín'
    assert not ev['usar_para_frescura']


def test_periodos_distintos_mismo_dia_se_preservan():
    cfg = {'inegi': {'indicators': {'DESOCUP': {'acronyms': ['ENOE']}}}}
    entries = [{'program': 'Encuesta (ENOE)', 'date': date(2026, 11, 25), 'period': period}
               for period in ['Tercer trimestre de 2026', 'Octubre de 2026']]
    mapped = b._map_inegi_events(entries, cfg, [])
    assert len(mapped) == 2
    assert len(b._dedup_events(mapped + mapped)) == 2


def test_runner_utc_does_not_publish_tomorrows_enoe_in_mexico(monkeypatch, tmp_path):
    import json
    from datetime import datetime, timezone

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 26, 2, 31, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(b, "datetime", FixedDatetime)
    monkeypatch.setattr(b, "DATA_DIR", tmp_path)
    monkeypatch.setattr(b, "NEW_OUT", tmp_path / "calendario.json")
    monkeypatch.setattr(b, "LEGACY_OUT", tmp_path / "calendario_publicaciones.json")
    (tmp_path / "indicadores.json").write_text(
        '{"indicators":{"DESOCUP":{"last_updated":"2026-11-26"}}}', encoding="utf-8"
    )
    event = {
        "indicator": "DESOCUP", "date": date(2026, 11, 26), "period": "Octubre de 2026",
        "url": "https://www.inegi.org.mx/app/saladeprensa/calendario/",
        "product": "ENOE · Indicadores mensuales de ocupación y empleo", "institution": "INEGI",
    }
    monkeypatch.setattr(b, "_build_events", lambda *args: ([event], [], {}))

    assert b.main(["--offline"]) == 0
    legacy = json.loads(b.LEGACY_OUT.read_text(encoding="utf-8"))
    modern = json.loads(b.NEW_OUT.read_text(encoding="utf-8"))
    assert legacy["as_of"] == modern["as_of"] == "2026-11-25"
    assert [r["estatus"] for r in legacy["items"]] == ["próximo"]
    assert [r["status"] for r in modern["events"]] == ["próximo"]
    assert b.build(as_of=date(2026, 11, 26), offline=True)["items"][0]["estatus"] == "publicado"

    import build_data
    monkeypatch.setattr(build_data.L, "DATA_DIR", tmp_path)
    monkeypatch.setattr(build_data.lib_kpicfg, "get_cfg", lambda *args: {})
    monkeypatch.setattr(build_data.lib_kpicfg, "build_cfg", lambda **_: None)
    monkeypatch.setattr(build_data.lib_metrics, "compute_all_metrics", lambda _: {})
    changes = build_data.apply_freshness_and_meta({"indicators": {}}, {"warnings": []}, offline=True)
    assert "calendario: regenerado con as_of=2026-11-25" in changes
    assert json.loads(b.LEGACY_OUT.read_text(encoding="utf-8"))["items"][0]["estatus"] == "próximo"


def test_same_day_date_is_not_bulletin_confirmation(monkeypatch, tmp_path):
    import json

    today = date(2026, 11, 26)
    official = "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/2026/iooe/IOE2026_11.pdf"
    generic = "https://www.inegi.org.mx/app/saladeprensa/calendario/"
    event = {"indicator": "DESOCUP", "date": today, "period": "Octubre de 2026", "url": generic, "institution": "INEGI"}
    matching = {"boletin_validado": True, "periodo_boletin": "Oct 26",
                "url_boletin_oficial": official, "fecha_publicacion": "26 de noviembre de 2026"}
    monkeypatch.setattr(b, "DATA_DIR", tmp_path)
    monkeypatch.setattr(b, "NEW_OUT", tmp_path / "calendario.json")
    monkeypatch.setattr(b, "LEGACY_OUT", tmp_path / "calendario_publicaciones.json")
    monkeypatch.setattr(b, "_build_events", lambda *args: ([dict(event)], [], {}))

    for fields, confirmed in (
        ({}, False),
        ({"url_boletin_oficial": generic}, False),
        ({"url_boletin_oficial": "https://example.org/same.pdf"}, False),
        ({"periodo_boletin": "Sep 26"}, False),
        ({"periodo_boletin": "4T-26"}, False),
        ({"fecha_publicacion": "2026-11-25", "fecha_publicacion_oficial": "2026-11-26"}, False),
        ({"boletin_validado": False}, False),
        ({"fecha_publicacion": "2026-11-26"}, True),
    ):
        evidence = dict(matching, **fields) if fields else {}
        legacy = b.build(as_of=today, offline=True, indicators={"DESOCUP": evidence})
        modern = json.loads(b.NEW_OUT.read_text(encoding="utf-8"))
        # Mantener el estado operativo que consume frescura; la interfaz usa la prueba separada.
        assert legacy["items"][0]["estatus"] == "publicado"
        assert legacy["items"][0]["publication_confirmed"] is confirmed
        assert modern["events"][0]["publication_confirmed"] is confirmed
        assert bool(modern["recent"]) is confirmed
        assert modern["events"][0].get("publication_evidence_url") == (official if confirmed else None)


def test_pending_and_confirmed_publication_survive_later_build(monkeypatch, tmp_path):
    import json
    due = date(2026, 11, 26)
    old = date(2026, 9, 22)
    pdf = "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/2026/iooe/IOE2026_11.pdf"
    live = dict(indicator="DESOCUP", date=due, period="Octubre de 2026", product="ENOE mensual", institution="INEGI")
    historical = dict(live, date=old, period="Agosto de 2026")
    monkeypatch.setattr(b, "DATA_DIR", tmp_path)
    monkeypatch.setattr(b, "NEW_OUT", tmp_path / "calendario.json")
    monkeypatch.setattr(b, "LEGACY_OUT", tmp_path / "calendario_publicaciones.json")
    monkeypatch.setattr(b, "_build_events", lambda *args: ([dict(live), dict(historical)], [], {}))

    def check(day, ind, confirmed):
        out = b.build(as_of=day, offline=True, indicators=ind)
        modern = json.loads(b.NEW_OUT.read_text())
        row = next(x for x in modern["events"] if x["publication_date"]==due.isoformat())
        legacy = next(x for x in out["items"] if x["fecha_iso"]==due.isoformat())
        assert row["publication_confirmed"] is confirmed
        assert legacy["estatus"] == "publicado" and legacy["publication_confirmed"] is confirmed
        assert any(x["publication_date"]==due.isoformat() for x in modern["recent"]) is confirmed
        assert "publication_confirmed" not in next(x for x in modern["events"] if x["publication_date"]==old.isoformat())
        return row

    check(date(2026,11,27), {}, False)  # La primera corrida puede saltarse el día 26.
    check(date(2026,11,29), {}, False)
    confirmed = {"DESOCUP":{"boletin_validado":True,"periodo_boletin":"Oct 26","url_boletin_oficial":pdf,"fecha_publicacion":"2026-11-29"}}
    assert check(date(2026,11,29),confirmed,True)["publication_evidence_url"]==pdf
    after = check(date(2026,12,1),{},True)
    assert after["publication_evidence_url"]==pdf
    assert after["publication_evidence_date"]=="2026-11-29"
    check(date(2026,11,27), {}, False)


def test_external_official_report_stays_visible_without_claiming_pdf_verification(monkeypatch, tmp_path):
    import json

    due = date(2026, 11, 3)
    official = ("https://www.banxico.org.mx/publicaciones-y-prensa/remesas/"
                "{29952C3D-1F6B-1CF3-9AD6-0DC1B3912796}.pdf")
    events = [
        dict(indicator="REMESAS", date=due, period="Septiembre de 2026",
             product="Remesas", institution="Banco de México", url=official,
             deliverables=[dict(format="pdf", url=official, type="comunicado")]),
        dict(indicator="IED", date=due, period="Tercer trimestre de 2026",
             product="IED", institution="Secretaría de Economía"),
    ]
    monkeypatch.setattr(b, "DATA_DIR", tmp_path)
    monkeypatch.setattr(b, "NEW_OUT", tmp_path / "calendario.json")
    monkeypatch.setattr(b, "LEGACY_OUT", tmp_path / "calendario_publicaciones.json")
    monkeypatch.setattr(b, "_build_events", lambda *args: ([dict(x) for x in events], [], {}))
    # Replicar un falso negativo persistido por la revisión anterior de #31.
    b.NEW_OUT.write_text(json.dumps({"events": [
        {"indicator": e["indicator"], "publication_date": due.isoformat(),
         "reference_period": e["period"], "product": e["product"],
         "institution": e["institution"], "publication_confirmed": False}
        for e in events
    ]}))
    for day in [due, date(2026, 11, 4), date(2026, 11, 9)]:
        legacy = b.build(as_of=day, offline=True, indicators={})
        modern = json.loads(b.NEW_OUT.read_text())
        assert {x["indicator"] for x in modern["recent"]} == {"REMESAS", "IED"}
        for x in modern["events"] + modern["recent"] + legacy["items"]:
            assert x["publication_verification"] == "fuera_de_alcance"
            assert "publication_confirmed" not in x
            assert x.get("status", x.get("estatus")) == "publicado"
        remesas = next(x for x in modern["events"] if x["indicator"] == "REMESAS")
        assert remesas["deliverables"][0]["url"] == official
    assert b._publication_evidence({**events[0], "date": date(2026, 11, 10)},
                                   due, {}, {}) == {}


def test_calendar_keeps_bcmm_data_release_separate_without_borrowing_pdf(monkeypatch, tmp_path):
    import json
    # El calendario oficial del corte registra dos productos para octubre:
    # el oportuno del 27 de noviembre y la difusión sin boletín del 9 de diciembre.
    due = date(2026, 11, 27)
    revision = date(2026, 12, 9)
    pdf = "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/2026/balcom_o/balcom_o2026_11.pdf"
    period = "Octubre de 2026"
    booklet = dict(indicator="BCMM", institution="INEGI", period=period, date=due,
                    product="Balanza Comercial de Mercancías de México", url=pdf)
    data_only = b._precise_event({**booklet, "date": revision,
        "comentario":"No se elabora comunicado de prensa, boletín de indicador ni reporte de resultados.",
        "url":"https://www.inegi.org.mx/app/saladeprensa/calendario/"})
    monkeypatch.setattr(b, "DATA_DIR", tmp_path)
    monkeypatch.setattr(b, "NEW_OUT", tmp_path / "calendario.json")
    monkeypatch.setattr(b, "LEGACY_OUT", tmp_path / "calendario_publicaciones.json")
    monkeypatch.setattr(b, "_build_events", lambda *args: ([dict(booklet), dict(data_only)], [], {}))

    def snapshot(day):
        return {"BCMM": {"boletin_validado":True, "periodo_boletin":"Oct 26",
                         "url_boletin_oficial":pdf, "fecha_publicacion":day.isoformat()}}

    first = b.build(as_of=due, offline=True, indicators=snapshot(due))
    assert first["items"][0]["publication_confirmed"] is True
    assert first["items"][1]["estatus"] == "próximo"
    modern = json.loads(b.NEW_OUT.read_text())
    modern["events"][1].update(publication_confirmed=True, publication_evidence_url=pdf,
                               publication_evidence_date=revision.isoformat())
    b.NEW_OUT.write_text(json.dumps(modern))

    second = b.build(as_of=revision, offline=True, indicators=snapshot(revision))
    modern = json.loads(b.NEW_OUT.read_text())
    for group, stamp in [(second["items"], "fecha_iso"), (modern["events"], "publication_date"),
                         (modern["recent"], "publication_date")]:
        preliminary = next(x for x in group if x[stamp]==due.isoformat())
        revised = next(x for x in group if x[stamp]==revision.isoformat())
        assert preliminary["publication_confirmed"] is True
        assert preliminary["publication_evidence_url"] == pdf
        assert revised.get("status", revised.get("estatus")) == "publicado"
        assert revised.get("product", revised.get("producto")) == "BCMM · Difusión de datos sin boletín"
        assert revised["publication_verification"] == "fuera_de_alcance"
        assert "publication_evidence_url" not in revised and "publication_confirmed" not in revised


def test_calendar_requires_matching_explicit_pdf_and_discards_incompatible_old_proof():
    scheduled = date(2026, 11, 26)
    root = "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/2026/iooe/"
    correct = root + "IOE2026_11.pdf"
    wrong = root + "another_october_product.pdf"
    event = dict(indicator="DESOCUP", institution="INEGI", date=scheduled,
                 period="Octubre de 2026", product="ENOE mensual", url=correct)
    key = b._calendar_identity("DESOCUP", "2026-11-26", "Octubre de 2026", "ENOE mensual", "INEGI")
    prior = {key: {"publication_confirmed":True, "publication_evidence_url":wrong,
                   "publication_evidence_date":scheduled.isoformat()}}
    metadata = {"boletin_validado":True, "periodo_boletin":"Oct 26",
                "fecha_publicacion":scheduled.isoformat()}
    for evidence in [{}, {"DESOCUP":{**metadata, "url_boletin_oficial":wrong}}]:
        result = b._publication_evidence(event, scheduled, evidence, prior)
        assert result == {"publication_confirmed":False}
    result = b._publication_evidence(event, scheduled,
             {"DESOCUP":{**metadata, "url_boletin_oficial":correct}}, prior)
    assert result == {"publication_confirmed":True, "publication_evidence_url":correct,
                      "publication_evidence_date":"2026-11-26"}


def test_archived_release_requires_exact_event_and_intact_pdf(tmp_path):
    import json
    from hashlib import sha256

    folder = tmp_path / "IGAE" / "edicion"
    folder.mkdir(parents=True)
    pdf = b"%PDF-1.7 boletin"
    url = "https://www.inegi.org.mx/contenidos/saladeprensa/boletines/2026/igae/igae2026_10.pdf"
    info = dict(indicator="IGAE", period="Ago 26", ym="2026-08", publication_date="2026-10-23",
                source_url=url, bulletin="640/26", pages=["Boletín 640/26"], source_sha256=sha256(pdf).hexdigest())
    (folder / "revision.json").write_text(json.dumps({"passed": True}))
    (folder / "boletin.pdf").write_bytes(pdf)
    path = folder / "hechos.json"
    path.write_text(json.dumps(info))
    index = b._archive_index(tmp_path)
    ev = dict(indicator="IGAE", institution="INEGI", date=date(2026, 10, 23),
              period="Agosto de 2026", url=url)
    def proof(**override):
        return b._publication_evidence({**ev, **override}, date(2026, 12, 19), {}, {}, index)
    assert proof()["publication_bulletin"] == "640/26"
    for change in (dict(period="Julio de 2026"), dict(indicator="IMAI"), dict(solo_agenda=True),
                   dict(url=url.replace("10.pdf","11.pdf")), dict(date=date(2026, 10, 24)),
                   dict(usar_para_frescura=False)):
        assert not proof(**change).get("publication_confirmed")
    path.write_text(json.dumps(dict(info, bulletin="641/26")))
    assert not b._archive_index(tmp_path)
    path.write_text(json.dumps(info))
    (folder / "boletin.pdf").write_bytes(pdf+b"cambio")
    assert not b._archive_index(tmp_path)
