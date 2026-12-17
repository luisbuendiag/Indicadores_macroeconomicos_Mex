"""Edición manual. Nunca incorporar el avance de ventas al reporte completo."""
import csv
import hashlib
import json
import os
from pathlib import Path
import tempfile
import openpyxl as xl
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Font, PatternFill
import matplotlib as mpl
from matplotlib.figure import Figure
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[1]
KEYS = ('venta', 'produccion', 'exportacion')
LABELS = ['Ventas internas', 'Producción', 'Exportaciones']
HEAD = ['Mes'] + LABELS + [label + ' · var. anual (%)' for label in LABELS]
GREEN, WINE = '1E5B4F', '781C3C'


def rows(data):
    months = data['meses']
    values = []
    for i, month in enumerate(sorted(months)):
        if month != f'{2005+i//12}-{i%12+1:02}':
            raise ValueError('Cobertura incompleta')
        levels = [months[month].get(k) for k in KEYS]
        if any(type(n) is not int or n <= 0 for n in levels):
            raise ValueError('Se requiere el reporte completo de las tres series')
        rates = [n/values[i-12][j+1]-1 if i >= 12 else None for j,n in enumerate(levels)]
        values.append([month,*levels,*rates])
    if len(values)<25:
        raise ValueError('Falta historia para comparar')
    return values


def sheet(path,table,links):
    book=xl.Workbook()
    ws=book.active
    ws.title='Vehículos'
    ws.append(HEAD)
    for row in table:
        ws.append(row[:4]+[None if v is None else 100*v for v in row[4:]])
    ws.freeze_panes='B2'
    ws.auto_filter.ref=ws.dimensions
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width= max(14,len(col[0].value)+3)
        for c in col:
            c.font=Font(name='Noto Sans',size=10,bold=c.row==1,color='FFFFFF' if c.row==1 else '173A32')
            if c.row==1:
                c.fill=PatternFill('solid',fgColor=GREEN)
            elif c.column>1:
                c.number_format='#,##0' if c.column<=4 else '0.0"%"'
    for col,unit,pos in [(2,'Vehículos','I2'),(5,'Variación anual (%)','I20')]:
        chart=LineChart()
        chart.add_data(Reference(ws,min_col=col,max_col=col+2,min_row=1,max_row=ws.max_row),titles_from_data=True)
        chart.set_categories(Reference(ws,min_col=1,min_row=2,max_row=ws.max_row))
        chart.title=unit+' · desde enero de 2005'
        for s,color in zip(chart.series,[GREEN,WINE,'856323']):
            s.graphicalProperties.line.solidFill=color
        ws.add_chart(chart,pos)
    src=book.create_sheet('Fuentes')
    src.append(['INEGI · RAIAVL','Reporte mensual completo. Cifras originales, unidades y variaciones en porcentaje.'])
    for label,link in zip(LABELS,links):
        src.append([label,link])
    src.column_dimensions['A'].width=25
    src.column_dimensions['B'].width=150
    book.save(path)


def note(path,table):
    font=ROOT/'assets/fonts/NotoSans.ttf'
    if font.exists():
        font_manager.fontManager.addfont(font)
    with mpl.rc_context({'font.family':'Noto Sans','pdf.fonttype':42}):
        fig=Figure(figsize=(8.5,11))
        def label(x,y,t,size=11,color=GREEN,bold=False):
            fig.text(x,y,t,fontsize=size,color='#'+color,weight='bold' if bold else 'normal')
        label(.08,.93,'SECRETARÍA DE ECONOMÍA',11,GREEN,True)
        label(.08,.87,'Vehículos ligeros en México',22,GREEN,True)
        period=table[-1][0]
        label(.08,.833,'Reporte mensual completo   /   '+period+'   /   Cifras originales',11,WINE)
        for i,name in enumerate(LABELS):
            y=.756-i*.223
            n,rate=table[-1][i+1],table[-1][i+4]
            label(.08,y,name,13,GREEN,True)
            label(.43,y,f'{n:,} unidades',12,'173A32')
            label(.72,y,f'{rate:+.1%} anual',11,WINE if rate<0 else GREEN,True)
            ax=fig.add_axes([.16,y-.143,.74,.112])
            ax.plot([r[i+1] for r in table[-24:]],color='#'+GREEN,linewidth=2)
            ticks=[0,6,12,18,23]
            ax.set_xticks(ticks,[table[j-24][0] for j in ticks])
            ax.yaxis.set_major_formatter('{x:,.0f}')
            ax.tick_params(labelsize=8,length=0,pad=5)
            ax.grid(axis='y',color='#DADFDA')
            ax.spines[:].set_visible(False)
        label(.08,.10,'Las ventas internas incluyen vehículos importados. La variación compara el mismo mes de un año antes.',8,'303B36')
        label(.08,.075,'Fuente: INEGI, Registro Administrativo de la Industria Automotriz de Vehículos Ligeros (RAIAVL).',8,'303B36')
        fig.savefig(path,metadata={'CreationDate':None})


def build(root):
    raw=(root/'data/raiavl.json').read_bytes()
    data=json.loads(raw)
    table=rows(data)
    links=[data['fuentes'][k]['url'] for k in KEYS]
    out=root/'downloads/raiavl'
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        d=Path(tmp)
        with (d/'RAIAVL.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            w.writerow(HEAD)
            for row in table:
                w.writerow(row[:4]+[None if v is None else round(v*100,8) for v in row[4:]])
        sheet(d/'RAIAVL.xlsx',table,links)
        note(d/'RAIAVL.pdf',table)
        hashes={p.suffix[1:]:hashlib.sha256(p.read_bytes()).hexdigest() for p in d.iterdir()}
        meta=dict(periodo=table[-1][0],filas=table[-24:],sha256=hashes)
        for p in d.iterdir():
            os.replace(p,out/p.name)
        (out/'edicion.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    build(ROOT)
