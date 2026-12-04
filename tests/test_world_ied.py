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
