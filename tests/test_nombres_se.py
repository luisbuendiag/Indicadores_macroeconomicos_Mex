import shutil
import json
import zipfile
from pathlib import Path

import pytest

from nombres_se import build, period, version


@pytest.mark.parametrize("value,expected", [
    ("3T-26 P", "2026-T3"), ("Nov 26", "2026-11"), ("Semana al 11 Dic 26", "2026-12-11"),
    ("2026-12-17", "2026-12-17"), ("varios", ""), (None, ""),
])
def test_period(value, expected):
    assert period(value) == expected


def test_version(tmp_path):
    doc = tmp_path / "nota.docx"
    def save(stamp, body):
        with zipfile.ZipFile(doc, "w") as z:
            z.writestr("docProps/core.xml", f"<core><modified>{stamp}</modified></core>")
            z.writestr("word/document.xml", body)
        return version(doc)
    assert save("uno", "contenido") == save("dos", "contenido")
    assert save("dos", "contenido") != save("dos", "revisión")


def test_aliases(tmp_path):
    root = Path(__file__).resolve().parents[1]

    for folder in ("data", "downloads"):
        shutil.copytree(root / folder, tmp_path / folder)
    catalog = build(tmp_path)
    assert len(catalog) == len(set(catalog.values())) > 500
    assert len([key for key in catalog if key.startswith("downloads/estados/")]) == 96
    for key, name in catalog.items():
        assert name.startswith("SE_") and Path(name).suffix == Path(key).suffix
        assert (tmp_path / key).read_bytes() == (tmp_path / "downloads/SE" / name).read_bytes()
    assert catalog == json.loads((tmp_path / "downloads/SE/catalogo.json").read_text())
