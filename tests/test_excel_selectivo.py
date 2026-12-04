import copy
import json
import zipfile
from unittest.mock import patch

import openpyxl
import pytest

import build_excel as excel


def sample():
    keys = ("REMESAS", "TIPOCAMBIO")
    source = json.loads((excel.ROOT / "data/indicadores.json").read_bytes())["indicators"]
    indicators = {key: source[key] for key in keys}
    for ind in indicators.values():
        ind["observations"] = ind["observations"][-20:]
    return {"order": list(keys), "indicators": indicators}


def content(path):
    with zipfile.ZipFile(path) as book:
        return {name: book.read(name) for name in book.namelist() if name != "docProps/core.xml"}


def test_preview_reuses_repairs_and_rebuilds_only_dependent_books(tmp_path):
    payload = sample()
    dest = tmp_path / "candidate"
    full = tmp_path / "reference"
    baseline = excel.generate_selective_preview(payload, dest)
    with patch.object(excel, "build_workbook", wraps=excel.build_workbook) as build:
        again = excel.generate_selective_preview(payload, dest)
        assert again == baseline
        build.assert_not_called()
        fix = dest / "indicadores/TIPOCAMBIO/TIPOCAMBIO_datos.xlsx"
        for damage in (lambda: fix.unlink(), lambda: fix.write_bytes(b"interrumpido")):
            damage()
            excel.generate_selective_preview(payload, dest)
            assert build.call_count == 1
            assert build.call_args.args[0][0]["key"] == "TIPOCAMBIO"
            build.reset_mock()
        revised = copy.deepcopy(payload)
        revised["indicators"]["REMESAS"]["observations"][-1]["values"][0] += 1
        excel.generate_selective_preview(revised, dest)
        assert build.call_count == 2
        assert build.call_args_list[0].args[0][0]["key"] == "REMESAS"
        assert build.call_args_list[1].kwargs["general"]
    excel.generate(revised, full)
    for book in dest.rglob("*.xlsx"):
        assert content(book) == content(full / book.relative_to(dest))


def test_visible_date_link_order_and_coverage(tmp_path):
    payload = sample()
    dest = tmp_path / "preview"
    initial = excel.generate_selective_preview(payload, dest)
    rem = payload["indicators"]["REMESAS"]
    rem["nota_causa"] = "Revisión editorial"
    assert excel.generate_selective_preview(payload, dest) == initial
    rem["fecha_consulta"] = "2026-12-04"
    rem["fuente"]["link"] = "https://www.banxico.org.mx/"
    report = excel.generate_selective_preview(payload, dest)
    assert report["REMESAS"]["workbook_signature"] != initial["REMESAS"]["workbook_signature"]
    assert report["TIPOCAMBIO"] == initial["TIPOCAMBIO"]
    with (dest / "indicadores/REMESAS/REMESAS_datos.xlsx").open("rb") as stream:
        wb = openpyxl.load_workbook(stream)
        assert "2026-12-04" in wb.active["A4"].value
        assert wb.active["A3"].hyperlink.target == rem["fuente"]["link"]
        wb.close()
    payload["order"].reverse()
    reordered = excel.generate_selective_preview(payload, dest)
    assert reordered["REMESAS"] == report["REMESAS"]
    assert reordered["general"]["workbook_signature"] != report["general"]["workbook_signature"]
    before = {p: p.read_bytes() for p in dest.rglob("*.xlsx")}
    rem["observations"].pop(0)
    with pytest.raises(ValueError, match="acortó la historia"):
        excel.generate_selective_preview(payload, dest)
    assert {p: p.read_bytes() for p in before} == before
    assert json.loads((dest / "estado_excel.json").read_bytes()) == reordered


def test_selective_preview_rejects_published_tree():
    with pytest.raises(ValueError, match="directorio separado"):
        excel.generate_selective_preview(sample(), excel.OUT_DIR)


def test_preview_catches_loss_of_an_entire_series(tmp_path):
    payload = sample()
    initial = excel.generate_selective_preview(payload, tmp_path)
    for row in payload["indicators"]["REMESAS"]["observations"]:
        row["values"][1] = None
    with pytest.raises(ValueError, match="desapareció una serie completa"):
        excel.generate_selective_preview(payload, tmp_path)
    assert json.loads((tmp_path / "estado_excel.json").read_bytes()) == initial


