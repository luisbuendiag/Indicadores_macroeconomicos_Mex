"""Reproduce los dos conectores con su caché real y un transporte HTTPS en memoria."""
import io
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def test_http_piloto():
    # El audit hook de Python dura todo el proceso. Aislarlo del resto de pytest.
    subprocess.run([sys.executable, __file__], check=True)


def replay():
    sys.path.insert(0, str(ROOT / "scripts"))
    from qa.contar_consultas import install_counter
    from shared_pibt import without_pibt
    from sources import banxico, inegi

    config = json.loads((ROOT / "config/series.json").read_text(encoding="utf-8"))
    counts = install_counter(config)

    class Offline(urllib.request.HTTPSHandler):
        def https_open(self, request):
            if request.host == "www.banxico.org.mx":
                data = {"bmx": {"series": [{"datos": [{"fecha": "01/10/2026", "dato": "15.2"}]}]}}
            elif request.host == "www.inegi.org.mx":
                observations = [{"TIME_PERIOD": f"{year}/0{q}", "OBS_VALUE": "100"}
                                for year in range(2018, 2027) for q in range(1, 5)]
                data = {"Series": [{"FREQ": "4", "OBSERVATIONS": observations}]}
            else:
                raise AssertionError("Destino inesperado")
            response = urllib.response.addinfourl(io.BytesIO(json.dumps(data).encode()), {}, request.full_url, 200)
            response.msg = "OK"
            return response

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), Offline())
    with patch.object(urllib.request, "_opener", opener), patch.dict(os.environ, INEGI_TOKEN="QA", BANXICO_TOKEN="QA"):
        def run(cfg):
            counts.clear()
            assert inegi.fetch(cfg).ok
            assert banxico.fetch(cfg).ok
            return counts.copy()

        direct = run(config)
        shared = run(without_pibt(config))
    assert direct["INEGI.PIBT_exclusiva"] > 0
    assert not shared["INEGI.PIBT_exclusiva"]
    assert direct - shared == {"INEGI.PIBT_exclusiva": direct["INEGI.PIBT_exclusiva"]}
    assert not shared - direct
    assert direct["Banxico.TIPOCAMBIO"] == direct["Banxico.REMESAS"] == 1
    print("Directo", dict(direct), "Con captura PIBT", dict(shared))


if __name__ == "__main__":
    replay()
