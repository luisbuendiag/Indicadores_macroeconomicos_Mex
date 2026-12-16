"""Extrae MEITEF, MTPTREF y contratos CNGE del ejercicio 2025 para QA de N-039.

python scripts/estados_inegi_fuentes.py --meitef meitef.zip --mtptref mtptref.zip \
    --remuneraciones MTPTREF_61.xlsx --cnge cnge2026_contratos.xlsx --fecha-consulta AAAA-MM-DD --salida panel.json [--base Base_historica.xlsx]

Usar copias de los recursos de FUENTES. El módulo no consulta ni publica en el sitio.
Las series sectoriales mantienen SCIAN 55-56 (MEITEF) y 55 y 56 (MTPTREF) separados.
"""
import argparse
from datetime import date
import csv
import hashlib
import io
import json
import math
import os
import re
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from openpyxl import load_workbook

ORIGEN = "https://www.inegi.org.mx/contenidos/programas/"
FUENTES = {
    "meitef": ORIGEN + "meitef/2018/datosabiertos/conjunto_de_datos_meitef_csv.zip",
    "mtptref": ORIGEN + "mtptref/2018/datosabiertos/conjunto_de_datos_mtptref_csv.zip",
    "remuneraciones": ORIGEN + "mtptref/2018/tabulados/ori/MTPTREF_61.xlsx",
    "cnge": ORIGEN + "cnge/2026/tabulados/cnge2026_contratos.xlsx",
}
CODIGOS = {s: f"{j:02}" for j, s in enumerate(
    "nac ags bc bcs camp coah col chis chih cdmx dgo gto gro hgo jal méx mich mor nay nl oax pue qro qr slp sin son tab tams tlax ver yuc zac".split())}
CODIGOS.update(nacional="00", edomex="15", qroo="23", tamp="28")
CLAVES = set(CODIGOS.values())
REALES = "Millones de pesos anualizados a precios de 2018"
CORRIENTES = {"Millones de pesos anualizados a precios corrientes", "Millones de pesos anualizados corrientes"}
TRIMESTRE = re.compile(r"(\d{4})\|T([1-4])(<P>)?")
SECTOR = re.compile(r"(\d{2}(?:-\d{2})?)---(.+)")
MEITEF = re.compile(r"conjunto_de_datos_meitef_\d+ \((vab|rs|pt_rem)_(ei|si|omi)_entidad\)_([^/\d]+)(\d{4}) t([1-4])\.csv")
MTPTREF = re.compile(r"conjunto_de_datos_(pt_act_1|rem_ent_2)_([^/\d]+)(\d{4}) t([1-4])\.csv")
TOTALES = ("vab_real_ei","vab_corriente_ei","puestos_ei","remuneraciones_ei",
           "vab_real_si","vab_corriente_si","puestos_si","remuneraciones_si",
           "vab_real_omi","vab_corriente_omi","puestos_omi","remuneraciones_omi",
           "puestos_mtptref","remuneraciones_mtptref")
SECTORIALES = {"Valor agregado bruto informal":"vab_real_ei","Puestos remunerados informales":"puestos_ei",
               "Remuneraciones informales":"remuneraciones_ei","Puestos de trabajo remunerados":"puestos_mtptref",
               "Remuneraciones de los asalariados":"remuneraciones_mtptref"}
COMUNES = set("11 21 22 23 31-33 43-46 48-49 51 52 53 54 61 62 71 72 81 93".split())
def numero(value, puestos=False):
    if value in ("", "ND", "NS", "NA", None):
        return None
    n = float(value)
    if not math.isfinite(n) or (puestos and not n.is_integer()):
        raise ValueError(f"Valor incompatible con la unidad: {value!r}")
    return int(n) if n.is_integer() else n


def identificador(nombre, programa):
    rgx = MEITEF if programa == "meitef" else MTPTREF
    match = rgx.fullmatch(Path(nombre).name)
    if not match:
        return None
    *conceptos, abreviatura, year, quarter = match.groups()
    if programa == "meitef":
        var, modo = conceptos
    else:
        var, modo = ("pt_rem" if conceptos[0] == "pt_act_1" else "rs"), "mtptref"
    return var, modo, CODIGOS[abreviatura], int(year), int(quarter)


