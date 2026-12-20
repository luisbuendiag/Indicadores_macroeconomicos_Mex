"""Importa una edición completa del ZIP oficial de EMIM descargado por el operador."""
import argparse
import csv
from datetime import date
from hashlib import sha256
import io
from itertools import groupby
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

TARGET = Path(__file__).resolve().parents[1] / 'config/emim_remuneraciones.json'
MONTHS = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()


def month_label(ym):
    year, month = map(int, ym.split('-'))
    return f'{MONTHS[month - 1]} de {year}'


def csv_rows(content):
    return csv.DictReader(io.StringIO(content.decode('utf-8-sig'), newline=''))


def import_edition(archive, through, target=TARGET):
    end = date.fromisoformat(through + '-01')
    current = json.loads(target.read_bytes())
    series = current['serie']
    member = f'conjunto_de_datos/tr_indice_tot_mensual_nac_2007_{end.year}.csv'
    dictionary = f'diccionario_de_datos/diccionario_de_datos_tr_indice_mensual_nac_2007_{end.year}.csv'
    with ZipFile(archive) as z:
        for name in (member, dictionary):
            if z.namelist().count(name) != 1:
                raise ValueError(f'Falta el archivo único {name}')
        units = [r['UNIDAD_MEDIDA'] for r in csv_rows(z.read(dictionary)) if r['COLUMNA'] == series]
        if units != ['Índice Base 2018 = 100']:
            raise ValueError(f'Definición o unidad inesperada para {series}')
        content = z.read(member)

    monthly = {}
    for row in csv_rows(content):
        if row['CODIGO_ACTIVIDAD'] != current['actividad']:
            continue
        ym = date(int(row['ANIO']), int(row['MES']), 1).isoformat()[:7]
        value, status = float(row[series]), row['ESTATUS'].strip()
        if ym in monthly or not math.isfinite(value) or value <= 0:
            raise ValueError(f'Mes duplicado o índice inválido en {ym}')
        if status not in ('Cifras definitivas', 'Cifras revisadas', 'Cifras preliminares'):
            raise ValueError(f'Estatus desconocido en {ym}')
        monthly[ym] = [value, status]
    dates = sorted(monthly)
    count = (end.year - 2007) * 12 + end.month
    if (not dates or dates[0] != '2007-01' or dates[-1] != through or len(dates) != count
            or not current['mensual'].keys() <= monthly.keys()):
        raise ValueError('La serie presenta huecos, retrocede o no llega al corte solicitado')

    spans = []
    for status, months in groupby(dates, key=lambda ym: monthly[ym][1]):
        group = list(months)
        period = month_label(group[0])
        if len(group) > 1:
            period += ' a ' + month_label(group[-1])
        spans.append(f'{status} ({period})')
    edition = month_label(through)
    updated = dict(current, archivo=member, sha256_csv=sha256(content).hexdigest(),
                   edicion=edition.capitalize(), mensual={m: monthly[m] for m in dates},
                   nota=(f'Remuneraciones medias reales por persona. INEGI, EMIM serie 2018, '
                         f'{series}, total nacional 31-33. Enero de 2007 a {edition}. '
                         + '. '.join(spans) + '. Tasas ajustadas disponibles desde noviembre de 2024.'))
    # Una importación repetida no cambia la redacción de una edición ya verificada.
    if all(updated[k] == current.get(k) for k in ('archivo', 'sha256_csv', 'edicion', 'mensual')):
        return False
    with NamedTemporaryFile(mode='w', dir=target.parent, encoding='utf-8', delete=False) as tmp:
        json.dump(updated, tmp, ensure_ascii=False, indent=2)
        tmp.write('\n')
    Path(tmp.name).replace(target)
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('periodo', help='Último mes oficial esperado (AAAA-MM)')
    args = parser.parse_args()
    print('Edición actualizada' if import_edition(args.zip, args.periodo) else 'Edición ya verificada')
