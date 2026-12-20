import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import build_data
from sources import banxico_policy

PDF = ("https://www.banxico.org.mx/publicaciones-y-prensa/anuncios-de-las-decisiones-de-politica-monetaria/"
       "{{43236252-D06E-5231-27E8-{num:012d}}}.pdf")
GENERIC = "https://www.banxico.org.mx/mercados/tasas-de-referencia.html"
SEP = "2026-09-24"
NOV = "2026-11-05"
NOV_EFFECTIVE = "2026-11-06"
DEC = "2026-12-17"
DEC_EFFECTIVE = "2026-12-18"
TITLE = "El objetivo para la Tasa de Interés Interbancaria a 1 día "
OBS = [{"period": day, "values": [rate]} for day, rate in (
    ("2026-09-23", 6.5), (SEP, 6.5), ("2026-11-04", 6.5), (NOV, 6.5),
    (NOV_EFFECTIVE, 6.25), ("2026-12-16", 6.25), (DEC, 6.25), (DEC_EFFECTIVE, 6.0))]
OLD_EVENTS = [
    {"indicator": "TASA", "publication_date": SEP, "publication_confirmed": True, "status": "publicado",
     "program": TITLE + "se mantiene sin cambio en 6.50 por ciento", "url": PDF.format(num=1)},
    {"indicator": "TASA", "publication_date": NOV, "publication_confirmed": True, "status": "publicado",
     "program": TITLE + "disminuye en 25 puntos base", "url": PDF.format(num=2)},
]
NEW_EVENT = {"indicator": "TASA", "publication_date": DEC, "publication_confirmed": True, "status": "publicado",
             "program": TITLE + "disminuye en 25 puntos base", "url": PDF.format(num=3)}


def payload(obs=OBS):
    ind = {"observations": obs, "policy_decisions": banxico_policy.build_decisions(OBS, OLD_EVENTS)}
    return {"indicators": {"TASA": ind}}, ind


def refresh(data, rows):
    with patch.object(banxico_policy, "_load_calendar", return_value={"events": rows}):
        build_data.compute_tasa_metrics(data)


def test_same_entry_point_preserves_every_missing_verified_row():
    data, ind = payload()
    history = deepcopy(ind["policy_decisions"])
    for rows in ([OLD_EVENTS[1]], [OLD_EVENTS[0]], [], [0, {}, {"indicator": "INPC"}], None):
        refresh(data, rows)
        assert ind["policy_decisions"] == history
        assert (ind["ultima_decision"], ind["vigente_desde"], ind["tasa_vigente"]) == (NOV, NOV_EFFECTIVE, 6.25)


def test_valid_new_announcement_appends_once_even_if_old_months_missing():
    data, ind = payload()
    for _ in range(2):
        refresh(data, [NEW_EVENT, NEW_EVENT])
    assert [row["announcement_date"] for row in ind["policy_decisions"]] == [SEP, NOV, DEC]
    assert (ind["ultima_decision"], ind["vigente_desde"], ind["tasa_vigente"]) == (DEC, DEC_EFFECTIVE, 6.0)
    assert ind["url_boletin_oficial"] == NEW_EVENT["url"]


def test_never_retain_or_append_a_generic_unconfirmed_or_not_yet_effective_result():
    data, ind = payload(OBS[:-1])
    bogus = dict(ind["policy_decisions"][-1], announcement_date=DEC, effective_date=DEC, comunicado_url=GENERIC)
    ind["policy_decisions"].append(bogus)
    refresh(data, [dict(NEW_EVENT, url=GENERIC), NEW_EVENT, dict(NEW_EVENT, status="por_confirmar")])
    assert [row["announcement_date"] for row in ind["policy_decisions"]] == [SEP, NOV]
    refresh(data, [dict(NEW_EVENT, publication_confirmed=False)])
    assert ind["ultima_decision"] == NOV


def test_clean_generic_legacy_fields_when_no_confirmed_history_exists():
    data, ind = payload()
    ind["policy_decisions"] = [dict(ind["policy_decisions"][0], comunicado_url=GENERIC)]
    ind.update(ultima_decision=DEC, tasa_vigente=6.25, url_boletin_oficial=GENERIC)
    refresh(data, [])
    assert ind["policy_decisions"] == []
    assert "ultima_decision" not in ind and "tasa_vigente" not in ind