def columnas(encabezado, year, quarter):
    fecha, indices, preliminares = [], [], []
    for i, h in enumerate(encabezado):
        m = TRIMESTRE.fullmatch(h)
        if m and (int(m[1]), int(m[2])) <= (year, quarter):
            fecha.append(f"{m[1]}-T{m[2]}")
            indices.append(i)
            if m[3]:
                preliminares.append(fecha[-1])
    esperados = [f"{a}-T{q}" for a in range(2005, year+1) for q in range(1,5) if (a,q) <= (year,quarter)]
    if fecha != esperados:
        raise ValueError("Serie trimestral incompleta, fuera de orden o con columnas duplicadas")
    return fecha, indices, preliminares


def medida(var, unidad):
    if var == "vab" and unidad == REALES:
        return "vab_real"
    if var == "vab" and unidad in CORRIENTES:
        return "vab_corriente"
    if var == "rs" and unidad in CORRIENTES:
        return "remuneraciones"
    if var == "pt_rem" and unidad == "Unidades":
        return "puestos"
    return None


def trimestrales(archivos):
    geos = {k: {"totales":{}, "sectores":{}} for k in sorted(CLAVES)}
    periodos, marcas = None, None
    for programa, archivo in archivos.items():
        with ZipFile(archivo) as z:
            for name in z.namelist():
                ident = identificador(name, programa)
                if ident is None or not name.startswith("conjunto_de_datos/"):
                    continue
                var, modo, clave, year, quarter = ident
                entidad = geos[clave]
                with z.open(name) as raw, io.TextIOWrapper(raw,encoding="utf-8-sig",newline="") as stream:
                    rows = csv.reader(stream)
                    head = next(rows)
                    etiquetas, indices, preliminares = columnas(head,year,quarter)
                    if periodos is None:
                        periodos, marcas = etiquetas, preliminares
                    if (etiquetas, preliminares) != (periodos, marcas):
                        raise ValueError(f"Ediciones trimestrales distintas: {name}")
                    for r in rows:
                        campos = [k.strip() for k in r[0].split("|")]
                        tipo = medida(var, campos[0])
                        if not tipo or campos[1:2] != ["Actividad económica total"]:
                            continue
                        metric = f"{tipo}_{modo}"
                        if len(campos) == 2:
                            target = entidad["totales"]
                        else:
                            sector = SECTOR.fullmatch(campos[-1])
                            if not sector or metric not in SECTORIALES.values():
                                continue
                            target = entidad["sectores"].setdefault(metric,{})
                        key = metric if len(campos) == 2 else sector[1]
                        if key in target or len(r) != len(head):
                            raise ValueError(f"Fila repetida o incompleta: {name} {key}")
                        vals = [numero(r[i],tipo=="puestos") for i in indices]
                        if len(campos) == 2 and any(v is None for v in vals):
                            raise ValueError(f"Total incompleto: {name} {key}")
                        target[key] = vals
    for k, e in geos.items():
        if set(e["totales"]) != set(TOTALES) or set(e["sectores"]) != set(SECTORIALES.values()):
            raise ValueError(f"Faltan series agregadas o sectores en {k}")
        for metric, sectors in e["sectores"].items():
            expected = COMUNES | ({"55","56"} if metric.endswith("mtptref") else {"55-56"})
            if set(sectors) != expected:
                raise ValueError(f"Catálogo sectorial incompleto o modificado: {k} {metric}")
    return {"periodos":periodos,"preliminares":marcas,"entidades":geos}


