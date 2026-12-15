"""Actualización estatal con la agenda de INEGI y cotejo semanal de revisiones sin anuncio."""

import json
import re
import shutil
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from estados_inegi_fuentes import (
    FUENTES,
    aplicar_tabulado_remuneraciones,
    contrataciones,
    huella,
    retener_ejercicios,
    trimestrales,
)

TRIM = ("primer", "segundo", "tercer", "cuarto")
CLAVES_TRIM = ("meitef", "mtptref", "remuneraciones")


def agenda(data, hoy):
    """Las entradas provienen del calendario de Sala de Prensa que ya consulta el tablero."""
    fechas = {}

    def registrar(clave, dia, referencia):
        if dia > hoy:
            return
        ref = str(referencia or "").strip().lower()
        if clave == "cnge":
            if not re.fullmatch(r"\d{4}", ref):
                return
            esperado = int(ref)
        else:
            match = re.fullmatch(
                r"(primer|segundo|tercer|cuarto) trimestre (?:de |del )?(\d{4})", ref
            )
            if not match:
                return
            esperado = f"{match[2]}-T{TRIM.index(match[1]) + 1}"
        fechas[clave] = max(fechas.get(clave, (date.min, esperado)), (dia, esperado))

    for year in (hoy.year - 1, hoy.year):
        cache = data / "cache" / "saladeprensa" / f"inegi_{year}.json"
        if cache.is_file():
            for event in json.loads(cache.read_text(encoding="utf-8")):
                sigla = re.search(
                    r"\((MEITEF|MTPTREF|CNGE)\)",
                    str(event.get("programa") or ""),
                    re.IGNORECASE,
                )
                if sigla:
                    registrar(
                        sigla[1].lower(),
                        datetime.strptime(event["fecha"], "%d/%m/%Y").date(),
                        event.get("periodo"),
                    )
    calendario = data / "calendario.json"
    if calendario.is_file():
        for event in json.loads(calendario.read_text(encoding="utf-8")).get(
            "events", []
        ):
            clave = str(event.get("indicator") or "").lower()
            dia = event.get("publication_date") or event.get("fecha_iso")
            if (
                clave in ("meitef", "mtptref", "cnge")
                and event.get("institution") == "INEGI"
                and dia
            ):
                registrar(
                    clave,
                    date.fromisoformat(dia),
                    event.get("reference_period") or event.get("periodo_referencia"),
                )
    return fechas


def corresponde(previo, control, fechas, grupo, hoy):
    if not previo or grupo not in control:
        return True
    ultima = date.fromisoformat(control[grupo])
    if (hoy - ultima).days >= 7:
        return True
    for clave in ("cnge",) if grupo == "anual" else ("meitef", "mtptref"):
        if clave in fechas:
            dia, esperado = fechas[clave]
            publicado = (
                previo["contrataciones"]["ejercicio"]
                if grupo == "anual"
                else previo["trimestral"]["periodos"][-1]
            )
            if dia > ultima or esperado > publicado:
                return True
    return False


def descargar(url, destino):
    with urlopen(url, timeout=45) as respuesta, destino.open("wb") as out:
        shutil.copyfileobj(respuesta, out)


