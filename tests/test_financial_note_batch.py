import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

import build_financial_notes as notes


@pytest.fixture
def batch(tmp_path, monkeypatch):
    source = json.loads((notes.ROOT / "data/indicadores.json").read_bytes())["indicators"]
    keys = ("TIPOCAMBIO", "REMESAS")
    data = tmp_path / "data/indicadores.json"
    state = tmp_path / "data/notas/financieras.json"
    state.parent.mkdir(parents=True)
    data.write_text(json.dumps({"indicators": {k: source[k] for k in keys}}))
    state.write_text(json.dumps({"TASA": {"period": "conservar"}}))
    config = tmp_path / "config/notas_automaticas.json"
    config.parent.mkdir()
    monkeypatch.setattr(notes, "_emission_date", lambda: "2026-12-31")
    approve(tmp_path, 2026, b"plantilla de ensayo")
    docs = []
    for key in keys:
        dest = tmp_path / f"downloads/indicadores/{key}/nota/{key}_nota.docx"
        dest.parent.mkdir(parents=True)
        dest.write_bytes(key.encode())
        docs.append(dest)
    monkeypatch.setenv("NOTES_WORK_DIR", str(tmp_path / "trabajo"))
    monkeypatch.setattr(notes, "build", lambda f, _, path: path.write_bytes(("nueva " + f["key"]).encode()))
    return keys, data, state, docs