def aplicar_tabulado_remuneraciones(panel, archivo, catalogo):
    """La serie agregada MTPTREF usa el tabulado de niveles. Los sectores usan el ZIP."""
    nombres = {e["nombre_oficial"]:e["clave"] for e in catalogo["entidades"]}
    nombres["Estados Unidos Mexicanos"] = "00"
    if set(nombres.values()) != CLAVES:
        raise ValueError("Catálogo de entidades incompleto")
    by_key = {}
    with archivo.open("rb") as stream:
        wb = load_workbook(stream,read_only=True,data_only=True)
        sheet = wb["Tabulado"].values
        meta = [next(sheet) for _ in range(7)]
        if ("Remuneraciones de los asalariados" not in str(meta[2][0])
                or str(meta[6][0]).strip() not in CORRIENTES):
            raise ValueError("Tabulado MTPTREF de concepto o unidad distintos")
        indices, periodos, marcas = [], [], []
        year = ""
        for i, (grupo, etiqueta) in enumerate(zip(meta[4][1:],meta[5][1:]),1):
            if grupo is not None:
                year = str(grupo).strip()
                if not re.fullmatch(r"\d{4}P?",year):
                    raise ValueError(f"Año inesperado en el tabulado: {grupo}")
            q = re.fullmatch(r"T([1-4])(P?)",str(etiqueta).strip())
            if not q:
                continue
            periodos.append(year[:4]+"-T"+q[1])
            indices.append(i)
            if year.endswith("P") or q[2]:
                marcas.append(periodos[-1])
        n = len(panel["periodos"])
        if periodos[:n] != panel["periodos"] or [p for p in marcas if p in panel["periodos"]] != panel["preliminares"]:
            raise ValueError("Periodos o marcas preliminares incompatibles con el ZIP")
        for row in sheet:
            label = str(row[0] or "").strip()
            if label not in nombres:
                break  # Empieza otro cuadro, con porcentajes y no con niveles.
            key = nombres[label]
            if key in by_key or any(row[i] not in (None,"") for i in indices[n:]):
                raise ValueError(f"Entidad repetida o tabulado más reciente que el ZIP: {key}")
            vals = [numero(row[i]) for i in indices[:n]]
            if any(v is None for v in vals):
                raise ValueError(f"Serie de remuneraciones incompleta: {key}")
            by_key[key] = vals
        wb.close()
    if set(by_key) != CLAVES:
        raise ValueError("Cobertura incompleta en MTPTREF_61")
    distintos, maxima = Counter(), 0
    for key, serie in by_key.items():
        totales = panel["entidades"][key]["totales"]
        for tab, raw in zip(serie,totales["remuneraciones_mtptref"]):
            if not math.isclose(tab,raw,abs_tol=1e-7,rel_tol=1e-11):
                distintos[key] += 1
                maxima = max(maxima, abs(tab-raw))
        totales["remuneraciones_mtptref"] = serie
    return {"concepto":"remuneraciones_mtptref","fuente_de_nivel":"MTPTREF_61",
            "diferencias_con_zip":dict(distintos),"maxima_diferencia_mdp":round(maxima,6)}


def contrataciones(archivo, ejercicio=2025):
    """CNGE. Los universos de los cuadros 11 y 15 son distintos."""
    result = {k:{} for k in sorted(CLAVES)}
    with archivo.open("rb") as stream:
        w = load_workbook(stream,read_only=True,data_only=True)
        for sheet,kind in (("11","contratos"),("15","pesos")):
            rows = list(w[sheet].values)
            count = kind == "contratos"
            offset = 4 if count else 3
            header = rows[5 if count else 6]
            cols = [offset+d for d in (0,1,2,3,7)]
            labels = [" ".join(str(header[i]).split()) for i in cols]
            titulo = str(rows[2][0]).strip()
            ambito = str(rows[1][0])
            if (f"Censo Nacional de Gobiernos Estatales {ejercicio+1}." not in ambito
                    or not titulo.startswith("Contratos celebrados o realizados" if count else "Montos asociados a los contratos")
                    or "según materia y procedimiento de contratación" not in titulo
                    or str(rows[3][0]).strip() != str(ejercicio) or labels[:2] != ["Total","Adjudicación directa"]
                    or "Invitación" not in labels[2] or labels[3:] != ["Licitación pública","Otro"]
                    or (not count and rows[4][0] != "Pesos corrientes")):
                raise ValueError(f"Revisar edición, unidades o columnas del cuadro {sheet}")
            fed = None
            for row in rows:
                code = row[2 if count else 1]
                federal = count and row[0] == "Federal"
                if not federal and code not in CLAVES:
                    continue
                values = [numero(row[c],count) for c in cols]
                if any(v is None or v < 0 for v in values):
                    raise ValueError(f"Revisar cobertura declarada: {sheet} {code}")
                if not math.isclose(values[0],sum(values[1:]),rel_tol=0,abs_tol=0.01):
                    raise ValueError(f"Los procedimientos no cuadran: {sheet} {code}")
                if federal:
                    if fed is not None:
                        raise ValueError("Renglón federal duplicado")
                    fed = values
                elif kind in result[code]:
                    raise ValueError(f"Entidad duplicada: {sheet} {code}")
                else:
                    result[code][kind] = values
            if count:
                if fed is None or kind not in result["00"]:
                    raise ValueError("Falta el universo para el agregado de los gobiernos estatales")
                result["00"][kind] = [a-b for a,b in zip(result["00"][kind],fed)]
            if any(kind not in r for r in result.values()):
                raise ValueError(f"Faltan entidades en el cuadro {sheet}")
            for col,total in enumerate(result["00"][kind]):
                suma = sum(r[kind][col] for clave,r in result.items() if clave != "00")
                if not math.isclose(total,suma,rel_tol=0,abs_tol=0.01):
                    raise ValueError(f"El agregado estatal no cuadra en {sheet}, columna {col}")
            if ejercicio != 2025 and any(
                    isinstance(cell,str) and re.search(r"cobertura parcial|no (?:contó|cuenta|reportó)|información (?:parcial|incompleta)",cell,re.I)
                    for row in rows for cell in row[:4]):
                raise ValueError("Nueva nota de cobertura del CNGE: revisar antes de promover")
        w.close()
    return {"ejercicio":ejercicio,"procedimientos":["total","directa","invitacion","licitacion","otro"],
            "entidades":result}


