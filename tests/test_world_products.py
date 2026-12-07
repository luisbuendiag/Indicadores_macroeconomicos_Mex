import pytest

from build_world_products import format_mdd


@pytest.mark.parametrize(("thousands", "label"), [
    (12_350, "12.4"), (-12_350, "-12.4"), (12_349, "12.3"), (1_250_000, "1,250.0")
])
def test_world_labels_round_once_from_source_units(thousands, label):
    assert format_mdd(thousands) == label


def test_world_totals_keep_unknown_side_and_zero_separate():
    from world_partner import totals, change
    series = {"2026-01": {"X": 0, "M": 51}, "2026-02": {"X": 2, "M": None}}
    assert totals(series, ["2026-01"]) == (0, 51, 51, -51)
    assert totals(series, sorted(series)) == (2, None, None, None)
    assert change(0, 51) == -1
    assert change(10, 0) is None


def test_ied_origin_confidential_and_negative_are_not_ranked():
    from world_partner import investment_model
    origin = {"previo": {"mdd": 1}, "reciente": {"total": {"mdd": None, "estado": "confidencial"}}, "anual": {}}
    source = {"original": {"corte": "2026-T3", "previo": "2025-T3", "origenes_positivos": 10,
                           "total_mexico": {"mdd": 100}},
              "revisada": {"corte": "2026-T2"}, "paises": {"AND": origin}}
    assert investment_model(source, "XYZ") is None
    for value, state in ((None, "confidencial"), (-0.125, "publicado")):
        origin["reciente"]["total"] = {"mdd": value, "estado": state}
        model = investment_model(source, "AND")
        assert model["growth"] is model["share"] is model["rank"] is None
        assert model["cells"]["total"]["mdd"] == value