def test_late_render_failure_and_retry(tmp_path, batch):
    keys, data, state, docs = batch
    before = {p: p.read_bytes() for p in (data, state, *docs)}
    with patch.object(notes.W, "render", side_effect=[(None,[1]), ValueError("PDF inválido")]):
        with pytest.raises(ValueError, match="PDF inválido"):
            notes.run(tmp_path, keys)
    assert all(path.read_bytes() == value for path, value in before.items())
    with patch.object(notes.W, "render", return_value=(None,[1])):
        notes.run(tmp_path, keys)
    final = json.loads(state.read_bytes())
    assert final["TASA"] == {"period": "conservar"}
    indicators = json.loads(data.read_bytes())["indicators"]
    for key, path in zip(keys, docs):
        assert final[key]["docx_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert indicators[key]["nota"]["path"] == str(path.relative_to(tmp_path))
        assert indicators[key]["nota"]["available"]


def test_snapshot_write_failure_restores_notes_and_state(tmp_path, batch):
    keys, data, state, docs = batch
    docs[-1].unlink()
    before = {p: p.read_bytes() for p in (data, state, docs[0])}
    write = notes.A.write_json
    def fail_on_data(path, obj):
        if path == data:
            raise OSError("disco ocupado")
        write(path, obj)
    with patch.object(notes.W, "render", return_value=(None,[1])), patch.object(notes.A, "write_json", side_effect=fail_on_data):
        with pytest.raises(OSError):
            notes.run(tmp_path, keys)
    assert all(path.read_bytes() == value for path, value in before.items())
    assert not docs[-1].exists()


def test_newer_snapshot_wins_during_render(tmp_path, batch):
    keys, data, state, docs = batch
    before = {p: p.read_bytes() for p in [state, *docs]}
    newer = data.read_bytes() + b"\n"
    def render(*args):
        data.write_bytes(newer)
        return None, [1]
    with patch.object(notes.W, "render", side_effect=render):
        with pytest.raises(ValueError, match="edición institucional cambió"):
            notes.run(tmp_path, keys)
    assert data.read_bytes() == newer
    assert all(path.read_bytes() == value for path, value in before.items())


def test_selective_preview_checks_visible_inputs_and_integrity(tmp_path, batch):
    keys, data, state, docs = batch
    (tmp_path / "plantilla.docx").write_bytes(b"plantilla de ensayo")
    with patch.object(notes.W, "render", return_value=(None, [1])) as render:
        notes.preview(tmp_path, keys)
        assert render.call_count == 2
        before = {p: p.read_bytes() for p in (*docs, data, state)}
        notes.preview(tmp_path, keys)
        assert render.call_count == 2
        assert all(p.read_bytes() == value for p, value in before.items())
        snapshot = json.loads(data.read_bytes())
        fix = snapshot["indicators"]["TIPOCAMBIO"]["observations"]
        fix[0]["values"][0] += 0.1
        data.write_text(json.dumps(snapshot))
        notes.preview(tmp_path, keys)
        assert render.call_count == 2
        fix[-50]["values"][0] += 0.1
        data.write_text(json.dumps(snapshot))
        notes.preview(tmp_path, keys)
        assert render.call_count == 3
        assert json.loads(state.read_bytes())["REMESAS"] == json.loads(before[state])["REMESAS"]
        rem = snapshot["indicators"]["REMESAS"]
        rem["observations"][-1]["values"][2] += 1
        data.write_text(json.dumps(snapshot))
        notes.preview(tmp_path, keys)
        assert render.call_count == 4
        for damage in (lambda: docs[0].unlink(), lambda: docs[0].write_bytes(b"archivo incompleto")):
            damage()
            notes.preview(tmp_path, keys)
        assert render.call_count == 6
        approve(tmp_path, 2026, b"otra edicion")
        notes.preview(tmp_path, keys)
        assert render.call_count == 8


def test_selective_preview_rejects_project_and_linked_outputs(tmp_path):
    with pytest.raises(ValueError, match="copia separada"):
        notes.preview(notes.ROOT)
    (tmp_path / "data").symlink_to(notes.ROOT / "data", target_is_directory=True)
    with pytest.raises(ValueError, match="pertenecer"):
        notes.preview(tmp_path)


def test_production_selection_seeds_legacy_repairs_and_reverts(tmp_path, batch):
    keys, _, state, docs = batch
    approve(tmp_path, 2026, b"plantilla")
    with patch.object(notes.W, "render", return_value=(None, [1])) as render:
        notes.run(tmp_path, keys)
        assert not any("input_sha256" in r for r in json.loads(state.read_bytes()).values())
        notes.run_selective(tmp_path, keys)
        assert render.call_count == 4
        notes.run_selective(tmp_path, keys)
        assert render.call_count == 4
        docs[0].unlink()
        notes.run_selective(tmp_path, keys)
        assert render.call_count == 5
        notes.run(tmp_path, keys)
        assert render.call_count == 7
        assert docs[0].exists()
        assert all("input_sha256" not in json.loads(state.read_bytes())[k] for k in keys)


def approve(root, year, content):
    (root / "plantilla.docx").write_bytes(content)
    (root / "config/notas_automaticas.json").write_text(json.dumps({
        "template": "plantilla.docx", "template_year": year,
        "template_sha256": hashlib.sha256(content).hexdigest(),
    }))


@pytest.mark.parametrize("runner", [notes.run, notes.run_selective])
@pytest.mark.parametrize("reason", ["year", "tampered", "missing"])
def test_expired_template_keeps_series_and_documents(tmp_path, batch, monkeypatch, runner, reason):
    from build_update_health import build
    keys, data, state, docs = batch
    with patch.object(notes.W, "render", return_value=(None, [1])) as render:
        runner(tmp_path, keys)
        old = {p:p.read_bytes() for p in (*docs, state)}
        # Revisión dentro del mismo periodo. No basta comparar la fecha.
        payload = json.loads(data.read_bytes())
        rem = payload["indicators"]["REMESAS"]
        rem["observations"][-1]["values"][2] += 1
        data.write_text(json.dumps(payload))
        if reason == "year":
            monkeypatch.setattr(notes, "_emission_date", lambda: "2027-01-01")
        elif reason == "tampered":
            (tmp_path / "plantilla.docx").write_bytes(b"cambio sin validar")
        else:
            (tmp_path / "plantilla.docx").unlink()
        runner(tmp_path, keys)
        assert render.call_count == 2
        assert all(path.read_bytes() == content for path, content in old.items())
        current = json.loads(data.read_bytes())["indicators"]
        assert current["TIPOCAMBIO"]["nota_disponible"]
        assert current["REMESAS"]["observations"] == rem["observations"]
        assert not current["REMESAS"]["nota_disponible"]
        assert current["REMESAS"]["url_nota_individual"] is None
        assert current["REMESAS"]["nota"]["status"] == "pendiente"
        assert build(tmp_path)["pending_notes"] == ["REMESAS"]
        approve(tmp_path, int(notes._emission_date()[:4]), b"nueva plantilla validada")
        runner(tmp_path, keys)
        assert render.call_count == 4
        assert build(tmp_path)["pending_notes"] == []
        assert json.loads(data.read_bytes())["indicators"]["REMESAS"]["nota_disponible"]


def test_template_change_during_render_keeps_batch(tmp_path, batch):
    keys, data, state, docs = batch
    old = {p:p.read_bytes() for p in (data,state,*docs)}
    def change(*args):
        (tmp_path / "plantilla.docx").write_bytes(b"reemplazo durante el lote")
        return None, [1]
    with patch.object(notes.W, "render", side_effect=change):
        with pytest.raises(ValueError, match="membrete"):
            notes.run(tmp_path, keys)
    assert all(path.read_bytes() == content for path, content in old.items())