def verificar_base(base, panel, contratos):
    """El histórico compartido es un control independiente de la extracción."""
    conteo = Counter()
    def comparar(a,b,seccion,clave):
        if a is None and b is None:
            pass
        elif (not isinstance(a,(float,int)) or not isinstance(b,(float,int))
              or not math.isclose(a,b,rel_tol=1e-11,abs_tol=1e-7)):
            raise ValueError(f"Diferencia en {seccion} {clave}: base={a}, INEGI={b}")
        conteo[seccion] += 1

    idx = {p:i for i,p in enumerate(panel["periodos"])}
    geos = panel["entidades"]
    with base.open("rb") as stream:
        w = load_workbook(stream,read_only=True,data_only=True)
        keys = set()
        for r in w["Trimestral"].iter_rows(min_row=8,values_only=True):
            k = (r[4],f"{r[2]}-T{r[3]}")
            if k in keys:
                raise ValueError(f"Fila trimestral duplicada en la base: {k}")
            keys.add(k)
            for metric,v in zip(TOTALES,r[7:21]):
                comparar(v,geos[k[0]]["totales"][metric][idx[k[1]]],"totales",k)
        if keys != {(k,p) for k in CLAVES for p in idx}:
            raise ValueError("Cobertura trimestral distinta de la base de control")
        for sh in ("Sectores MEITEF","Sectores MTPTREF"):
            rows = w[sh].iter_rows(min_row=7,values_only=True)
            header = next(rows)
            periodos = []
            for text in header[7:]:
                m = re.fullmatch(r"([1-4])T (\d{4})",str(text))
                if not m:
                    raise ValueError(f"Columna de periodo inesperada: {text}")
                periodos.append(m[2]+"-T"+m[1])
            if periodos != panel["periodos"]:
                raise ValueError(f"Periodos distintos: {sh}")
            vistos = set()
            for r in rows:
                k = (r[1],SECTORIALES[r[5]],str(r[3]))
                if k in vistos:
                    raise ValueError(f"Fila sectorial duplicada: {k}")
                vistos.add(k)
                serie = geos[k[0]]["sectores"][k[1]][k[2]]
                for v,valor in zip(r[7:],serie):
                    comparar(v,valor,sh,k)
            if len(vistos) != 33*(19*2 if sh.endswith("MTPTREF") else 18*3):
                raise ValueError(f"Cobertura sectorial incompleta: {sh}")
        vistos = set()
        for r in w["Contratos por procedimiento"].iter_rows(min_row=8,values_only=True):
            if r[1] != contratos["ejercicio"]:
                continue
            kind = {"Contratos":"contratos","Pesos corrientes":"pesos"}[r[4]]
            k = r[2],kind
            if k in vistos:
                raise ValueError(f"Fila anual duplicada: {k}")
            vistos.add(k)
            for v,valor in zip(r[5:10],contratos["entidades"][r[2]][kind]):
                comparar(v,valor,"contrataciones",k)
        if len(vistos) != 66:
            raise ValueError("Faltan filas anuales en el control")
        w.close()
    return dict(conteo)