def test_disagreeing_official_candidates_for_one_date_never_win():
    data, ind = payload()
    history = deepcopy(ind["policy_decisions"])
    refresh(data, [NEW_EVENT, dict(NEW_EVENT, url=PDF.format(num=4))])
    assert ind["policy_decisions"] == history
    refresh(data, [dict(NEW_EVENT, publication_confirmed=False)])
    assert ind["policy_decisions"] == history


def test_certified_document_date_can_be_corrected_without_duplicate():
    data, ind = payload()
    fix = dict(OLD_EVENTS[0], publication_date="2026-09-25")
    refresh(data, [dict(fix, publication_confirmed=False)])
    assert [row["announcement_date"] for row in ind["policy_decisions"]] == [SEP, NOV]
    refresh(data, [fix])
    assert [row["announcement_date"] for row in ind["policy_decisions"]] == ["2026-09-25", NOV]
    assert ind["ultima_decision"] == NOV and ind["tasa_vigente"] == 6.25


def test_date_correction_cannot_move_latest_back_or_collide_with_another_meeting():
    data, ind = payload()
    refresh(data, [dict(OLD_EVENTS[-1], publication_date="2026-11-04")])
    assert [row["announcement_date"] for row in ind["policy_decisions"]] == [SEP, NOV]
    refresh(data, [dict(OLD_EVENTS[-1], publication_date=SEP)])
    assert [row["announcement_date"] for row in ind["policy_decisions"]] == [SEP, NOV]


def test_value_is_corrected_only_with_direct_communication_and_matching_sie():
    # La serie revisada sostiene 6.0 desde el día posterior al anuncio de noviembre.
    adjusted = [dict(row, values=[6.0]) if row["period"] >= NOV_EFFECTIVE else row for row in OBS]
    data, ind = payload(adjusted)
    correction = dict(OLD_EVENTS[1], program=TITLE + "disminuye en 50 puntos base")
    refresh(data, [dict(correction, publication_confirmed=False)])
    assert ind["tasa_vigente"] == 6.25
    refresh(data, [dict(correction, program=TITLE + "disminuye")])
    assert ind["tasa_vigente"] == 6.25
    refresh(data, [correction])
    assert (ind["tasa_vigente"], ind["ultima_decision"], ind["vigente_desde"]) == (6.0, NOV, NOV_EFFECTIVE)
    assert ind["policy_decisions"][-1]["change_bp"] == -50


def test_incompatible_correction_does_not_rewrite_following_verified_meeting():
    data, ind = payload()
    refresh(data, [NEW_EVENT])
    history = deepcopy(ind["policy_decisions"])
    ind["observations"] = [dict(row, values=[6.0]) if NOV_EFFECTIVE <= row["period"] < DEC_EFFECTIVE else row for row in OBS]
    refresh(data, [dict(OLD_EVENTS[1], program=TITLE + "disminuye en 50 puntos base")])
    assert ind["policy_decisions"] == history


def test_corrupt_calendar_uses_only_readable_fallback(tmp_path):
    corrupt, fallback = (tmp_path / name for name in ("calendar.json", "backup.json"))
    corrupt.write_text("not a json")
    fallback.write_text(json.dumps({"events": OLD_EVENTS}))
    with patch.object(banxico_policy, "CAL_FILES", [corrupt, fallback]):
        assert banxico_policy._load_calendar() == {"events": OLD_EVENTS}
    fallback.unlink()
    with patch.object(banxico_policy, "CAL_FILES", [corrupt, fallback]):
        assert banxico_policy._load_calendar() == {}


def test_no_change_reported_at_different_target_is_not_used_to_replace_history():
    data, ind = payload()
    row = dict(OLD_EVENTS[0], url=PDF.format(num=5),
               program=TITLE + "se mantiene sin cambio en 6.75 por ciento")
    refresh(data, [row])
    assert ind["policy_decisions"][0]["comunicado_url"] == OLD_EVENTS[0]["url"]
    assert ind["policy_decisions"][0]["new_rate"] == 6.5


