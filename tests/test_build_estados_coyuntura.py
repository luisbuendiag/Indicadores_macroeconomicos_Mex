import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_estados_coyuntura import build_edition, observation, rows  # noqa: E402

CATALOG = json.loads((ROOT / "config/estados.json").read_text(encoding="utf-8"))


def test_state_names_do_not_match_the_end_of_other_state_names():
    catalog = {"entidades": CATALOG["entidades"]}
    table = "\n".join(["Total 500"] + [f"{e['nombre_oficial']} {int(e['clave'])}"
                                             for e in catalog["entidades"]])
    values = rows(table, catalog, r"(\d+)", national="Total")
    assert values["09"] == (9,)
    assert values["15"] == (15,)


def test_imss_uses_verifiable_baseline_if_source_is_blocked():
    def unavailable(_url, **_kwargs):
        return b"<html>Unavailable</html>"

    edition = build_edition("IMSS", CATALOG, datetime(2026, 11, 24, tzinfo=timezone.utc),
                            fetch=unavailable)
    assert edition["indicadores"][0]["periodo"] == "2026-09"
    puebla = next(e["ind"]["IMSS"] for e in edition["entidades"] if e["clave"] == "21")
    assert (puebla["valor"], puebla["var"], puebla["cambio"], puebla["lugar"]) == (662046, 0.6, 4053, 12)


def test_enoe_til1_uses_informal_employment_not_informal_sector():
    puebla = (3111161, 57052, 61.2, 1.8, 8.4, 4.9, 62.0, 6.4, 45.7, 70.3, 35.6)
    national = (60040094, 1636604, 59.1, 2.7, 9.3, 5.5, 66.0, 6.9, 37.7, 55.1, 30.2)
    assert observation("ENOE", puebla, national)["tasas"]["Informalidad laboral (TIL1)"] == [70.3, 55.1]


def _etef_table(trimestre, *, mixed=False, invalid=False):
    amounts = [1000.0 + int(e["clave"]) for e in CATALOG["entidades"]]
    total = sum(amounts)
    lines = [f"Exportaciones totales por entidad federativa. {trimestre} trimestre de 2026.",
             f"Exportaciones totales {total:,.1f}".replace(",", " ") + " 41.2 100.0"]
    for index, (e, amount) in enumerate(zip(CATALOG["entidades"], amounts)):
        token = f"{amount:,.1f}"
        if not mixed or index % 2:
            token = token.replace(",", " ")
        if invalid and index == 0:
            token = "1,00.1"
        lines.append(f"{e['nombre_oficial']} {token} -10.1 {100 * amount / total:.1f}")
    return "\n".join(lines)


def test_etef_mixed_thousands_separators_preserve_values_and_rates():
    from unittest.mock import patch
    from build_estados_coyuntura import extract_etef
    with patch("build_estados_coyuntura.table", return_value=_etef_table("tercer", mixed=True)):
        period, values = extract_etef(b"%PDF", CATALOG)
    assert period == "3T-2026"
    assert len(values) == 33
    assert values["00"][0] == 32528.0
    assert values["01"] == (1001.0, -10.1, 3.1)
    assert values["03"] == (1003.0, -10.1, 3.1)
    assert sum(v[0] for k, v in values.items() if k != "00") == values["00"][0]


def test_etef_previous_space_grouping_is_unchanged():
    from unittest.mock import patch
    from build_estados_coyuntura import extract_etef
    with patch("build_estados_coyuntura.table", return_value=_etef_table("segundo")):
        period, values = extract_etef(b"%PDF", CATALOG)
    assert period == "2T-2026"
    assert len(values) == 33 and values["32"][0] == 1032.0


def test_etef_invalid_grouping_retains_previous_complete_edition(capsys):
    from unittest.mock import patch
    now = datetime(2026, 12, 28, tzinfo=timezone.utc)
    def fetch(url, **_kwargs):
        return b"%PDF-dec" if url.endswith("_12.pdf") else b"%PDF-sep"
    def read(pdf, _selector):
        return (_etef_table("tercer", mixed=True, invalid=True) if pdf == b"%PDF-dec"
                else _etef_table("segundo"))
    with patch("build_estados_coyuntura.table", side_effect=read):
        previous = build_edition("ETEF", CATALOG, datetime(2026, 9, 30, tzinfo=timezone.utc),
                                 fetch=fetch)
        edition = build_edition("ETEF", CATALOG, now, previous, fetch=fetch)
    assert edition["indicadores"][0]["periodo"] == "2T-2026"
    warning = capsys.readouterr().out
    assert "AVISO ETEF" in warning and "_12.pdf" in warning and "Aguascalientes" in warning
    assert edition["nacional"] == previous["nacional"]
    assert [e["ind"] for e in edition["entidades"]] == [e["ind"] for e in previous["entidades"]]
    assert edition["indicadores"][0]["url_fuente"].endswith("_09.pdf")


