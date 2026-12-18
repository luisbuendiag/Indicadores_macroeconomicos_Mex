"""El IOAE de octubre aparece como estimación en noviembre y revisado en diciembre."""
from sources import inegi_bulletin as source


def fetch(monkeypatch, issues):
    class Archive:
        def records(self):
            return {str(month): {"published": (2021, month, 18), "text": "", "parsed": data}
                    for month, data in issues.items()}
    monkeypatch.setattr(source, "_available_issues", lambda *a, **k: [
        (2021, m, str(m)) for m in sorted(issues, reverse=True)])
    return {item["target_column"]: item["api_total"]
            for item in source._fetch_kind("IOAE", 2020, archive=Archive())}


def test_primera_estimacion_sin_mezclar_intervalos(monkeypatch):
    oct_original = dict(ym="2021-10", value=.019)
    oct_revised = dict(ym="2021-10", value=.012)
    nov = dict(ym="2021-11", value=.012)
    original = {"igae_anual": [oct_original]}
    later = {"igae_anual": [oct_revised, nov],
             "igae_anual_lower": [dict(ym="2021-10", value=.001), dict(ym="2021-11", value=-.006)]}
    both = fetch(monkeypatch, {11: original, 12: later})
    assert both[0] == [oct_original, nov]
    assert [r["ym"] for r in both[1]] == ["2021-11"]


def test_sin_boletin_original_no_sobrescribir_octubre(monkeypatch):
    nov = dict(ym="2021-11", value=.012)
    partial = fetch(monkeypatch, {12: {"igae_anual": [dict(ym="2021-10", value=.012), nov]}})
    assert partial[0] == [nov]
