"""Extrae la ventana de la gráfica del ICC de una sola edición oficial del SIEC."""
import os
import csv
from datetime import timedelta
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path

from openpyxl import load_workbook


MONTHS = 'ene feb mar abr may jun jul ago sep oct nov dic'.split()


def extract(raw, period):
    end = date.fromisoformat(period + '-01')
    book = load_workbook(BytesIO(raw), read_only=True, data_only=True)
    try:
        sheet = book['SIEC-ENCO-ICC']
        rows = list(sheet.iter_rows(min_row=3, max_row=11, max_col=16, values_only=True))
    finally:
        book.close()
    if ('series desestacionalizadas del indicador de confianza del consumidor' not in str(rows[0][1]).lower()
            or rows[1][1] != 'Puntos' or str(rows[8][1]).lower() != 'indicador de confianza del consumidor'):
        raise ValueError('Serie, ajuste o unidad distintos de los esperados')
    points = []
    header_year = None
    for offset in range(13):
        col = 3 + offset
        year, month = divmod(end.year * 12 + end.month - 1 - 12 + offset, 12)
        if rows[6][col] is not None:
            header_year = rows[6][col]
        label = str(rows[7][col]).lower().strip().rstrip('.')
        if header_year != year or label != MONTHS[month]:
            raise ValueError('La ventana oficial no corresponde a los trece meses solicitados')
        value = rows[8][col]
        if type(value) not in (float, int) or not isfinite(value):
            raise ValueError('Nivel mensual ausente o ilegible')
        points.append({'periodo': f'{year:04d}-{month + 1:02d}', 'puntos': value})
    return {'serie': 'ICC desestacionalizado', 'unidad': 'Puntos',
            'sha256_xlsx': sha256(raw).hexdigest(), 'observaciones': points}



def read_edition(day):
    period = (day.replace(day=1) - timedelta(days=1)).strftime('%Y-%m')
    url = ('https://www.inegi.org.mx/contenidos/saladeprensa/boletines/'
           f'{day:%Y}/enco/icc{day:%Y_%m}.xlsx')
    with urlopen(url, timeout=15) as response:
        raw = response.read(5000000)
    data = extract(raw, period)
    levels = [r['puntos'] for r in data['observaciones']]
    data.update(periodo=period, fuente=url, nivel=round(levels[-1], 1),
                mensual=round(levels[-1]-levels[-2], 1),
                anual=round(levels[-1]-levels[0], 1))
    return data


def products(data, folder, font):
    from matplotlib.figure import Figure
    from matplotlib.font_manager import FontProperties
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.chart import LineChart, Reference
    green, wine = '006341', '691C32'
    obs = data['observaciones']
    labels = [r['periodo'] for r in obs]
    levels = [r['puntos'] for r in obs]
    rows = [('Periodo', 'ICC (puntos)', 'Cambio mensual (puntos)', 'Cambio anual (puntos)')]
    for i, value in enumerate(levels):
        rows.append((labels[i], value, round(value-levels[i-1], 1) if i else None,
                     data['anual'] if i == 12 else None))
    with (folder/'ICC.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        csv.writer(stream).writerows(rows)
    book = Workbook()
    sheet = book.active
    sheet.title = 'ICC desestacionalizado'
    for row in rows:
        sheet.append(row)
    for col in 'ABCD':
        sheet.column_dimensions[col].width = 29
    for row in sheet:
        for cell in row:
            head = cell.row == 1
            cell.font = Font(name='Noto Sans', size=10, bold=head,
                             color='FFFFFF' if head else wine if isinstance(cell.value,float) and cell.value < 0 else green)
            if head:
                cell.fill = PatternFill('solid', fgColor=green)
            elif cell.column > 1:
                cell.number_format = '0.0'
    sheet.freeze_panes = 'B2'
    sheet['A16'] = 'INEGI y Banco de México · ENCO · Serie desestacionalizada'
    sheet['A17'] = data['fuente']
    sheet['A17'].hyperlink = data['fuente']
    chart = LineChart()
    chart.title = 'Confianza del consumidor · Puntos'
    chart.add_data(Reference(sheet,min_col=2,min_row=1,max_row=14), titles_from_data=True)
    chart.set_categories(Reference(sheet,min_col=1,min_row=2,max_row=14))
    chart.series[0].graphicalProperties.line.solidFill = green
    chart.legend = None
    chart.width = 21
    sheet.add_chart(chart, 'A19')
    book.save(folder/'ICC.xlsx')
    fig = Figure(figsize=(8.5, 11))
    fp = FontProperties(fname=str(font))
    def label(x,y,text,size,color='202D2A'):
        fig.text(x,y,text,fontproperties=fp,fontsize=size,color='#'+color)
    label(.09,.92,'SECRETARÍA DE ECONOMÍA                                     INDUSTRIA Y COMERCIO',10,green)
    label(.09,.83,'Confianza del consumidor',24,green)
    label(.09,.79,f"{labels[-1]}   ·   Serie desestacionalizada   ·   Puntos",12)
    for x,title,key in zip([.09,.37,.66],['Indicador','Cambio mensual','Cambio anual'],['nivel','mensual','anual']):
        label(x,.715,title,11)
        v = data[key]
        label(x,.66,format(v,'.1f' if key=='nivel' else '+.1f'),22,wine if v < 0 else green)
    ax = fig.subplots()
    ax.set_position([.14,.32,.74,.26])
    ax.plot(range(13),levels,color='#'+green,marker='o',lw=2)
    ax.set_xticks(range(0,13,2),labels[::2],rotation=30,ha='right')
    ax.spines[:].set_visible(False)
    ax.grid(axis='y',alpha=.25)
    ax.tick_params(length=0,pad=8)
    for tick in ax.get_xticklabels()+ax.get_yticklabels():
        tick.set_fontproperties(fp)
    label(.09,.19,'Los cambios se calculan con niveles sin redondear y se expresan en puntos.',10)
    label(.09,.12,'Fuente: INEGI y Banco de México. Encuesta Nacional sobre Confianza del Consumidor.',9,green)
    label(.09,.09,data['fuente'],8)
    fig.savefig(folder/'ICC.pdf',metadata={'CreationDate': None})


def refresh(root, day):
    target = root/'data'/'enco_se.json'
    output = root/'downloads'/'enco'
    previous = json.loads(target.read_text('utf-8')) if target.exists() else {}
    try:
        data = read_edition(day)
    except Exception:
        if previous or day.day > 12:
            raise
        data = read_edition(day.replace(day=1)-timedelta(days=1))
    if previous.get('periodo','') > data['periodo']:
        raise ValueError('No se permite retroceder de periodo')
    if previous == data and all((output/name).is_file() for name in ('ICC.xlsx','ICC.csv','ICC.pdf')):
        return
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)
        # ENCO corre antes de instalar Noto Sans para las notas de Word.
        # Evitar que esos procesos hereden un catálogo de fuentes incompleto.
        with TemporaryDirectory(prefix='enco-mpl-') as cache:
            prior = os.environ.get('MPLCONFIGDIR')
            os.environ['MPLCONFIGDIR'] = cache
            try:
                products(data,stage,root/'assets/fonts/NotoSans.ttf')
            finally:
                if prior is None:
                    os.environ.pop('MPLCONFIGDIR', None)
                else:
                    os.environ['MPLCONFIGDIR'] = prior
        for item in stage.iterdir():
            item.replace(output/item.name)
    target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