def test_decision_uses_current_calendar_and_survives_outage(tmp_path):
    """El calendario heredado no confirma el comunicado real del 17-dic."""
    from datetime import date
    from sources import calendar_banxico
    import build_calendar

    today = date(2026, 12, 17)
    pdf = ("https://www.banxico.org.mx/publicaciones-y-prensa/"
           "anuncios-de-las-decisiones-de-politica-monetaria/"
           "{14AC4FB4-390E-3B0C-BA3D-C035E78959FF}.pdf")
    resource = {"referenceDate": "17/12/2026", "url": pdf,
                "title": TITLE + "(tasa objetivo) se mantiene sin cambio en 6.25 por ciento"}
    data, ind = payload(OBS[:-1])
    current = tmp_path / "calendario.json"
    legacy = tmp_path / "calendario_publicaciones.json"
    current.write_text(json.dumps({"events": OLD_EVENTS}), encoding="utf-8")
    with (patch.object(build_calendar, "DATA_DIR", tmp_path),
          patch.object(build_calendar, "NEW_OUT", current),
          patch.object(build_calendar, "LEGACY_OUT", legacy),
          patch.object(banxico_policy, "CAL_FILES", [current, legacy]),
          patch.object(build_calendar, "_build_events") as fetch):
        for confirmed, expected in [(False, 2), (True, 3), (True, 3), (None, 3)]:
            raw = calendar_banxico._normalize_tasa(resource, published_resource=confirmed)
            rows = build_calendar._map_banxico_events([raw], build_calendar._load_map())
            fetch.return_value = (rows if confirmed is not None else [], [], {})
            cal, changes = build_data._calendar_and_tasa(data, today, offline=True)
            assert "items" in cal and changes
            assert len(ind["policy_decisions"]) == expected
            assert ind["vigente_desde"] == NOV_EFFECTIVE
            assert ind["tasa_vigente"] == 6.25
            if expected == 3:
                assert ind["ultima_decision"] == DEC
                assert ind["url_boletin_oficial"] == pdf
                assert ind["policy_decisions"][-1]["change_bp"] == 0
        assert fetch.call_count == 4


def test_rebuild_respects_confirmations_after_first_verified_announcement():
    legacy = dict(OLD_EVENTS[0], publication_confirmed=False)
    for confirmed, expected in [(False, [SEP, NOV]), (True, [SEP, NOV, DEC])]:
        events = banxico_policy._tasa_events([legacy, OLD_EVENTS[1], dict(NEW_EVENT, publication_confirmed=confirmed)])
        fresh = banxico_policy.build_decisions(OBS, events)
        result = banxico_policy.reconcile_decisions([], fresh, events)
        assert [row["announcement_date"] for row in result] == expected


def test_legacy_calendar_only_false_flags_still_rebuilds_from_direct_pdfs():
    events = [dict(e, publication_confirmed=False) for e in OLD_EVENTS]
    fresh = banxico_policy.build_decisions(OBS, events)
    result = banxico_policy.reconcile_decisions([], fresh, events)
    assert [row["announcement_date"] for row in result] == [SEP, NOV]


def test_target_after_cut_or_hike_must_match_sie():
    for verb, rate in [("disminuye", 6.0), ("aumenta", 6.5)]:
        obs = OBS[:-1] + [{"period": DEC_EFFECTIVE, "values": [rate]}]
        event = dict(NEW_EVENT, program=TITLE + verb + " en 25 puntos base a 6.75 por ciento")
        assert not banxico_policy.build_decisions(obs, [event])
        event["program"] = TITLE + verb + f" en 25 puntos base a {rate:.2f}%"
        assert banxico_policy.build_decisions(obs, [event])[0]["new_rate"] == rate


def test_unknown_title_warns_without_guessing(caplog):
    for verb in ("reduce", "eleva"):
        event = dict(NEW_EVENT, program=TITLE + verb + " en 25 puntos base")
        assert not banxico_policy.build_decisions(OBS, [event])
        assert DEC in caplog.text and verb in caplog.text
