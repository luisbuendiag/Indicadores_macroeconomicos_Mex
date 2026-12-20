"""Vigía ligero de la IED: avisa cuando la Secretaría de Economía sube un corte nuevo.

Solo lee la página pública de la SE y data/ied_estatal.json. No descarga el Excel, no
modifica datos ni publica nada: si encuentra un trimestre posterior al publicado, lo
escribe en GITHUB_OUTPUT para que el workflow abra un aviso. Sin dependencias externas.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = "https://www.gob.mx/se/acciones-y-programas/competitividad-y-normatividad-inversion-extranjera-directa"
ARCHIVO = re.compile(
    r'href="(?:https://www\.gob\.mx)?(/cms/uploads/attachment/file/\d+/(\d{4})_([1-4])T_Flujos_TI_OR[a-zA-Z0-9_.-]*\.xlsx)"',
    re.IGNORECASE,
)
TRIMESTRES = {1: "enero-marzo", 2: "enero-junio", 3: "enero-septiembre", 4: "enero-diciembre"}


def cortes_en_pagina(html: str) -> list[tuple[int, int, str]]:
    return sorted({(int(y), int(q), "https://www.gob.mx" + ruta) for ruta, y, q in ARCHIVO.findall(html)})


def corte_publicado(root: Path = ROOT) -> tuple[int, int]:
    periodos = json.loads((root / "data/ied_estatal.json").read_text(encoding="utf-8"))["periods"]
    return max((int(p["year"]), int(p["quarter"])) for p in periodos)


def revisar(html: str, publicado: tuple[int, int]) -> dict | None:
    cortes = cortes_en_pagina(html)
    if not cortes:
        raise ValueError("La página de la SE no trae archivos Flujos_TI_OR: revisar el vigía")
    year, quarter, url = cortes[-1]
    if (year, quarter) <= publicado:
        return None
    return {"corte": f"{quarter}T-{year}", "periodo": f"{TRIMESTRES[quarter]} de {year}", "url": url}


class SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("La ruta del archivo de IED cambió")


def main() -> int:
    req = urllib.request.Request(PAGE, headers={"User-Agent": "Mozilla/5.0 (SE seguimiento IED)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read(5_000_000).decode("utf-8", "replace")
    publicado = corte_publicado()
    nuevo = revisar(html, publicado)
    salida = os.environ.get("GITHUB_OUTPUT")
    if nuevo is None:
        print(f"IED sin cambios: el sitio ya tiene {publicado[1]}T-{publicado[0]}")
        lineas = ["nuevo=false"]
    else:
        # Confirmar disponibilidad sin descargar el libro ni seguir una redirección a HTML.
        head = urllib.request.Request(nuevo["url"], method="HEAD", headers={"User-Agent": "Mozilla/5.0 (SE seguimiento IED)"})
        with urllib.request.build_opener(SinRedireccion()).open(head, timeout=30) as response:
            if (response.status != 200 or response.geturl() != nuevo["url"]
                    or response.headers.get_content_type() not in {
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/octet-stream", "application/vnd.ms-excel"}
                    or response.headers.get("Content-Length") == "0"):
                raise ValueError("Archivo trimestral de IED sin confirmar")
        print(f"IED nueva en la SE: {nuevo['corte']} ({nuevo['periodo']}) {nuevo['url']}")
        lineas = ["nuevo=true", f"corte={nuevo['corte']}", f"periodo={nuevo['periodo']}", f"url={nuevo['url']}"]
    if salida:
        with open(salida, "a", encoding="utf-8") as f:
            f.write("\n".join(lineas) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
