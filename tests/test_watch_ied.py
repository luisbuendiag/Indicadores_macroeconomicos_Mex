import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import watch_ied as W  # noqa: E402

PAGINA = """
<a href="https://www.gob.mx/cms/uploads/attachment/file/1100605/2026_2T_Flujos_TI_OR_2.xlsx">x</a>
<a href="/cms/uploads/attachment/file/1100604/2026_2T_Flujos_TI_AC_3.xlsx">y</a>
<a href="https://www.gob.mx/cms/uploads/attachment/file/1108474/Autorizacionesinversionneutra__Tercer_trimestre__2026.xls">z</a>
"""


def test_sin_cambios_cuando_la_pagina_trae_el_mismo_corte():
    assert W.revisar(PAGINA, (2026, 2)) is None


def test_avisa_el_corte_nuevo_de_cifras_originales():
    nueva = PAGINA + '<a href="/cms/uploads/attachment/file/1112000/2026_3T_Flujos_TI_OR_1.xlsx">n</a>'
    aviso = W.revisar(nueva, (2026, 2))
    assert aviso == {"corte": "3T-2026", "periodo": "enero-septiembre de 2026",
                     "url": "https://www.gob.mx/cms/uploads/attachment/file/1112000/2026_3T_Flujos_TI_OR_1.xlsx"}


def test_ignora_cifras_actualizadas_y_autorizaciones():
    solo_otros = '<a href="/cms/uploads/attachment/file/1/2026_3T_Flujos_TI_AC_1.xlsx">a</a>'
    with pytest.raises(ValueError):
        W.revisar(solo_otros, (2026, 2))


def test_lee_el_corte_publicado(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/ied_estatal.json").write_text(json.dumps({"periods": [
        {"year": 2026, "quarter": 1}, {"year": 2026, "quarter": 2}]}))
    assert W.corte_publicado(tmp_path) == (2026, 2)
