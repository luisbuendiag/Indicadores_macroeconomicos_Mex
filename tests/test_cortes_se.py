"""Regresiones de edición, cobertura y consulta institucional."""
import json
from email.message import Message
from io import BytesIO
from types import SimpleNamespace

import pytest


def test_reservas_sin_semana_anterior():
    from lib_metrics import _reservas_metrics
    ind = {"observations": [{"period": p, "values": [v]} for p, v in
           [("2026-12-24", 100), ("2026-12-31", 105), ("2027-01-15", 107)]]}
    metric = _reservas_metrics(ind, {})
    assert metric["kpi"]["varMag"] is None
    assert metric["kpi"]["acumBasePeriod"] == "2026-12-31"
    assert metric["kpi"]["acumMag"] == 2
    assert not any("respecto a la semana previa" in b for b in metric["resumen"])


def test_inpp_folio_de_la_fuente(monkeypatch):
    from sources import inegi_inpp as p
    monkeypatch.setenv("INEGI_TOKEN", "test")
    row = {"api_meta": {"ultima_observacion": "Nov 26"}}
    result = SimpleNamespace(ok=True, data={"INPP":[row]})
    monkeypatch.setattr(p.inegi, "fetch", lambda *a, **kw: result)
    monkeypatch.setattr(p, "_discover_bulletin", lambda period: dict(
        url="https://www.inegi.org.mx/boletin.pdf", numero_boletin="789/26",
        periodo_boletin=period, tipo_documento="Boletín", fecha_publicacion="9 de diciembre de 2026",
        producto_boletin="INPP"))
    assert p.fetch().data["INPP"][-1]["numero_boletin"] == "789/26"


@pytest.mark.parametrize("status,mime,ok", [(404,"application/octet-stream",False),
    (200,"text/html",False),(200,"application/octet-stream",True)])
def test_ied_solo_cabecera(monkeypatch,tmp_path,status,mime,ok):
    import watch_ied as w
    url = "/cms/uploads/attachment/file/1234/2026_4T_Flujos_TI_OR_1.xlsx"
    out = tmp_path/"output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setattr(w,"corte_publicado",lambda:(2026,3))
    def open_url(req,timeout):
        if req.full_url == w.PAGE:
            return BytesIO(f'<a href="{url}">SE</a>'.encode())
        assert req.get_method() == "HEAD"
        response = BytesIO()
        response.status = status
        response.headers = Message()
        response.headers["Content-Type"] = mime
        response.geturl = lambda:req.full_url
        return response
    monkeypatch.setattr(w.urllib.request,"urlopen",open_url)
    monkeypatch.setattr(w.urllib.request,"build_opener",lambda handler:SimpleNamespace(open=open_url))
    if ok:
        assert w.main() == 0 and "corte=4T-2026" in out.read_text()
    else:
        with pytest.raises(ValueError):
            w.main()
        assert not out.exists()


def test_directorio_retiros_y_faltantes(tmp_path,monkeypatch):
    import consulta_se as c
    monkeypatch.setattr(c, "card", lambda row,period,dest:dest.write_bytes(b"tarjeta"))
    def save(name,obj):
        path=tmp_path/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(obj))
    save("data/indicadores.json", {"indicators":{}})
    save("data/estados.json",dict(indicadores=[dict(clave="ITAEE",periodo="1T",medida="anual",fuente="INEGI")],
        entidades=[dict(clave="07",nombre="Chiapas",ind={})]))
    save("downloads/mundial/edicion.json",dict(periodo="2026-10",archivos={"USA/tarjeta.png":"a","CAN/tarjeta.png":"b"}))
    rows=[dict(iso=k,nombre=k,X=0,M=2) for k in ("USA","CAN")]
    world=dict(inicio="2025-11",fin="2026-10",socios=rows)
    def render():
        save("downloads/mundial/mapa.json",world)
        c.build(tmp_path)
    render()
    folder=tmp_path/"consulta"
    assert (folder/"socio/USA/tarjeta.png").exists()
    assert "Sin dato" in (folder/"estado/07/index.html").read_text()
    world["fin"]="2026-11"
    with pytest.raises(ValueError):
        render()
    assert (folder/"socio/USA/index.html").exists()
    world["fin"]="2026-10"
    rows.pop()
    rows[0]["M"]=None
    render()
    assert not (folder/"socio").exists()
    assert "socio/" not in (folder/"index.html").read_text()