def test_etef_preserves_vintages_and_explains_rates():
    from unittest.mock import patch
    now = datetime(2026, 12, 28, tzinfo=timezone.utc)
    def fetch(url, **_kwargs):
        if url.endswith("_12.pdf"):
            return b"%PDF-dec"
        if url.endswith("_09.pdf"):
            return b"%PDF-sep"
        raise OSError("No data for other period in test")
    def read(pdf, _selector):
        return _etef_table("tercer" if pdf == b"%PDF-dec" else "segundo", mixed=True)
    with patch("build_estados_coyuntura.table", side_effect=read):
        previous = build_edition("ETEF", CATALOG, datetime(2026, 9, 30, tzinfo=timezone.utc), fetch=fetch)
        edition = build_edition("ETEF", CATALOG, now, previous, fetch=fetch)
    assert "edición publicada" in edition["indicadores"][0]["aviso"]
    assert "base comparable" in edition["indicadores"][0]["aviso"]
    assert dict(edition["nacional"]["ETEF"]["serie"])["2T-2026"] == previous["nacional"]["ETEF"]["valor"]
    assert edition["nacional"]["ETEF"]["var"] == 41.2
    assert edition["indicadores"][0]["fuentes_serie"]["2T-2026"].endswith("_09.pdf")
    assert edition["indicadores"][0]["fuentes_serie"]["3T-2026"].endswith("_12.pdf")


def test_etef_no_warning_for_a_missing_pdf_and_no_rollback(capsys):
    from unittest.mock import patch
    now = datetime(2026, 12, 30, tzinfo=timezone.utc)
    def fetch(url, **_kwargs):
        if url.endswith("_12.pdf"):
            raise OSError("404")
        return b"%PDF-sep"
    with patch("build_estados_coyuntura.table", return_value=_etef_table("segundo")):
        previous = build_edition("ETEF", CATALOG, now, fetch=fetch)
    assert not capsys.readouterr().out
    with patch("build_estados_coyuntura.table", return_value=_etef_table("primer")):
        assert build_edition("ETEF", CATALOG, now, previous, fetch=fetch) is previous
    log = capsys.readouterr().out
    assert "se conserva 2T-2026" in log and "1T-2026" in log and "_12.pdf" not in log


def test_etef_damaged_pdf_falls_back_to_published_snapshot(tmp_path, capsys):
    from unittest.mock import patch
    from refresh_estados import optional_edition
    now = datetime(2026, 12, 30, tzinfo=timezone.utc)
    def fetch(url, **_kwargs):
        return b"%PDF-broken"
    with patch("build_estados_coyuntura.table", return_value=_etef_table("segundo")):
        previous = build_edition("ETEF", CATALOG, now, fetch=fetch)
    (tmp_path / "estados.json").write_text(json.dumps(previous), encoding="utf-8")
    edition = optional_edition("ETEF", lambda: build_edition("ETEF", CATALOG, now, previous,
                                                            fetch=fetch), tmp_path)
    assert edition["nacional"] == json.loads(json.dumps(previous["nacional"]))
    log = capsys.readouterr().out
    assert "AVISO ETEF" in log and "_12.pdf" in log and "se conserva" in log
    assert "_09.pdf" in log and "_06.pdf" not in log


@pytest.mark.parametrize("key,month,period,row", [
    ("ETEF", 3, "3T-2026", (100, 1.2, 3.1)),
    ("ENOE", 2, "3T-2026", (990, 10, 62, 1, 0, 0, 0, 0, 0, 54, 0)),
    ("IMSS", 1, "2026-11", (100, 99, 98, 1, 1, 2, 2)),
])
def test_truncated_bulletin_tries_the_next_official_source(key, month, period, row, monkeypatch, capsys):
    from build_estados_coyuntura import EXTRACTORS

    read = EXTRACTORS[key]
    requests = []
    now = datetime(2027, month, 1, tzinfo=timezone.utc)

    def fetch(url, **kwargs):
        requests.append(url)
        return b"%PDF-1.4\n%" if len(requests) == 1 else b"%PDF-fixture"

    def extract(pdf, catalog):
        if pdf != b"%PDF-fixture":
            return read(pdf, catalog)  # lector real ante un documento truncado
        return period, {f"{i:02d}": row for i in range(33)}

    monkeypatch.setitem(EXTRACTORS, key, extract)
    # Una edición previa limita el intento a dos candidatos.
    before = "2026-10" if key == "IMSS" else "2T-2026"
    prior = {"indicadores": [{"periodo": before}], "nacional": {key: {}}, "entidades": []}
    current = build_edition(key, CATALOG, now, prior, fetch=fetch)
    assert len(requests) == 2 and requests[0] != requests[1]
    assert current["indicadores"][0]["url_fuente"] == requests[1]
    assert current["indicadores"][0]["periodo"] == period
    assert len(current["entidades"]) == 32
    log = capsys.readouterr().out
    assert f"AVISO {key}" in log and requests[0] in log and "no se pudo leer" in log
    assert "no se confirmó" not in log

    # Si la segunda fuente coincide con el periodo vigente, describirlo sin impedir revisiones.
    requests.clear()
    repeat = build_edition(key, CATALOG, now, current, fetch=fetch)
    assert repeat == current
    log = capsys.readouterr().out
    assert period in log and "no se confirmó" in log


def test_extractor_bug_is_not_treated_as_an_unreadable_bulletin(monkeypatch):
    from build_estados_coyuntura import EXTRACTORS

    def fail(pdf, catalog):
        raise TypeError("defecto del extractor")

    monkeypatch.setitem(EXTRACTORS, "ETEF", fail)
    with pytest.raises(TypeError, match="defecto del extractor"):
        build_edition("ETEF", CATALOG, datetime(2026, 12, 28, tzinfo=timezone.utc),
                      fetch=lambda *_a, **_kw: b"%PDF-fixture")