def consultar(data, catalogo, hoy, previo, control, obtener=descargar):
    fechas = agenda(data, hoy)
    revisar_t = corresponde(previo, control, fechas, "trimestral", hoy)
    revisar_a = corresponde(previo, control, fechas, "anual", hoy)
    if not revisar_t and not revisar_a:
        return previo, control
    fuentes = dict((previo or {}).get("fuentes", {}))
    informacion = dict(previo or {})
    comprobado = dict(control)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        if revisar_t:
            huellas = {}
            for k in CLAVES_TRIM:
                obtener(FUENTES[k], work / k)
                huellas[k] = {"url": FUENTES[k], "sha256": huella(work / k)}
            if not previo or any(fuentes[k] != huellas[k] for k in CLAVES_TRIM):
                nuevo = trimestrales({k: work / k for k in CLAVES_TRIM[:2]})
                ultimo = previo["trimestral"]["periodos"] if previo else []
                if nuevo["periodos"][: len(ultimo)] != ultimo:
                    raise ValueError("Retrocedió la serie trimestral de INEGI")
                nuevo["control_remuneraciones"] = aplicar_tabulado_remuneraciones(
                    nuevo, work / "remuneraciones", catalogo
                )
                informacion["trimestral"] = nuevo
                fuentes.update(huellas)
            comprobado["trimestral"] = hoy.isoformat()
        if revisar_a:
            primero = previo["contrataciones"]["ejercicio"] if previo else 2025
            ultimo = max(primero, fechas.get("cnge", (None, primero))[1])
            semilla = data / "source" / "n039" / "cnge_contratos_2020_2024.json"
            anual = informacion.get("contrataciones")
            # Revisiones silenciosas de ejercicios verificados que ya no son el más reciente.
            for etiqueta, registro in (
                (anual or {}).get("ejercicios_validados", {}).items()
            ):
                if int(etiqueta) >= primero:
                    continue
                url = registro["fuente"]["url"]
                obtener(url, work / "cnge")
                digest = huella(work / "cnge")
                if digest != registro["fuente"]["sha256"]:
                    revisado = contrataciones(work / "cnge", int(etiqueta))
                    if revisado["procedimientos"] != anual["procedimientos"]:
                        raise ValueError(
                            "Cambió la clasificación del ejercicio archivado"
                        )
                    actualizado = {
                        "entidades": revisado["entidades"],
                        "fuente": {"url": url, "sha256": digest},
                        "fecha_consulta": hoy.isoformat(),
                    }
                    anual = {
                        **anual,
                        "ejercicios_validados": {
                            **anual["ejercicios_validados"],
                            etiqueta: actualizado,
                        },
                    }
            for year in range(primero, ultimo + 1):
                ed = year + 1
                url = FUENTES["cnge"].replace("2026", str(ed))
                obtener(url, work / "cnge")
                origen = {"url": url, "sha256": huella(work / "cnge")}
                if origen != fuentes.get("cnge") or not (anual or {}).get(
                    "ejercicios_validados"
                ):
                    siguiente = contrataciones(work / "cnge", year)
                    if anual and siguiente["procedimientos"] != anual["procedimientos"]:
                        raise ValueError(
                            "Cambió la clasificación de procedimientos del CNGE"
                        )
                    historia = (
                        anual["historico_inicial"]
                        if anual
                        else json.loads(semilla.read_text(encoding="utf-8"))
                    )
                    anual = retener_ejercicios(
                        {**siguiente, "historico_inicial": historia},
                        anual or {},
                        origen,
                        fuentes.get("cnge"),
                        hoy.isoformat(),
                        (previo or {}).get("fecha_consulta"),
                    )
                    fuentes["cnge"] = origen
            origen_semilla = huella(semilla)
            if previo and fuentes["historico_cnge"]["sha256"] != origen_semilla:
                nueva_semilla = json.loads(semilla.read_text(encoding="utf-8"))
                historico = deepcopy(anual["historico_inicial"])
                historico.update(
                    {
                        k: v
                        for k, v in nueva_semilla.items()
                        if k not in ("fuentes", "ejercicios")
                    }
                )
                for k in ("fuentes", "ejercicios"):
                    historico[k].update(nueva_semilla[k])
                anual = {**anual, "historico_inicial": historico}
            informacion["contrataciones"] = anual
            fuentes["historico_cnge"] = {
                "origen": "consolidado inicial 2020–2024",
                "sha256": origen_semilla,
            }
            comprobado["anual"] = hoy.isoformat()
    if (
        previo
        and fuentes == previo["fuentes"]
        and informacion["contrataciones"] == previo["contrataciones"]
    ):
        return previo, comprobado
    informacion.update(fuentes=fuentes, fecha_consulta=hoy.isoformat())
    return informacion, comprobado
