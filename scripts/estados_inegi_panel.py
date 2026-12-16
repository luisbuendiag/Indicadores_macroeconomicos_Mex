"""Proyecciones de la misma edición MEITEF, MTPTREF y CNGE para web y productos."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from estados_inegi_fuentes import SECTORIALES, TOTALES

CLAVE = "MEITEF"
METRICAS = {
    "vab_real": ("VAB real", "Millones de pesos anualizados de 2018"),
    "vab_corriente": ("VAB nominal", "Millones de pesos anualizados corrientes"),
    "puestos": ("Puestos de trabajo remunerados", "Puestos"),
    "remuneraciones": ("Remuneraciones", "Millones de pesos anualizados corrientes"),
}
AMBITOS = {
    "ei": "Economía informal",
    "si": "Sector informal",
    "omi": "Otras modalidades de la informalidad",
    "mtptref": "Total de la economía",
}
PROCEDIMIENTOS = (
    "Total",
    "Adjudicación directa",
    "Invitación",
    "Licitación pública",
    "Otro",
)
SECTORES = {
    "11": "Agropecuario, forestal, pesca y caza",
    "21": "Minería",
    "22": "Energía, agua y gas",
    "23": "Construcción",
    "31-33": "Manufacturas",
    "43-46": "Comercio",
    "48-49": "Transportes",
    "51": "Información en medios masivos",
    "52": "Servicios financieros",
    "53": "Servicios inmobiliarios",
    "54": "Servicios profesionales",
    "55": "Corporativos",
    "56": "Apoyo a los negocios y remediación",
    "55-56": "Corporativos, apoyo a los negocios y remediación",
    "61": "Educación",
    "62": "Salud",
    "71": "Esparcimiento",
    "72": "Alojamiento y alimentos",
    "81": "Otros servicios",
    "93": "Gobierno",
}


def periodo(etiqueta):
    anio, trimestre = etiqueta.split("-T")
    return f"{trimestre}T-{anio}"


def porcentaje(numerador, denominador):
    return (
        100 * numerador / denominador if numerador is not None and denominador else None
    )


def edicion(panel):
    trimestral = panel["trimestral"]
    periodos = trimestral["periodos"]
    anual = panel["contrataciones"]
    meta = {
        "clave": CLAVE,
        "sigla": CLAVE,
        "nombre": "VAB de la economía informal",
        "fuente": "INEGI (MEITEF)",
        "url_fuente": panel["fuentes"]["meitef"]["url"],
        "medida": "Variación real anual del valor agregado bruto informal",
        "formato": "pct",
        "escala": "divergente",
        "lugar_por": "crecimiento real anual",
        "periodo": periodo(periodos[-1]),
        "estatus": "oficial",
        "preliminar": periodos[-1] in trimestral["preliminares"],
        "ejercicio_contratos": anual["ejercicio"],
        "url_contratos": panel["fuentes"]["cnge"]["url"],
    }
    datos = {}
    for clave, entidad in trimestral["entidades"].items():
        series = entidad["totales"]
        real = series["vab_real_ei"]
        ultimos = range(max(4, len(real) - 20), len(real))
        historia = [
            [periodo(periodos[i]), porcentaje(real[i] - real[i - 4], real[i - 4])]
            for i in ultimos
        ]
        if not historia or historia[-1][1] is None:
            raise ValueError(f"Falta la base de comparación del VAB de {clave}")
        contratos = anual["entidades"][clave]
        sectores = entidad["sectores"]
        datos[clave] = {
            "valor": historia[-1][1],
            "serie": historia,
            "puestos": series["puestos_ei"][-1],
            "sectores": [
                [k, SECTORES[k], v[-1], sectores["puestos_ei"][k][-1]]
                for k, v in sectores["vab_real_ei"].items()
            ],
            "contratos": contratos,
        }
    por_valor = sorted(
        (v["valor"] for k, v in datos.items() if k != "00"), reverse=True
    )
    for k, v in datos.items():
        if k != "00":
            v["lugar"] = por_valor.index(v["valor"]) + 1
    fecha = datetime.combine(
        date.fromisoformat(panel["fecha_consulta"]),
        time(),
        ZoneInfo("America/Mexico_City"),
    )
    return {
        "version": 1,
        "estado": "oficial",
        "actualizado": fecha.isoformat(),
        "indicadores": [meta],
        "entidades": [
            {"clave": k, "ind": {CLAVE: v}} for k, v in datos.items() if k != "00"
        ],
        "nacional": {CLAVE: datos["00"]},
    }


def resumen_contratos(fila, anio):
    contratos, pesos = fila["contratos"], fila["pesos"]

    def participacion(valores):
        cuota = porcentaje(valores[3], valores[0])
        return f"{cuota:.1f}%" if cuota is not None else "sin base"

    return (
        f"En {anio} se reportaron {contratos[0]:,} contratos por {pesos[0] / 1e6:,.1f} millones de pesos. "
        f"Las licitaciones públicas representaron {contratos[3]:,} contratos ({participacion(contratos)}) "
        f"y {pesos[3] / 1e6:,.1f} millones de pesos ({participacion(pesos)} del monto)."
    )


def hojas_excel(book, panel, entity, style_sheet):
    datos = panel["trimestral"]
    periodos = datos["periodos"]
    geo = entity["clave"]
    niveles = book.create_sheet("Economía y empleo")
    sectores = book.create_sheet("Sectores SCIAN")
    for hoja, extra in ((niveles, []), (sectores, ["SCIAN", "Sector"])):
        hoja.append(
            [
                "Territorio",
                "Programa",
                "Ámbito",
                "Concepto",
                *extra,
                "Unidad",
                *map(periodo, periodos),
            ]
        )
    for clave, nombre in ((geo, entity["nombre"]), ("00", "México")):
        detalle = datos["entidades"][clave]
        for metrica in TOTALES:
            concepto, ambito = metrica.rsplit("_", 1)
            leyenda, unidad = METRICAS[concepto]
            base = [
                nombre,
                "MTPTREF" if ambito == "mtptref" else "MEITEF",
                AMBITOS[ambito],
                leyenda,
            ]
            niveles.append([*base, unidad, *detalle["totales"][metrica]])
            if metrica in SECTORIALES.values():
                for scian, serie in detalle["sectores"][metrica].items():
                    sectores.append([*base, scian, SECTORES[scian], unidad, *serie])
    for hoja, anchuras, pane in (
        (niveles, [23, 13, 32, 32, 35], "F2"),
        (sectores, [23, 13, 32, 32, 12, 44, 35], "H2"),
    ):
        style_sheet(hoja, anchuras)
        hoja.freeze_panes = pane
        for idx in range(len(anchuras) + 1, hoja.max_column + 1):
            hoja.column_dimensions[hoja.cell(1, idx).column_letter].width = 17

    anual = panel["contrataciones"]
    seed = anual["historico_inicial"]
    hoja = book.create_sheet("Contrataciones")
    hoja.append(
        [
            "Ejercicio",
            "Territorio",
            "Unidad",
            *PROCEDIMIENTOS,
            "% licitación del total",
            "Cobertura",
            "Control de suma",
            "Fuente",
            "Fecha de consulta",
            "SHA-256 del tabulado",
        ]
    )
    for year, geos in sorted(seed["ejercicios"].items()):
        for k, nombre in ((geo, entity["nombre"]), ("00", "Gobiernos estatales")):
            for tipo, registro in geos[k].items():
                _fila_contratos(
                    hoja,
                    year,
                    nombre,
                    tipo,
                    registro,
                    seed["fuentes"][registro["fuente"]]["url"],
                )
    validados = anual.get("ejercicios_validados") or {
        str(anual["ejercicio"]): {
            "entidades": anual["entidades"],
            "fuente": panel["fuentes"]["cnge"],
            "fecha_consulta": panel["fecha_consulta"],
        }
    }
    for year, registro in sorted(validados.items()):
        for k, nombre in ((geo, entity["nombre"]), ("00", "Gobiernos estatales")):
            for tipo, vals in registro["entidades"][k].items():
                _fila_contratos(
                    hoja,
                    year,
                    nombre,
                    tipo,
                    {
                        "valores": vals,
                        "estatus": "Publicado",
                        "control_suma": "Validado",
                    },
                    registro["fuente"]["url"],
                    registro["fecha_consulta"],
                    registro["fuente"]["sha256"],
                )
    style_sheet(hoja, [14, 25, 21, 21, 21, 21, 21, 21, 21, 25, 20, 48, 20, 68])
    hoja.freeze_panes = "D2"
    fuentes = book.create_sheet("Fuentes INEGI")
    fuentes.append(["Recurso", "Fuente oficial", "SHA-256 / nota metodológica"])
    for key, source in panel["fuentes"].items():
        fuentes.append([key, source.get("url", source.get("origen")), source["sha256"]])
    fuentes.append(
        [
            "Cifras preliminares",
            ", ".join(map(periodo, datos["preliminares"])),
            "MEITEF y MTPTREF",
        ]
    )
    fuentes.append(["Cobertura CNGE", None, seed["cobertura"]])
    fuentes.append(
        [
            "Economía informal",
            None,
            "Los puestos son empleos remunerados. La tasa de informalidad laboral corresponde a la ENOE.",
        ]
    )
    style_sheet(fuentes, [28, 65, 95])


def _fila_contratos(hoja, year, nombre, tipo, registro, url, fecha=None, sha=None):
    vals = registro["valores"]
    cuota = porcentaje(vals[3], vals[0])
    hoja.append(
        [
            int(year),
            nombre,
            "Contratos" if tipo == "contratos" else "Pesos corrientes",
            *vals,
            None if cuota is None else cuota / 100,
            registro["estatus"],
            registro["control_suma"],
            url,
            fecha,
            sha,
        ]
    )
    hoja.cell(hoja.max_row, 9).number_format = "0.0%"
