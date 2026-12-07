import hashlib
import json
from pathlib import Path

import pytest

from refresh_world_ied import cell, refresh


def test_ied_reserva_y_sin_dato():
    assert cell("C") == {"mdd": None, "estado": "confidencial"}
    assert cell(None) == {"mdd": None, "estado": "sin_dato"}
    assert cell(0) == {"mdd": 0, "estado": "publicado"}
    assert cell(-3.25) == {"mdd": -3.25, "estado": "publicado"}


@pytest.mark.parametrize("situacion", ["repeticion", "rezago", "fuente", "huella"])
def test_ied_conserva_edicion_anterior(tmp_path, situacion):
    sample = Path(__file__).resolve().parents[1] / "data/mundial_ied.json"
    destino = tmp_path / "mundial_ied.json"
    publicado = sample.read_bytes()
    destino.write_bytes(publicado)
    nuevo = json.loads(publicado)
    meta = nuevo["original"]
    if situacion == "rezago":
        meta["corte"] = "2000-T1"
    elif situacion == "fuente":
        meta["url"] = "https://example.org/cuadro.xlsx"
    elif situacion == "huella":
        meta["sha256"] = hashlib.sha256(b"otro cuadro").hexdigest()
    llamadas = []

    def descargar(url):
        llamadas.append(url)
        return json.dumps(nuevo).encode() if len(llamadas) == 1 else b"fallo"

    if situacion == "repeticion":
        assert refresh(destino, fetch=descargar) is False
    else:
        with pytest.raises(ValueError):
            refresh(destino, fetch=descargar)
    assert len(llamadas) == (2 if situacion == "huella" else 1)
    assert destino.read_bytes() == publicado


def test_precision_en_dolares_y_estados():
    from refresh_world_ied import _r
    assert _r(cell(0.00046791)) == cell(0.000468)
    assert _r(cell(-0.0000011)) == cell(-0.000001)
    assert _r(cell(0.000468), 3) == cell(0)
    for value in (0, "C", None):
        assert _r(cell(value)) == cell(value)


def test_indice_anterior_exige_reconstruccion_exacta(tmp_path, monkeypatch):
    import refresh_world_ied as rnie
    original = json.loads(rnie.SALIDA.read_bytes())
    for key in ("original", "revisada"):
        original[key]["sha256"] = hashlib.sha256(b"cuadro").hexdigest()
    def build(*args, digits=6):
        return dict(original, prueba=rnie._r(cell(0.000468), digits))
    monkeypatch.setattr(rnie, "read", lambda *args: {})
    monkeypatch.setattr(rnie, "construir", build)
    index = build(digits=3)
    def fetch(url):
        return json.dumps(index).encode() if "macromexico.com" in url else b"cuadro"
    output = tmp_path / "ied.json"
    assert refresh(output, fetch=fetch)
    assert json.loads(output.read_bytes()) == build()
    assert not refresh(output, fetch=fetch)
    index["prueba"]["mdd"] = 0.000469
    with pytest.raises(ValueError, match="difieren"):
        refresh(output, fetch=fetch)
    assert json.loads(output.read_bytes()) == build()
