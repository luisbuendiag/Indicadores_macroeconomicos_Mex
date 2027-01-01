"""Regresiones de la fase de notas institucionales.

Regla maestra: el botón NOTA siempre descarga un Word .docx real
(application/vnd.openxmlformats-officedocument.wordprocessingml.document);
nunca PDF, HTML, enlace a boletín ni preview.

Arquitectura bajo prueba:

- data/source/notas_machote/ — machotes permanentes por indicador +
  _PLANTILLA_MAESTRA.docx. El pipeline jamás los sobrescribe.
- downloads/indicadores/{KEY}/nota/{KEY}_nota.docx — nota vigente descargable.
- config/notas_map.json — mapa indicador -> machote + metadatos.
- indicadores.json — ind['nota'] + nota_disponible/url_nota_individual.
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import lib_notas  # noqa: E402

PAYLOAD = json.loads((ROOT / "data" / "indicadores.json").read_text(encoding="utf-8"))
MAP = json.loads((ROOT / "config" / "notas_map.json").read_text(encoding="utf-8"))

# Las 15 notas institucionales existentes (llave interna del dashboard).
CON_NOTA = [
    "PIB", "PIBSEC", "SIC", "IOAE", "IGAE", "IMAI", "IMOAM", "EMIM", "EMOE",
    "DESOCUP", "INPC", "INPP", "CONSUMO", "IMFBCF", "BCMM",
]
# Las cinco notas financieras se generan desde la edición de datos, sin machote individual.
FINANCIERAS = ["IED", "TIPOCAMBIO", "TASA", "RESERVAS", "REMESAS"]

MACHOTE_DIR = ROOT / "data" / "source" / "notas_machote"
MIN_DOCX_BYTES = 20_000  # una nota institucional con gráficas pesa > 20 KB


def _docx_ok(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            return "word/document.xml" in z.namelist()
    except (zipfile.BadZipFile, OSError):
        return False


def test_mapa_cubre_exactamente_las_15_notas():
    notas = MAP.get("notas", {})
    assert sorted(notas.keys()) == sorted(CON_NOTA), (
        f"notas_map no coincide con las 15 notas: {sorted(notas.keys())}"
    )
    for k in FINANCIERAS:
        assert k not in notas, f"{k} no usa un machote individual"


@pytest.mark.parametrize("key", CON_NOTA)
def test_nota_vigente_existe_y_es_docx_real(key):
    ind = PAYLOAD["indicators"][key]
    nota = ind.get("nota") or {}
    assert nota.get("available") is True
    assert nota.get("format") == "docx"
    if nota.get("automatic"):
        assert key in {"IMOAM", "IMAI", "IGAE", "EMIM", "EMOE", "CONSUMO", "IMFBCF", "INPC", "INPP", "PIB", "PIBSEC", "SIC", "IOAE", "DESOCUP", "BCMM"}, "Indicador sin generador automático"
        import lib_notes_state
        pub = lib_notes_state.load_state().get(key, {}).get("published", {})
        assert pub and pub["fingerprint"] == nota.get("fingerprint")
        assert pub["docx_sha256"] == lib_notes_state.digest(ROOT / nota["path"])
    else:
        assert nota.get("automatic") is False
    assert nota.get("periodo"), f"{key}: la nota no declara periodo"
    assert ind.get("nota_disponible") is True
    rel = nota.get("path") or ind.get("url_nota_individual")
    assert rel, f"{key}: sin ruta de descarga"
    assert rel == f"downloads/indicadores/{key}/nota/{key}_nota.docx", rel
    assert ind.get("url_nota_individual") == rel
    path = ROOT / rel
    assert path.exists(), f"Falta la nota vigente de {key}: {rel}"
    assert path.suffix == ".docx"
    assert path.stat().st_size > MIN_DOCX_BYTES
    # Es un ZIP Office real, no un PDF renombrado ni un HTML.
    head = path.read_bytes()[:4]
    assert head[:2] == b"PK", f"{key}: el archivo no es un ZIP/Office"
    assert head != b"%PDF", f"{key}: la nota es un PDF, no un .docx"
    assert _docx_ok(path), f"{key}: falta word/document.xml en {rel}"


@pytest.mark.parametrize("key", FINANCIERAS)
def test_notas_financieras_desde_snapshot(key, monkeypatch):
    import build_financial_notes as financial

    ind = PAYLOAD["indicators"][key]
    note = ind["nota"]
    prior = json.loads((ROOT / "data/notas/financieras.json").read_bytes())[key]
    rel = f"downloads/indicadores/{key}/nota/{key}_nota.docx"
    assert note["generated_from"] == "snapshot_oficial"
    assert note["format"] == "docx"
    assert _docx_ok(ROOT / rel)
    assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == prior["docx_sha256"]

    # Reconstruir la edición al corte, incluso si después se renovó la plantilla.
    zone = ZoneInfo("America/Mexico_City")
    issued = datetime.fromisoformat(PAYLOAD["meta"]["generated_at"]).astimezone(zone)

    class EditionClock:
        @staticmethod
        def now(tz):
            return issued.astimezone(tz)

    monkeypatch.setattr(financial, "datetime", EditionClock)
    facts = financial.facts(ind)
    if key == "IED":
        from ied_nacional_se import comparar
        detail = comparar(json.loads((ROOT / "data/ied_estatal.json").read_bytes()), ind)
        if detail:
            facts["extra"].insert(1, detail)
    matches = (prior["period"], prior["source"], prior["content_sha256"]) == (
        facts["period"], facts["source"], financial.note_signature(facts, None)
    )
    catalog = json.loads((ROOT / "data/notas_se.json").read_bytes())
    assert catalog["corte"] == PAYLOAD["meta"]["generated_at"]

    if note.get("pending_reason") == "membrete":
        # SE-16: el cambio de año por sí solo no invalida una edición sin cambios.
        assert datetime.fromisoformat(prior["generated_at"]).astimezone(zone).year < issued.year
        assert not matches
        assert note["status"] == "pendiente" and note["available"] is False
        assert ind["nota_disponible"] is False and "membrete" in ind["nota_causa"]
        assert note["path"] is None and ind["url_nota_individual"] is None
        assert key not in catalog["vigentes"]
        return

    assert matches
    if key == "TASA":
        assert note["observed_through"] == prior["observed_through"] == facts["series"][-1]["period"]
    assert key in catalog["vigentes"]
    assert ind["nota_disponible"] is True
    assert note["status"] == "vigente" and note["available"] is True
    assert note["path"] == ind["url_nota_individual"] == rel
    assert note["periodo"] == prior["period"] == ind["last_observation"]


def test_plantilla_maestra_existe():
    p = MACHOTE_DIR / "_PLANTILLA_MAESTRA.docx"
    assert p.exists(), "Falta data/source/notas_machote/_PLANTILLA_MAESTRA.docx"
    assert p.suffix == ".docx" and p.stat().st_size > 0
    assert _docx_ok(p)


@pytest.mark.parametrize("key", CON_NOTA)
def test_machote_existe_y_es_docx_valido(key):
    entry = MAP["notas"][key]
    p = ROOT / entry["machote"]
    assert p.exists(), f"{key}: falta machote {entry['machote']}"
    assert p.parent == MACHOTE_DIR, "los machotes viven en data/source/notas_machote/"
    assert p.name.endswith("_machote.docx")
    assert p.stat().st_size > MIN_DOCX_BYTES
    assert _docx_ok(p)
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        assert "word/document.xml" in names
        # Un machote Word real incluye estilos del documento.
        assert "word/styles.xml" in names


def test_pipeline_nunca_escribe_en_machotes():
    """provision_notes jamás modifica data/source/notas_machote/."""
    before = {f.name: (f.stat().st_mtime_ns, hashlib.sha256(f.read_bytes()).hexdigest())
              for f in MACHOTE_DIR.glob("*.docx")}
    import copy
    payload = copy.deepcopy(PAYLOAD)
    lib_notas.provision_notes(payload)
    after = {f.name: (f.stat().st_mtime_ns, hashlib.sha256(f.read_bytes()).hexdigest())
             for f in MACHOTE_DIR.glob("*.docx")}
    assert before == after, "El pipeline modificó archivos de data/source/notas_machote/"


def test_provision_notes_no_sobrescribe_nota_vigente():
    """Una nota vigente existente nunca se reemplaza por el machote."""
    payload = json.loads((ROOT / "data" / "indicadores.json").read_text(encoding="utf-8"))
    key = CON_NOTA[0]
    dest = lib_notas.nota_vigente_path(key)
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    lib_notas.provision_notes(payload)
    assert hashlib.sha256(dest.read_bytes()).hexdigest() == digest


def test_boton_nota_descarga_docx_en_frontend():
    """El toolbar del indicador habilita NOTA con nota_disponible y descarga
    directa vía atributo download (sin preview ni visor externo)."""
    src = (ROOT / "assets" / "js" / "app.js").read_text(encoding="utf-8")
    assert "notaReady = !!ind.nota_disponible" in src
    assert 'let notaLabel = "Nota Análisis Indicador"' in src
    assert 'productBtn(notaLabel, "↓", notaReady, notaTitle' in src
    assert "a.download = fallbackName" in src
    assert "downloads/indicadores/${ind.key}/nota/${ind.key}_nota.docx" in src
    # El boletín y la nota son productos distintos: rutas separadas.
    assert "openBoletin(boletinUrl)" in src
    assert "downloadProduct(notaUrl(ind)" in src


def test_nota_y_boletin_no_apuntan_al_mismo_archivo():
    for key in CON_NOTA:
        ind = PAYLOAD["indicators"][key]
        boletin = ind.get("url_boletin_oficial") or ""
        nota = ind.get("url_nota_individual") or ""
        assert nota and boletin != nota, f"{key}: BOLETÍN y NOTA apuntan a lo mismo"
        assert nota.endswith(".docx")


# ---------------------------------------------------------------------------
# Nota PIB reconstruida (2T-2026): DOCX nativo, Noto Sans 11 pt, sin modo de
# compatibilidad. Regresión contra la conversión defectuosa pdf2docx.
# ---------------------------------------------------------------------------

PIB_DOCS = [
    MACHOTE_DIR / "PIB_machote.docx",
    ROOT / "downloads/indicadores/PIB/nota/PIB_nota.docx",
]


def _part(path: Path, name: str) -> str:
    with zipfile.ZipFile(path) as z:
        return z.read(name).decode("utf-8", "ignore")


@pytest.mark.parametrize("path", PIB_DOCS)
def test_pib_docx_nativo_sin_modo_compatibilidad(path):
    assert path.exists(), f"Falta {path}"
    settings = _part(path, "word/settings.xml")
    # compatibilityMode 15 = Word 2013+ (sin "Modo de compatibilidad");
    # useFELayout es un artefacto de pdf2docx que rompe la retícula.
    assert "useFELayout" not in settings
    import re
    compat = re.findall(r'compatibilityMode"[^>]*w:val="(\d+)"', settings)
    assert not compat or min(int(v) for v in compat) >= 15, compat


@pytest.mark.parametrize("path", PIB_DOCS)
def test_pib_docx_tipografia_noto_sans_11pt(path):
    styles = _part(path, "word/styles.xml")
    # docDefaults y Normal apuntan a Noto Sans; el cuerpo es 11 pt (w:sz=22).
    assert 'w:ascii="Noto Sans"' in styles
    import re
    normal = re.search(r'w:styleId="Normal".*?</w:style>', styles, re.S)
    assert normal and 'w:ascii="Noto Sans"' in normal.group(0)
    assert '<w:sz w:val="22"/>' in normal.group(0), "Normal debe ser 11 pt"
    # Ninguna fuente heredada de la conversión (Cambria) ni Times/Calibri.
    for bad in ("Cambria", "Times New Roman", "Calibri"):
        assert bad not in styles, f"{bad} sigue presente en {path.name}"
    font_table = _part(path, "word/fontTable.xml")
    assert "Noto Sans" in font_table


@pytest.mark.parametrize("path", PIB_DOCS)
def test_pib_docx_estructura_limpia(path):
    """Sin objetos flotantes del conversor: el cuerpo sólo usa imágenes en
    línea y un salto de página explícito que garantiza 2 páginas."""
    doc = _part(path, "word/document.xml")
    assert "txbxContent" not in doc, "cuadros de texto flotantes del conversor"
    assert "<wp:anchor" not in doc, "imágenes flotantes fuera de la retícula"
    # exactamente un salto de página explícito -> 2 páginas
    assert doc.count('w:br w:type="page"') == 1
    with zipfile.ZipFile(path) as z:
        media = [n for n in z.namelist() if n.startswith("word/media/")]
    # Dos gráficas en el cuerpo y dos recursos institucionales realmente
    # enlazados a encabezado/pie. El formato/nombre del archivo no es un invariante.
    from docx import Document
    import posixpath
    import re
    import xml.etree.ElementTree as ET
    assert len(media) == 4, media
    assert len(Document(path).inline_shapes) == 2
    def institutional_hashes(source):
        with zipfile.ZipFile(source) as z:
            targets=set()
            for name in z.namelist():
                if not re.fullmatch(r'word/_rels/(?:header|footer)\d+\.xml\.rels',name):continue
                for rel in ET.fromstring(z.read(name)):
                    if rel.get('Type','').endswith('/image'):
                        targets.add(posixpath.normpath(posixpath.join('word',rel.get('Target'))).lstrip('/'))
            return {hashlib.sha256(z.read(target)).hexdigest() for target in targets}
    actual=institutional_hashes(path)
    approved=institutional_hashes(MACHOTE_DIR/'PIB_machote.docx') | institutional_hashes(MACHOTE_DIR/'_PLANTILLA_NOTAS_VISUAL.docx')
    assert len(actual)==2 and actual <= approved, 'Encabezado/pie distintos de los machotes aprobados'
