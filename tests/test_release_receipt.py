import json
import pytest
from release_receipt import REQUIRED, build, verify


@pytest.fixture
def edition(tmp_path):
    for name in REQUIRED:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text("{}")
    (tmp_path / "data/indicadores.json").write_text(json.dumps({
        "meta": {"generated_at": "2026-12-15T19:23:09+00:00"}}))
    (tmp_path / "data/update_health.json").write_text(json.dumps({
        "run_url": "https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/actions/runs/123"}))
    return tmp_path


def test_cambio_de_edicion_y_alteracion(edition):
    receipt = build(edition)
    verify(edition, receipt)
    (edition / "index.html").write_text("otra portada")
    with pytest.raises(ValueError):
        verify(edition, receipt)
    (edition / "index.html").write_text("{}")
    path = edition / "data/update_health.json"
    path.write_text(path.read_text().replace("123", "124"))
    with pytest.raises(ValueError):
        verify(edition, receipt)


def test_excluye_origenes_y_rechaza_enlaces(edition):
    first = build(edition)
    (edition / "data/source").mkdir()
    (edition / "data/source/interno.json").write_text("{}")
    assert build(edition) == first
    (edition / "data/manifest.json").symlink_to("source/interno.json")
    with pytest.raises(ValueError):
        build(edition)


def test_no_refrenda_un_archivo_estatal_distinto(edition):
    path = edition / "downloads/estados/ficha_01.xlsx"
    path.parent.mkdir()
    path.write_bytes(b"edicion distinta")
    (edition / "data/estados.json").write_text(json.dumps({"descargas": {"01": {
        "xlsx": "downloads/estados/ficha_01.xlsx", "sha256": {"xlsx": "0"*64}}}}))
    with pytest.raises(ValueError, match="descarga estatal"):
        build(edition)