def huella(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def retener_ejercicios(actual, anterior, fuente, fuente_anterior, fecha, fecha_anterior):
    """El último tabulado no sustituye a los ejercicios ya cotejados."""
    ejercicios = dict(anterior.get("ejercicios_validados", {}))

    def guardar(corte, origen, consultado):
        if "entidades" not in corte:
            return
        year = str(corte["ejercicio"])
        registro = {"entidades":corte["entidades"], "fuente":origen}
        previo = ejercicios.get(year, {})
        if {k:v for k,v in previo.items() if k != "fecha_consulta"} != registro:
            ejercicios[year] = {**registro, "fecha_consulta":consultado}

    if str(anterior.get("ejercicio")) not in ejercicios:
        guardar(anterior, fuente_anterior, fecha_anterior)
    guardar(actual, fuente, fecha)
    return {**actual,"ejercicios_validados":dict(sorted(ejercicios.items()))} if ejercicios else actual


def promover(salida, panel, fecha_consulta):
    """Conservar la edición previa si retrocede un periodo. Escribir solo tras validar todo."""
    fecha = date.fromisoformat(fecha_consulta).isoformat()
    previous = json.loads(salida.read_text(encoding="utf-8")) if salida.exists() else {}
    actual = panel["contrataciones"]
    anterior = previous.get("contrataciones", {})
    estado = "inicial"
    if previous:
        last = previous["trimestral"]["periodos"]
        nuevos = panel["trimestral"]["periodos"]
        if nuevos[:len(last)] != last or actual["ejercicio"] < anterior["ejercicio"]:
            raise ValueError("Los periodos retrocedieron: se conserva la edición previa")
        estado = "nueva edición" if (nuevos != last or actual["ejercicio"] > anterior["ejercicio"]) else "revisión de fuente"
    if anterior.get("procedimientos") and anterior["procedimientos"] != actual.get("procedimientos"):
        raise ValueError("Cambió la clasificación de procedimientos: se conserva la edición previa")
    panel = {**panel, "contrataciones":retener_ejercicios(
        actual, anterior, panel.get("fuentes", {}).get("cnge"),
        previous.get("fuentes", {}).get("cnge"), fecha, previous.get("fecha_consulta"))}
    if previous and {k:v for k,v in previous.items() if k!="fecha_consulta"} == panel:
        return "sin cambios"
    escribir(salida,{**panel,"fecha_consulta":fecha})
    return estado


def escribir(path, panel):
    path.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8",dir=path.parent,delete=False) as f:
        temp = Path(f.name)
    try:
        with temp.open("w",encoding="utf-8") as f:
            json.dump(panel,f,ensure_ascii=False,allow_nan=False,separators=(",",":"))
            f.write("\n")
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for k in FUENTES:
        ap.add_argument("--"+k,type=Path,required=True)
    ap.add_argument("--salida",type=Path,required=True)
    ap.add_argument("--fecha-consulta", type=date.fromisoformat, required=True, help="fecha en que se obtuvieron los archivos oficiales, AAAA-MM-DD")
    ap.add_argument("--base",type=Path,help="Coteja el consolidado para la misma edición")
    args = ap.parse_args()
    entradas = {k:getattr(args,k) for k in FUENTES}
    if args.salida.resolve() in {p.resolve() for p in [*entradas.values(),args.base] if p}:
        ap.error("La salida debe ser distinta de los insumos.")
    panel = trimestrales({k:entradas[k] for k in ("meitef","mtptref")})
    catalogo = json.loads((Path(__file__).resolve().parents[1]/"config/estados.json").read_text())
    panel["control_remuneraciones"] = aplicar_tabulado_remuneraciones(panel,args.remuneraciones,catalogo)
    anual = contrataciones(args.cnge)
    if args.base:
        print(json.dumps(verificar_base(args.base,panel,anual),ensure_ascii=False))
    fuentes = {k:{"url":FUENTES[k],"sha256":huella(p)} for k,p in entradas.items()}
    initial = Path(__file__).resolve().parents[1]/"data/source/n039/cnge_contratos_2020_2024.json"
    historico = json.loads(initial.read_text(encoding="utf-8"))
    if historico["procedimientos"] != anual["procedimientos"]:
        raise ValueError("Los procedimientos del histórico no coinciden con los del corte")
    anual["historico_inicial"] = historico
    fuentes["historico_cnge"] = {"origen":"consolidado inicial 2020–2024","sha256":huella(initial)}
    print(promover(args.salida,{"trimestral":panel,"contrataciones":anual,"fuentes":fuentes},args.fecha_consulta.isoformat()))


if __name__ == "__main__":
    main()
