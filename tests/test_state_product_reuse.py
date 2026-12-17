import json
import shutil

import build_state_products as products


def test_reutiliza_por_formato_y_repara_archivos(tmp_path, monkeypatch):
    for name in ("data/estados.json", "data/source/n039/panel.json",
                 "assets/fonts/NotoSans.ttf",
                 "data/source/notas_machote/_PLANTILLA_MAESTRA.docx"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(products.ROOT / name, target)

    generated = []

    def render(path, *args):
        generated.append(path.name)
        path.write_bytes(path.name.encode())

    monkeypatch.setattr(products, "visual", render)
    monkeypatch.setattr(products, "spreadsheet", render)

    def run():
        generated.clear()
        products.build(tmp_path)
        return sorted(generated)

    def revise(update):
        snapshot = tmp_path / "data/estados.json"
        edition = json.loads(snapshot.read_text())
        entity = next(e for e in edition["entidades"] if e["clave"] == "21")
        update(entity["ind"])
        snapshot.write_text(json.dumps(edition))

    assert len(run()) == 96
    assert run() == []
    revise(lambda ind: ind["INPC"].update(sha256_csv="otra-descarga"))
    assert run() == []
    revise(lambda ind: ind["INPC"].update(nivel_indice=148.224))
    assert run() == ["ficha_21.xlsx"]
    revise(lambda ind: ind["REMESAS"]["serie"][0].__setitem__(1, 995))
    assert run() == ["ficha_21.xlsx"]
    revise(lambda ind: ind["REMESAS"].update(valor=995))
    assert run() == ["ficha_21.pdf", "ficha_21.xlsx"]
    revise(lambda ind: ind["IED"].update(valor=995))
    assert run() == ["ficha_21.pdf", "ficha_21.png", "ficha_21.xlsx"]
    (tmp_path / "downloads/estados/ficha_21.png").write_bytes(b"corrupto")
    (tmp_path / "downloads/estados/ficha_01.xlsx").unlink()
    assert run() == ["ficha_01.xlsx", "ficha_21.png"]
    assert run() == []
