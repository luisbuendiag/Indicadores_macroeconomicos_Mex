#!/usr/bin/env python3
"""D-037 · Registra qué cifras ya publicadas cambiaron en esta edición (revisiones de la fuente).

Compara la edición publicada anterior (--previous) con la nueva (data/indicadores.json del
directorio actual) y escribe data/revisiones.json, que se publica con el sitio:

  {"actualizado": <edición>, "ventana_dias": 45,
   "ultimas": {CLAVE: {"edicion", "fecha", "n", "recalculo", "cambios": [...]}},
   "historial": [{"edicion", "fecha", "indicadores": {CLAVE: n}}]}

Una revisión es un valor que ya existía para el mismo indicador, columna y periodo y que ahora
es distinto. Los datos nuevos (periodos que no estaban) no cuentan. Si cambia una parte grande de
la serie se marca `recalculo` (cambio de base o de método) en lugar de listar cada cifra.
Nunca detiene la publicación: ante cualquier error conserva el archivo anterior y termina en 0.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

def normalizar_periodo(etiqueta):
    texto = str(etiqueta).strip()
    return texto.removesuffix(" P").strip()


SALIDA = Path("data/revisiones.json")
VENTANA_DIAS = 45
MAX_CAMBIOS = 12
MAX_HISTORIAL = 60

# CE81 puede entregar el total mensual con cuatro decimales en vez de seis.
# La tasa se guarda con seis decimales en fracción; el acumulado suma hasta
# doce meses. Estos márgenes quedan por debajo de la precisión visible y
# solo se aplican a las columnas vigentes de REMESAS.
REMESAS_PRECISION = {
    (0, "mdd"): 0.000051,
    (1, "pct-frac"): 0.000002,
    (2, "mdd"): 0.000613,
    (3, "pct-frac"): 0.000002,
}


def _indice(ind: dict) -> dict:
    """{(columna, periodo normalizado): (valor, etiqueta original)}"""
    out = {}
    cols = {c["index"]: c for c in ind.get("columns", [])}
    for obs in ind.get("observations", []):
        periodo = normalizar_periodo(obs["period"])
        for i, v in enumerate(obs.get("values", [])):
            if v is not None and i in cols:
                out[(i, periodo)] = v
    return out


def _distinto(a, b, tolerance: float = 0.0) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) > max(tolerance, 1e-9 * max(1.0, abs(float(a))))
    return a != b


def revisiones(previa: dict, nueva: dict) -> dict:
    """{CLAVE: {"n", "recalculo", "cambios"}} solo para indicadores con cifras revisadas."""
    resultado = {}
    for clave, ind in nueva.get("indicators", {}).items():
        antes_ind = previa.get("indicators", {}).get(clave)
        if not antes_ind:
            continue
        # No atribuir cambios de esquema a la fuente.
        if antes_ind.get("columns") != ind.get("columns"):
            continue
        antes, ahora = _indice(antes_ind), _indice(ind)
        cols = {c["index"]: c for c in ind.get("columns", [])}
        tolerances = REMESAS_PRECISION if clave == "REMESAS" else {}
        cambios = [
            (k, antes[k], ahora[k]) for k in antes.keys() & ahora.keys()
            if _distinto(antes[k], ahora[k], tolerances.get((k[0], cols[k[0]].get("fmt")), 0.0))
        ]
        if not cambios:
            continue
        comunes = len(antes.keys() & ahora.keys()) or 1
        recalculo = len(cambios) > max(50, 0.3 * comunes)
        orden = {}
        for n, o in enumerate(ind.get("observations", [])):
            orden[normalizar_periodo(o["period"])] = n
        cambios.sort(key=lambda c: (-orden.get(c[0][1], -1), c[0][0]))  # más recientes primero
        resultado[clave] = {
            "n": len(cambios),
            "recalculo": recalculo,
            "cambios": [] if recalculo else [
                {"periodo": periodo, "columna": cols[col].get("label", str(col)),
                 "formato": cols[col].get("fmt"), "antes": a, "despues": b}
                for (col, periodo), a, b in cambios[:MAX_CAMBIOS]],
        }
    return resultado


def _fecha(valor: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def actualizar(anterior: dict | None, previa: dict, nueva: dict) -> dict:
    meta = nueva.get("meta", {})
    edicion = meta.get("generated_at")
    fecha = meta.get("last_update_ct") or edicion
    base = anterior or {}
    limite = (_fecha(edicion) or datetime.now().astimezone()) - timedelta(days=VENTANA_DIAS)
    def vigente(entrada):
        f = _fecha(entrada.get("edicion"))
        return f is None or f >= limite
    ultimas = {k: v for k, v in (base.get("ultimas") or {}).items()
               if vigente(v) and k in nueva.get("indicators", {})}
    historial = [h for h in (base.get("historial") or []) if vigente(h) and h.get("edicion") != edicion]
    nuevas = revisiones(previa, nueva)
    for clave, r in nuevas.items():
        ultimas[clave] = {"edicion": edicion, "fecha": fecha, **r}
    if nuevas:
        historial.insert(0, {"edicion": edicion, "fecha": fecha,
                             "indicadores": {k: v["n"] for k, v in sorted(nuevas.items())}})
    return {"actualizado": edicion, "ventana_dias": VENTANA_DIAS,
            "ultimas": dict(sorted(ultimas.items())), "historial": historial[:MAX_HISTORIAL]}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--previous", type=Path, required=True, help="data/indicadores.json publicado antes")
    p.add_argument("--root", type=Path, default=Path("."))
    a = p.parse_args(argv)
    salida = a.root / SALIDA
    try:
        previa = json.loads(a.previous.read_text(encoding="utf-8"))
        nueva = json.loads((a.root / "data/indicadores.json").read_text(encoding="utf-8"))
        anterior = json.loads(salida.read_text(encoding="utf-8")) if salida.exists() else None
        resultado = actualizar(anterior, previa, nueva)
        from tempfile import NamedTemporaryFile
        with NamedTemporaryFile("w", dir=salida.parent, encoding="utf-8", delete=False) as tmp:
            temporal = Path(tmp.name)
            try:
                json.dump(resultado, tmp, ensure_ascii=False, indent=2, allow_nan=False)
                tmp.write("\n")
                tmp.close()
                temporal.replace(salida)
            finally:
                temporal.unlink(missing_ok=True)
        hoy = resultado["historial"][0]["indicadores"] if resultado["historial"] and \
            resultado["historial"][0]["edicion"] == resultado["actualizado"] else {}
        print("build_revisions:", json.dumps(hoy or "sin revisiones en esta edición", ensure_ascii=False))
    except Exception as e:  # nunca detiene la publicación
        print(f"build_revisions: AVISO, no se actualizaron las revisiones: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
