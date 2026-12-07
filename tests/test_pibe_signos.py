import pytest

from build_estados_pibe import _variacion


@pytest.mark.parametrize("partes, esperado", [
    (["-", "15.1"], -15.1), (["−", "0.2"], -0.2), (["–", "7.1"], -7.1),
    (["-2.6"], -2.6), (["−3.6"], -3.6), (["0.0"], 0), (["3.0"], 3),
])
def test_primera_tasa_pibe(partes, esperado):
    fila = [{"text": x} for x in ["Entidad", "475", "403", *partes, "10", "9", "-", "8.0"]]
    assert _variacion(fila, 2 + len(partes)) == esperado


def test_signo_ambiguo_no_se_publica():
    with pytest.raises(ValueError, match="duplicado"):
        _variacion([{"text": "-"}, {"text": "-0.2"}], 1)