@pytest.mark.parametrize("failed_name", [excel.OUT_XLSX.name, "estado_excel.json"])
def test_preview_replacement_failure_restores_edition_and_retries(tmp_path, monkeypatch, failed_name):
    payload = sample()
    initial = excel.generate_selective_preview(payload, tmp_path)
    books = list(tmp_path.rglob("*.xlsx"))
    manifest = tmp_path / "estado_excel.json"
    expected = {p: p.read_bytes() for p in [*books, manifest]}
    missing = next(p for p in books if p.name == "TIPOCAMBIO_datos.xlsx")
    missing.unlink()
    expected.pop(missing)
    payload["indicators"]["REMESAS"]["observations"][-1]["values"][0] += 1
    replace = excel.os.replace

    def fail(source, target):
        if target.name == failed_name:
            raise OSError("Fallo de reemplazo controlado")
        return replace(source, target)

    with monkeypatch.context() as scoped:
        scoped.setattr(excel.os, "replace", fail)
        with pytest.raises(OSError, match="controlado"):
            excel.generate_selective_preview(payload, tmp_path)
    assert {p: p.read_bytes() for p in expected} == expected
    assert not missing.exists()
    assert {p for p in tmp_path.rglob("*") if p.is_file()} == set(expected) | {tmp_path / ".excel.lock"}
    after = excel.generate_selective_preview(payload, tmp_path)
    assert after == json.loads(manifest.read_bytes())
    assert after["REMESAS"]["workbook_signature"] != initial["REMESAS"]["workbook_signature"]
    assert missing.is_file()


def test_preview_rejects_missing_indicator_and_retains_master(tmp_path):
    payload = sample()
    excel.generate_selective_preview(payload, tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    payload["order"].remove("REMESAS")
    del payload["indicators"]["REMESAS"]
    with pytest.raises(ValueError, match="Faltan indicadores.*REMESAS"):
        excel.generate_selective_preview(payload, tmp_path)
    assert {p: p.read_bytes() for p in before} == before


def test_public_selective_migrates_legacy_and_rolls_back_paths(tmp_path, monkeypatch):
    payload = sample()
    data_dir = tmp_path / "data"
    downloads = tmp_path / "downloads"
    data_dir.mkdir()
    (data_dir / "excel").mkdir()
    datafile = data_dir / "indicadores.json"
    statefile = data_dir / "excel/estado.json"
    monkeypatch.setattr(excel, "ROOT", tmp_path)
    monkeypatch.setattr(excel, "OUT_DIR", downloads)
    monkeypatch.setattr(excel.L, "DATA_DIR", data_dir)
    monkeypatch.setattr(excel.L, "DATA_FILE", datafile)
    for ind in payload["indicators"].values():
        ind.pop("url_excel_individual", None)
    datafile.write_text(json.dumps(payload))
    statefile.write_text(json.dumps(excel.generate(payload, downloads)))
    excel.main(["--selectiva"])
    seeded = json.loads(statefile.read_bytes())
    assert all(item.get("workbook_signature") for item in seeded.values())
    assert not (downloads / "estado_excel.json").exists()
    with patch.object(excel, "build_workbook", wraps=excel.build_workbook) as build:
        excel.main(["--selectiva"])
        build.assert_not_called()
    payload["indicators"]["REMESAS"]["observations"][-1]["values"][0] += 1
    datafile.write_text(json.dumps(payload))
    previous = {path: path.read_bytes() for path in (*downloads.rglob("*.xlsx"), statefile, datafile)}
    replace = excel.os.replace

    def fail_snapshot(source, target):
        if target == datafile:
            raise OSError("fallo final del índice")
        return replace(source, target)

    with monkeypatch.context() as scoped:
        scoped.setattr(excel.os, "replace", fail_snapshot)
        with pytest.raises(OSError, match="fallo final"):
            excel.main(["--selectiva"])
    assert all(p.read_bytes() == b for p, b in previous.items())
    excel.main(["--selectiva"])
    assert json.loads(statefile.read_bytes())["REMESAS"]["sha256"] != seeded["REMESAS"]["sha256"]
    assert json.loads(datafile.read_bytes())["indicators"]["REMESAS"]["xlsx_disponible"]
