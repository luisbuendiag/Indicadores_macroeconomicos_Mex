import json
import zipfile
from pathlib import Path
import pytest
import notas_pdf_se
from ied_nacional_se import comparar
from nota_gira_se import generar, ROOT


def test_homologos():
    def row(y, q, total):
        return dict(year=y, quarter=q, total=total, components={
            "Nuevas inversiones":total, "Reinversión de utilidades":0, "Cuentas entre compañías":0})
    data = dict(variant="originalmente_publicadas", periods=[row(2025,3,100),row(2026,2,47),row(2026,3,109)])
    ind = dict(last_observation="3T-26", metrics={"kpi":{"ultimoRaw":109}})
    assert "+9.00%" in comparar(data, ind)
    assert comparar(data, {**ind,"last_observation":"2T-26"}) is None
    data["periods"].pop(0)
    assert comparar(data, ind) is None
    data["periods"][0]["total"] += 1
    with pytest.raises(ValueError):
        comparar(data, ind)


def test_gira_fuera_del_sitio():
    with pytest.raises(ValueError):
        generar("21", ROOT/"downloads")


def test_historial_reversion(tmp_path, monkeypatch):
    path = "downloads/indicadores/PIB/nota/PIB_nota.docx"
    word = tmp_path/path
    word.parent.mkdir(parents=True)
    folder = tmp_path/"data"
    folder.mkdir()
    note = dict(available=True,status="vigente",periodo="3T-26",path=path)
    payload = dict(indicators={"PIB":dict(nota=note, url_nota_individual=path)})
    calls = []

    def convert(args, **kwargs):
        calls.append(args[-1])
        (Path(args[-2])/"PIB_nota.pdf").write_bytes(word.read_bytes())

    monkeypatch.setattr(notas_pdf_se.subprocess, "run", convert)
    monkeypatch.setattr(notas_pdf_se, "valid_pdf", lambda path: True)
    for i, content in enumerate("AABA"):
        with zipfile.ZipFile(word,"w") as z:
            z.writestr("word/document.xml",content)
        payload["meta"] = {"generated_at":str(i)}
        (folder/"indicadores.json").write_text(json.dumps(payload))
        notas_pdf_se.build(tmp_path)
    catalog = json.loads((folder/"notas_se.json").read_bytes())
    a, b, c = catalog["ediciones"]
    assert len(calls) == 2
    assert a["pdf"] == c["pdf"] == catalog["vigentes"]["PIB"] != b["pdf"]
