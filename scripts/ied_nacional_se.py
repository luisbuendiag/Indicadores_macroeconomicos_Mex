"""Conciliación independiente de acumulados TI_OR, sin empalmar publicaciones."""
import math


def comparar(data, indicador):
    if data.get("variant") != "originalmente_publicadas":
        return None
    serie = {}
    for row in data["periods"]:
        clave = row["year"], row["quarter"]
        c = row["components"]
        if (clave in serie or clave[1] not in range(1, 5) or
                set(c) != {"Nuevas inversiones", "Reinversión de utilidades", "Cuentas entre compañías"} or
                not math.isclose(sum(c.values()), row["total"], abs_tol=0.00001, rel_tol=0)):
            raise ValueError(f"Revisar componentes o periodo TI_OR {clave}")
        serie[clave] = row["total"]
    if not serie:
        return None
    y, q = max(serie)
    if indicador["last_observation"] not in (f"{q}T-{y%100:02}", f"{q}T-{y}"):
        return None
    total, base = serie[y, q], serie.get((y-1, q))
    if abs(total - indicador["metrics"]["kpi"]["ultimoRaw"]) > 0.5 or not base or base <= 0:
        return None
    return (f"El registro original TI_OR de la Secretaría de Economía reporta {total:,.3f} millones de dólares "
            f"frente a {base:,.3f} en el mismo lapso de {y-1} ({total/base-1:+.2%} anual).")
