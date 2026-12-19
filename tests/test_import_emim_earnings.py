import json
from zipfile import ZipFile

import pytest

from import_emim_earnings import import_edition


def september_snapshot(tmp_path):
    target = tmp_path / 'snapshot.json'
    monthly = {f'{2007 + i // 12}-{i % 12 + 1:02d}': [100.0, 'Cifras definitivas']
               for i in range(237)}
    target.write_text(json.dumps({'mensual': monthly, 'serie': 'I_J001A_RP', 'actividad': '31-33'}))
    return target


def archive(tmp_path, monthly, unit='Índice Base 2018 = 100'):
    path = tmp_path / 'emim.zip'
    with ZipFile(path, 'w') as z:
        z.writestr('diccionario_de_datos/diccionario_de_datos_tr_indice_mensual_nac_2007_2026.csv',
                   f'COLUMNA,UNIDAD_MEDIDA\nI_J001A_RP,{unit}\n')
        lines = ['CODIGO_ACTIVIDAD,ANIO,MES,I_J001A_RP,ESTATUS']
        for period, (value, status) in monthly:
            year, month = period.split('-')
            lines.append(f'31-33,{year},{month},{value},{status}')
        z.writestr('conjunto_de_datos/tr_indice_tot_mensual_nac_2007_2026.csv', '\n'.join(lines))
    return path


def test_full_vintage_revises_previous_month_and_adds_new_month(tmp_path):
    target = september_snapshot(tmp_path)
    points = json.loads(target.read_bytes())['mensual']
    points.update({'2026-09': [117.5, 'Cifras revisadas'], '2026-10': [118.5, 'Cifras preliminares']})
    path = archive(tmp_path, points.items())
    assert import_edition(path, '2026-10', target)
    revised = json.loads(target.read_bytes())
    assert revised['mensual'] == points and revised['edicion'] == 'Octubre de 2026'
    assert not import_edition(path, '2026-10', target)


@pytest.mark.parametrize('problem', ['base', 'duplicate', 'gap', 'older', 'new_month_missing', 'status'])
def test_rejected_zip_preserves_snapshot(tmp_path, problem):
    target = september_snapshot(tmp_path)
    original = target.read_bytes()
    points = list(json.loads(original)['mensual'].items())
    if problem == 'duplicate':
        points.append(points[-1])
    elif problem == 'gap':
        del points[1]
    elif problem == 'older':
        points.pop()
    elif problem == 'status':
        points[-1][1][1] = 'Sin verificar'
    path = archive(tmp_path, points, 'Base 2020' if problem == 'base' else 'Índice Base 2018 = 100')
    through = {'older': '2026-08', 'new_month_missing': '2026-10'}.get(problem, '2026-09')
    with pytest.raises(ValueError):
        import_edition(path, through, target)
    assert target.read_bytes() == original
