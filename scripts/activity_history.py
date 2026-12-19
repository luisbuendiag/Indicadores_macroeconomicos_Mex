"""Completa los históricos de actividad con series de la misma base y ajuste."""
import json
from pathlib import Path

from sources import banxico_sie, inegi


def by_month(rows):
    return {ym: row['values'] for row in rows
            if (ym := inegi.label_to_ym(row['period']))}


def value_at(rows, period, column):
    values = rows.get(period, [])
    return values[column] if column < len(values) else None


def growth(current, previous):
    return round(current / previous - 1, 6) if current is not None and previous else None


def revise_eopibt(indicators):
    """Para trimestres anteriores a la estimación vigente, usa el PIBT revisado."""
    pib = indicators.get('PIB', {})
    history = by_month(indicators.get('PIBSEC', {}).get('observations', []))
    latest = inegi.label_to_ym(pib.get('last_observation') or '')
    if not latest:
        return
    for row in pib.get('observations', []):
        ym = inegi.label_to_ym(row['period'])
        if not ym or ym > latest:
            continue
        values = row['values']
        values.extend([None] * max(0, 5 - len(values)))
        if ym == latest:
            if ym.endswith('-01') and values[4] is None:
                values[4] = values[2]
            continue
        if not all(value_at(history, ym, k) is not None for k in (6, 7, 12)):
            continue
        if row["period"].endswith(" P"):
            pib.setdefault("estimaciones_previas", {}).setdefault(ym, {
                "period": row["period"], "values": list(values)
            })
        row['period'] = inegi.ym_to_label(ym, 4)
        for index, source in ((0, 6), (1, 7), (2, 12)):
            updated = value_at(history, ym, source)
            if updated is not None:
                values[index] = updated
        year, month = map(int, ym.split('-'))
        current = [value_at(history, f'{year:04d}-{m:02d}', 5) for m in range(1, month + 1, 3)]
        previous = [value_at(history, f'{year - 1:04d}-{m:02d}', 5) for m in range(1, month + 1, 3)]
        if None not in current and None not in previous:
            accumulated = growth(sum(current), sum(previous))
            if accumulated is not None:
                values[4] = accumulated


def fill_imai_history(ind):
    """Deriva las tasas faltantes solo del índice del mismo tipo de serie."""
    rows = by_month(ind.get('observations', []))
    columns = [(1, 0, 1), (2, 0, 12), (4, 3, 12)]
    columns += [(10 + offset, 6 + offset, 12) for offset in range(4)]
    columns += [(14 + offset, 6 + offset, 1) for offset in range(4)]
    for ym, values in rows.items():
        values.extend([None] * max(0, 18 - len(values)))
        for target, base, lag in columns:
            if values[target] is None:
                previous = inegi._ym_minus_months(ym, lag)
                values[target] = growth(values[base], value_at(rows, previous, base))


def fill_igae_history(ind, warnings):
    rows = by_month(ind.get('observations', []))
    def missing(values, col):
        return len(values) <= col or values[col] is None

    if not any((ym >= '1993-02' and missing(row, 1)) or
               (ym >= '1994-01' and missing(row, 9)) for ym, row in rows.items()):
        return
    try:
        levels = banxico_sie.igae_adjusted_levels(warnings)
    except (OSError, ValueError, IndexError, KeyError, TypeError):
        warnings.append("IGAE: no se pudo validar CR376. Se conserva la serie disponible.")
        return
    if not levels:
        return
    sources = ind.setdefault('anual_desest_sie', {})
    for ym, values in rows.items():
        values.extend([None] * max(0, 10 - len(values)))
        for column, lag in ((1, 1), (9, 12)):
            if values[column] is not None:
                continue
            prior = inegi._ym_minus_months(ym, lag)
            rate = growth(levels.get(ym), levels.get(prior))
            if rate is not None:
                values[column] = rate
                ind.setdefault("tasas_derivadas_cr376", {}).setdefault(ym, {})[str(column)] = rate
                if column == 9:
                    sources[ym] = rate


def apply_emim_earnings(ind):
    """Mantiene el índice original y su estatus en una sola edición de datos abiertos."""
    if not ind or not ind.get('observations'):
        return
    source = Path(__file__).resolve().parents[1] / 'config/emim_remuneraciones.json'
    history = json.loads(source.read_text(encoding='utf-8'))
    monthly = history.pop('mensual')
    through = max(monthly)
    latest = inegi.label_to_ym(ind.get('last_observation') or '')
    bulletin_month = inegi.label_to_ym(ind.get('periodo_boletin') or '')
    provisional_latest = False
    for row in ind['observations']:
        ym = inegi.label_to_ym(row['period'])
        point = monthly.get(ym)
        row.pop('fuente_remuneraciones', None)
        row.pop('edicion_remuneraciones', None)
        if point is not None:
            previous = row["values"][15]
            if previous is not None and previous != point[0]:
                ind.setdefault("remuneraciones_previas", {}).setdefault(ym, previous)
            row['values'][15], row['estatus_remuneraciones'] = point
        elif ym and ym > through and row['values'][15] is not None:
            row['estatus_remuneraciones'] = 'Boletín (preliminar)'
            row['edicion_remuneraciones'] = row['period']
            if ym == bulletin_month and ind.get('boletin_validado'):
                row['fuente_remuneraciones'] = ind.get('url_boletin_oficial')
                if number := ind.get('numero_boletin'):
                    row['edicion_remuneraciones'] = f'{row["period"]} · boletín {number}'
            provisional_latest |= ym == latest
        else:
            # No borrar una observación ajena a la cobertura del archivo.
            row['estatus_remuneraciones'] = None
    if latest and latest > through:
        period = ind['last_observation']
        notice = (f' Para {period}, el índice proviene del boletín y es preliminar.'
                  if provisional_latest else f' Para {period}, el índice aún no está disponible.')
        history['nota'] += notice + f" Los datos abiertos de remuneraciones llegan a {history['edicion'].lower()}."
    ind['historico_remuneraciones'] = history
