import json
from openpyxl import load_workbook
import pytest

from build_world_workbook import generate
from world_partner import country_book


@pytest.mark.parametrize("start,expected,absent", [
    (1999, "comprador", "destino"), (2001, "comprador hasta 2001 y país de destino", None),
    (2002, "destino", "comprador"),
])
def test_atribucion_en_ambos_libros(tmp_path, start, expected, absent):
    series = {f"{year}-{month:02}": {"X": 0, "M": 2000}
              for year in (start, start+1) for month in range(1, 13)}
    data = {"fuente": {"X": "Banxico CE86", "M": "Banxico CE85"}, "unidad": "miles de USD",
            "total_mexico": series, "periodo_ultimo": max(series), "residuales": {},
            "diferencia_redondeo": {month: {"X": 0, "M": 0} for month in series},
            "paises": {"JPN": {"nombre": "Japón", "mensual": series}}}
    src, cat = tmp_path / "snapshot.json", tmp_path / "catalog.json"
    src.write_text(json.dumps({"comercio": data, "edicion": "prueba"}))
    cat.write_text(json.dumps({"JPN": {"tipo": "socio", "nombre": "Japón"}}))
    generate(src, cat, tmp_path / "general.xlsx")
    country_book(tmp_path / "socio.xlsx", "JPN", data, {"JPN": 1}, [], {}, None, None)
    for path, sheet in [("general.xlsx", "Metodología"), ("socio.xlsx", "Notas y fuentes")]:
        wb = load_workbook(tmp_path / path, read_only=True)
        notes = " ".join(str(v) for row in wb[sheet].values for v in row)
        assert expected in notes and "origen" in notes and "CE86" in notes and "CE85" in notes
        assert not absent or absent not in notes
        if path == "socio.xlsx":
            assert wb["Mensual"]["B5"].value == 0 and wb["Mensual"]["C5"].value == 2
        else:
            assert wb["Socios"]["F2"].value == 0 and wb["Socios"]["G2"].value == 2000
        wb.close()
