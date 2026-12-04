import pytest

from build_world_products import format_mdd


@pytest.mark.parametrize(("thousands", "label"), [
    (12_350, "12.4"), (-12_350, "-12.4"), (12_349, "12.3"), (1_250_000, "1,250.0")
])
def test_world_labels_round_once_from_source_units(thousands, label):
    assert format_mdd(thousands) == label
