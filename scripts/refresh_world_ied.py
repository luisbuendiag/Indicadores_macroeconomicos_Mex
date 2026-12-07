"""Verifica y actualiza los flujos de IED por origen con los dos cuadros oficiales del RNIE."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile

from sources.base import http_get_bytes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SALIDA = ROOT / "data/mundial_ied.json"
MAPA = ROOT / "config/mundial_rnie_iso3.json"
SHEET = "Origen por Tipo de Inversión"
FIELDS = ("total", "nuevas", "reinversion", "cuentas")
ROWS = ("Nuevas inversiones", "Reinversión de utilidades", "Cuentas entre compañías")
MODES = {"original": "cifras originalmente publicadas", "actualizada": "cifras actualizadas"}
ANIOS = 10
FUENTE = "Secretaría de Economía, Registro Nacional de Inversiones Extranjeras (RNIE)"
PAGINA = "https://www.gob.mx/se/acciones-y-programas/competitividad-y-normatividad-inversion-extranjera-directa"


# Cuadros de origen por tipo de inversión.

def cell(value):
    if value == "C":
        return {"mdd": None, "estado": "confidencial"}
    if value is None or value in ("", "-", "—"):
        return {"mdd": None, "estado": "sin_dato"}
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"Valor RNIE inesperado: {value!r}")
    return {"mdd": value, "estado": "publicado"}


def periods(years, quarters):
    out, current = [], None
    for year, q in zip(years[1:], quarters[1:]):
        if year is None and q is None:
            break
        if year is not None:
            if type(year) is not int or not 1999 <= year <= 2100 or q != 1:
                raise ValueError("Cabecera anual inesperada")
            current = year
        if current is None or type(q) is not int or not 1 <= q <= 4:
            raise ValueError("Trimestre inesperado")
        if out:
            y, t = out[-1]
            if (current, q) != ((y + 1, 1) if t == 4 else (y, t + 1)):
                raise ValueError("Periodos no consecutivos")
        out.append((current, q))
    if not out or any(v is not None for v in (*years[len(out) + 1:], *quarters[len(out) + 1:])):
        raise ValueError("Cabecera trimestral incompleta")
    return out


def read(path, mode, origin_map):
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = [tuple(r) for r in wb[SHEET].values]
    finally:
        wb.close()
    if MODES[mode] not in str(rows[0][0]) or "acumulados desde el inicio de cada año" not in str(rows[0][0]):
        raise ValueError("Serie o acumulación incompatible con el modo")
    periods_ = periods(rows[2], rows[3])
    if rows[4][0] != "Total general":
        raise ValueError("Falta el total oficial")
    width = len(periods_) + 1
    by_country, others, seen = {}, [], set()
    body = rows[5:]
    end = next((i for i, row in enumerate(body) if not row or not row[0]), len(body))
    if not end or end % 4 or any(x and x[0] and not str(x[0]).startswith(("Fuente:", "C:", "*/", "Fecha de actualización:")) for x in body[end:]):
        raise ValueError("Filas de origen inválidas")
    for i in range(0, end, 4):
        block = body[i:i + 4]
        label = block[0][0]
        if label in seen or tuple(row[0] for row in block[1:]) != ROWS:
            raise ValueError(f"Grupo de origen inválido: {label!r}")
        seen.add(label)
        if label not in origin_map:
            raise ValueError(f"Origen no mapeado: {label!r}")
        vals = {}
        for col, (y, q) in enumerate(periods_, 1):
            entry = {k: cell(row[col] if col < len(row) else None) for k, row in zip(FIELDS, block)}
            ms = [entry[k]["mdd"] for k in FIELDS]
            if all(v is not None for v in ms) and abs(ms[0] - sum(ms[1:])) > 0.001:
                raise ValueError(f"No concilia el desglose publicado: {label}, {y}-T{q}")
            vals[f"{y}-T{q}"] = entry
        if any(x is not None for row in block for x in row[width:]):
            raise ValueError("Datos después de la última columna de periodo")
        iso = origin_map[label]
        if iso is None:
            others.append(label)
            continue
        if iso in by_country or not re.fullmatch(r"[A-Z]{3}", iso):
            raise ValueError(f"ISO3 duplicado o inválido: {iso!r}")
        by_country[iso] = {"origen_RNIE": label, "acumulado": vals}
    total = {f"{y}-T{q}": cell(rows[4][col]) for col, (y, q) in enumerate(periods_, 1)}
    if any(x["mdd"] is None for x in total.values()):
        raise ValueError("Falta un total nacional oficial")
    return {"modo": mode, "corte": next(reversed(total)), "total_mexico": total,
            "paises": by_country, "origenes_excluidos_de_iso3": others,
            "fuente_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}


# --- Contrato para la ficha ---

NA = {"mdd": None, "estado": "sin_dato"}


def _r(entry, digits=6):
    """Redondea a dólares sin tocar el estado (C ≠ 0 ≠ sin dato)."""
    return {**entry, "mdd": None if entry["mdd"] is None else round(entry["mdd"], digits)}


def construir(original, revisada, url_original, url_revisada, *, digits=6):
    def amount(entry):
        return _r(entry, digits)

    if original["modo"] != "original" or revisada["modo"] != "actualizada":
        raise ValueError("Series cruzadas")
    y, q = map(int, original["corte"].split("-T"))
    ry, rq = map(int, revisada["corte"].split("-T"))
    if (ry, rq) > (y, q):
        raise ValueError("La revisión es posterior al corte original")
    previo = f"{y - 1}-T{q}"
    ultimo_completo = ry if rq == 4 else ry - 1
    anios = list(range(ultimo_completo - ANIOS + 1, ultimo_completo + 1))
    if any(f"{a}-T4" not in revisada["total_mexico"] for a in anios):
        raise ValueError("La serie revisada no cubre diez años completos")

    paises = {}
    for iso in sorted(set(original["paises"]) | set(revisada["paises"])):
        o = original["paises"].get(iso, {}).get("acumulado", {})
        r = revisada["paises"].get(iso, {}).get("acumulado", {})
        actual = o.get(original["corte"])
        paises[iso] = {
            "origen": original["paises"].get(iso, revisada["paises"].get(iso))["origen_RNIE"],
            "reciente": {k: amount(actual[k]) for k in FIELDS} if actual else None,
            "previo": amount(o[previo]["total"]) if previo in o else None,
            "anual": {str(a): amount(r.get(f"{a}-T4", {}).get("total", NA)) for a in anios},
        }
    # Lugar entre los orígenes con flujo positivo publicado en el tramo reciente: C, sin dato,
    # cero y desinversiones netas no reciben lugar (un «61.º» con cero no informa nada).
    con_dato = sorted((iso for iso, p in paises.items() if p["reciente"] and (p["reciente"]["total"]["mdd"] or 0) > 0),
                      key=lambda iso: -paises[iso]["reciente"]["total"]["mdd"])
    for n, iso in enumerate(con_dato, 1):
        paises[iso]["lugar"] = n
    return {
        "version": 1, "fuente": FUENTE, "pagina": PAGINA, "unidad": "millones de dólares corrientes",
        "original": {"corte": original["corte"], "previo": previo, "url": url_original, "sha256": original["fuente_sha256"],
                     "total_mexico": amount(original["total_mexico"][original["corte"]]),
                     "total_mexico_previo": amount(original["total_mexico"][previo]) if previo in original["total_mexico"] else None,
                     "origenes_positivos": len(con_dato)},
        "revisada": {"corte": revisada["corte"], "url": url_revisada, "sha256": revisada["fuente_sha256"], "anios": anios,
                     "total_mexico": {str(a): amount(revisada["total_mexico"][f"{a}-T4"]) for a in anios}},
        "excluidos_de_iso3": sorted(set(original["origenes_excluidos_de_iso3"]) | set(revisada["origenes_excluidos_de_iso3"])),
        "paises": paises,
    }


def refresh(destino=SALIDA, mapa=MAPA, fetch=http_get_bytes):
    # El índice compartido anuncia el par de cuadros. El contenido se reconstruye desde gob.mx.
    candidato = json.loads(fetch("https://macromexico.com/data/mundial_ied.json"))
    try:
        previo = json.loads(destino.read_bytes())
    except (FileNotFoundError, ValueError):
        previo = None
    if previo == candidato:
        return False
    if candidato.get("version") != 1:
        raise ValueError("Versión desconocida del índice de IED")
    for key in ("original", "revisada"):
        meta = candidato[key]
        if not re.fullmatch(r"20\d{2}-T[1-4]", meta["corte"]):
            raise ValueError("Corte de IED inválido")
        if isinstance(previo, dict) and meta["corte"] < (previo.get(key) or {}).get("corte", ""):
            raise ValueError("El insumo retrocedió de periodo")
        if not re.fullmatch(r"https://www\.gob\.mx/cms/uploads/attachment/file/\d+/[A-Za-z0-9_.-]+\.xlsx", meta["url"]):
            raise ValueError("Se esperaba un cuadro oficial del RNIE")
    catalogo = json.loads(mapa.read_bytes())
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destino.parent) as tmp:
        cuadros = []
        for key, modo in (("original", "original"), ("revisada", "actualizada")):
            meta = candidato[key]
            contenido = fetch(meta["url"])
            if hashlib.sha256(contenido).hexdigest() != meta["sha256"]:
                raise ValueError(f"La huella del cuadro {key} no coincide")
            archivo = Path(tmp) / (key + ".xlsx")
            archivo.write_bytes(contenido)
            cuadros.append(read(archivo, modo, catalogo))
        urls = candidato["original"]["url"], candidato["revisada"]["url"]
        confirmado = construir(*cuadros, *urls)
        # El índice anterior redondeaba a miles. Exigir coincidencia íntegra con
        # una de las dos ediciones reconstruidas y guardar siempre la de dólares.
        if confirmado != candidato and construir(*cuadros, *urls, digits=3) != candidato:
            raise ValueError("Las cifras o los metadatos por país difieren del RNIE")
        if confirmado == previo:
            return False
        salida = Path(tmp) / destino.name
        salida.write_text(json.dumps(confirmado, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
        os.replace(salida, destino)
    return True


if __name__ == "__main__":
    print("IED por país actualizada." if refresh() else "La edición de IED por país sigue vigente.")
