"""Excel históricos: un mismo modelo para el libro general y los individuales.

No descarga fuentes ni cambia observaciones. Publica un conjunto validado, sin
resúmenes narrativos, y conserva los productos vigentes ante un fallo.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
import hashlib
import io
import json
import math
import os
import re
import shutil
import tempfile
import zipfile
import xml.etree.ElementTree as ET

import openpyxl
from openpyxl.chart import LineChart, BarChart, Reference, Series
from openpyxl.chart.axis import ChartLines
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.axis import DateAxis
from openpyxl.chart.series import SeriesLabel
from openpyxl.chart.data_source import StrRef, StrData, StrVal
from openpyxl.chart.text import RichText
from openpyxl.drawing.text import CharacterProperties, Font as DrawingFont, Paragraph, ParagraphProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.workbook.properties import CalcProperties

import lib_data as L
from lib_kpicfg import get_cfg  # compatibilidad con consumidores existentes
from excel_layout import SHEETS, DERIVED, EXCLUDED, NOTES

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / 'downloads'
IND_DIR = OUT_DIR / 'indicadores'
OUT_XLSX = OUT_DIR / 'Indicadores_Macroeconomicos_Mexico_Actualizado.xlsx'
FONT = 'Noto Sans'
INK = '161A1D'
GREEN = '1E5B4F'
SIGLA = {'PIBSEC':'PIBT', 'DESOCUP':'ENOE', 'CONSUMO':'IMCP', 'TIPOCAMBIO':'FIX'}
CHARTS = {
 'IMCP_revisado': [[0],[1,2]],
 'PIB': [[0],[1,2]], 'PIBSEC': [[5],[6,7]], 'SIC': [[0],[1]], 'IGAE': [[0],[1,2]],
 'IMAI': [[0],[1,2]], 'IMOAM': [[0,1,2],[3,4,5]], 'IOAE': [[0,1,2],[3]],
 'EMIM': [[0],[3,4]], 'EMOE': [[0],[3,4,5,6]], 'DESOCUP': [[0,3],[5]],
 'INPC': [[2,5],[16,17]], 'INPP': [[0,4],[2,6]], 'CONSUMO': [[0],[1,2]],
 'IMFBCF': [[0,3,6],[1,2]], 'BCMM': [[0,1],[2]], 'IED': [[0],[1,2,3]],
 'TIPOCAMBIO': [[0]], 'TASA': [[0]], 'RESERVAS': [[0],[1]], 'REMESAS': [[0],[1]],
}


def _period_date(value: str | date) -> date:
    if isinstance(value, datetime): return value.date()
    if isinstance(value, date): return value
    text = str(value).strip()
    if re.fullmatch(r'\d{4}-\d{2}', text):
        return date.fromisoformat(text+'-01')
    try: return date.fromisoformat(text[:10])
    except ValueError: pass
    q = re.match(r'([1-4])T[- ](\d{2}|\d{4})(?:\s|$)', text)
    if q:
        y = int(q[2]); y = y + (1900 if y >= 70 else 2000) if y < 100 else y
        return date(y, (int(q[1])-1)*3+1, 1)
    months = {'ene':1,'feb':2,'mar':3,'abr':4,'may':5,'jun':6,'jul':7,'ago':8,'sep':9,'oct':10,'nov':11,'dic':12}
    m = re.match(r'([A-Za-z]{3})\s+(\d{2}|\d{4})(?:\s|$)', text)
    if m and m[1].lower() in months:
        y = int(m[2]); y = y + (1900 if y >= 70 else 2000) if y < 100 else y
        return date(y, months[m[1].lower()], 1)
    raise ValueError(f'Periodo no reconocido: {value!r}')


def _xl_fmt(fmt):
    return {'pct-frac':'0.0%', 'pct-raw':'0.0"%"', 'idx':'#,##0.0', 'emoe':'0.00',
            'usd':'#,##0.0', 'num':'#,##0', 'fx':'0.0000', 'pp':'0.000" p.p."',
            'text':'@', 'bill':'#,##0.0', 'mdd':'#,##0.0', 'mdd-signed':'+#,##0.0;-#,##0.0;0.0'}.get(fmt, '#,##0.0')


def _shift(d, months):
    y,m = divmod(d.year*12+d.month-1-months,12)
    return date(y,m+1,1)


def _number(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def _records(ind):
    records={}
    for observation in ind.get('observations',[]):
        d=_period_date(observation['period'])
        if d in records: raise ValueError(f"{ind['key']}: periodo duplicado {d}")
        records[d]=observation
    return dict(sorted(records.items()))


def _recipe(key, index, d, records):
    rule=DERIVED.get(key,{}).get(index)
    if not rule: return None
    source,lag,operation=rule
    def val(day):
        v=records.get(day,{}).get('values',[])
        return v[source] if source<len(v) else None
    previous=_shift(d,lag)
    if _number(val(d)) and _number(val(previous)) and (operation=='diff' or val(previous)>0):
        return (source,[d],[previous],operation)
    return None


def _text_properties(size=10):
    return RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=CharacterProperties(
        latin=DrawingFont(typeface=FONT),sz=size*100,solidFill='4C5650')))])


class Model:
    def __init__(self):
        self.wb=openpyxl.Workbook(); self.wb.remove(self.wb.active)
        self.wb.calculation=CalcProperties(calcId=191029,fullCalcOnLoad=True,forceFullCalc=True,calcMode='auto')
        self.coords={}; self.headers={}; self.pending=[]; self.coverage=[]; self.chart_plans=[]
        self.numeric_sources=0; self.formulas=0; self.table_id=0

    def sheet(self,name,ind,frequency=None,*,method_note=None):
        ws=self.wb.create_sheet(name)
        ws.sheet_view.showGridLines=False; ws.sheet_view.zoomScale=90
        ws.freeze_panes=None
        ws.column_dimensions['A'].width=17
        for c in range(2,7): ws.column_dimensions[letter(c)].width=23
        ws.column_dimensions['G'].width=3
        for c in range(8,15): ws.column_dimensions[letter(c)].width=11
        for r in (1,2,3,4,5): ws.merge_cells(start_row=r,start_column=1,end_row=r,end_column=6)
        ws['A1']=ind.get('nombre',ind['key']); ws['A1'].font=Font(name=FONT,size=14,bold=True,color=INK)
        ws.row_dimensions[1].height=42
        source=ind.get('fuente',{}); source_name=source.get('nombre') or 'Fuente oficial'
        ws['A3']=f"Fuente: {source_name}"
        url=source.get('link') or ind.get('url_fuente_oficial') or ind.get('url_boletin_oficial')
        if url: ws['A3'].hyperlink=url
        pub=ind.get('fecha_publicacion') or ind.get('fecha_publicacion_oficial')
        consult=ind.get('fecha_consulta') or ind.get('last_checked') or ind.get('last_updated') or ''
        unit=ind.get('unidad','')
        if ind['key']=='DESOCUP':unit='Personas' if frequency=='Trimestral' else 'Porcentaje'
        if ind['key']=='PIBSEC':unit='Porcentaje' if name=='Variaciones' else 'Millones de pesos de 2018' if name=='Niveles' else 'Millones de pesos de 2018 y porcentaje, según bloque'
        ws['A2']=f"Frecuencia: {frequency or ind.get('frecuencia','')}   Unidad: {unit}"
        ws['A4']=f"Consulta: {consult}"+(f"   Última edición: {pub}" if pub else '')
        ws['A5']=method_note if method_note is not None else NOTES.get(ind['key'],'')
        earnings = ind.get('historico_remuneraciones')
        if earnings:
            ws['A5'] = earnings['nota']
            ws['A5'].hyperlink = earnings['fuente']
        for r in (2,3,4,5):
            ws.cell(r,1).font=Font(name=FONT,size=9,color='4C5650')
            ws.row_dimensions[r].height=30 if ws.cell(r,1).value else 8
        if earnings:
            ws.row_dimensions[5].height = 86
        for row in ws.iter_rows(min_row=1,max_row=5):
            for cell in row: cell.alignment=Alignment(vertical='center',wrap_text=True)
        ws.print_options.horizontalCentered=False
        ws.sheet_properties.pageSetUpPr.fitToPage=True
        ws.page_setup.orientation='landscape'; ws.page_setup.paperSize=ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth=1; ws.page_setup.fitToHeight=0
        return ws

    def block(self,ws,ind,title,indices,row,records=None,columns=None,register=True):
        key=ind['key']; records=records if records is not None else _records(ind)
        by_index={c['index']:c for c in (columns or ind['columns'])}
        indices=[i for i in indices if i in by_index]
        # Cuatro variables por bloque para evitar tablas de 40 columnas.
        for offset in range(0,len(indices),4):
            ids=indices[offset:offset+4]
            data=[]
            for d,o in records.items():
                vals=o.get('values',[])
                values=[vals[i] if i<len(vals) else None for i in ids]
                recipes=[_recipe(key,i,d,records) if v is None else None for i,v in zip(ids,values)] if register else [None]*len(ids)
                if any(v is not None for v in values) or any(recipes): data.append((d,o,values,recipes))
            if not data: continue
            block_title=title+(f' ({offset//4+1})' if len(indices)>4 else '')
            ws.merge_cells(start_row=row,start_column=1,end_row=row,end_column=6)
            ws.cell(row,1,block_title).font=Font(name=FONT,size=11,bold=True,color=INK)
            ws.cell(row,1).alignment=Alignment(wrap_text=True,vertical='center'); ws.row_dimensions[row].height=32
            meta_row=row+1
            # Cobertura por serie, registrada fuera del libro descargable.
            coverage=[]
            for i in ids:
                dates=[d for d,o,values,recipes in data if (o.get('values',[None]*(i+1))+[None]*(i+1))[i] is not None]
                if dates:
                    coverage.append({'key':key,'sheet':ws.title,'column':i,'label':by_index[i]['label'],
                                     'first':dates[0].isoformat(),'last':dates[-1].isoformat(),'count':len(dates)})
            self.coverage.extend(coverage)
            ws.merge_cells(start_row=meta_row,start_column=1,end_row=meta_row,end_column=6)
            meta=f"{data[0][0].isoformat()} a {data[-1][0].isoformat()}"
            if any(any(x[3]) for x in data): meta+='   Las celdas con fórmula calculan tasas desde los niveles de esta misma serie.'
            ws.cell(meta_row,1,meta).font=Font(name=FONT,size=9,color='58615B')
            ws.cell(meta_row,1).alignment=Alignment(wrap_text=True,vertical='center');ws.row_dimensions[meta_row].height=28
            header=meta_row+1
            status=any(re.search(r'\s[PR]$',o['period']) for _,o,_,_ in data)
            labels=['Periodo']+[by_index[i]['label'] for i in ids]+(['Carácter publicado'] if status else [])
            earnings_status = key == 'EMIM' and 15 in ids and ind.get('historico_remuneraciones')
            if earnings_status:
                labels.append('Estatus del índice de remuneraciones')
            for c,label in enumerate(labels,1):
                cell=ws.cell(header,c,label);cell.font=Font(name=FONT,size=10,bold=True,color=INK)
                cell.fill=PatternFill('solid',fgColor='EBEEEB')
                cell.alignment=Alignment(vertical='center',wrap_text=True)
                cell.border=Border(bottom=Side(style='thin',color='CCD2CD'))
            ws.row_dimensions[header].height=44
            for n,(d,o,values,recipes) in enumerate(data,header+1):
                period=ws.cell(n,1,d)
                quarterly='trimestral' in (ind.get('_excel_frequency') or ind.get('frecuencia','')).lower() and key!='DESOCUP'
                if key=='DESOCUP' and ws.title.endswith('Población ocupada'): quarterly=True
                period.number_format=('yyyy' if ind.get('_excel_frequency','').startswith('Anual') else f'"{(d.month-1)//3+1}T "yyyy' if quarterly else 'yyyy-mm-dd' if key in ('TIPOCAMBIO','TASA','RESERVAS') or re.match(r'\d{4}-\d{2}-\d{2}',o['period']) else 'mmm yyyy')
                for c,(i,value,recipe) in enumerate(zip(ids,values,recipes),2):
                    if value is not None and by_index[i].get('fmt')!='text' and not _number(value):
                        raise ValueError(f'{key}: valor no numérico en {by_index[i]["label"]}, {d}')
                    cell=ws.cell(n,c,value)
                    if by_index[i].get('fmt')=='text' and value and re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(value)):
                        cell.value=date.fromisoformat(value);cell.number_format='yyyy-mm-dd'
                    elif by_index[i].get('fmt')=='text' and str(value).startswith('https://'):
                        cell.hyperlink=value;cell.value='Comunicado oficial'
                    else:
                        cell.number_format=_xl_fmt(by_index[i].get('fmt'))
                        if key.startswith('TASA') and by_index[i].get('fmt')=='pct-raw':cell.number_format='0.00"%"'
                    if _number(value): self.numeric_sources+=1
                    if register:
                        self.coords[(key,i,d)]=(ws.title,cell.coordinate)
                        self.headers[(key,i)]=(ws.title,ws.cell(header,c).coordinate)
                        if recipe: self.pending.append((cell,key,recipe))
                if status:
                    m=re.search(r'\s([PR])$',o['period'])
                    ws.cell(n,len(ids)+2,{'P':'Preliminar','R':'Revisado'}[m[1]] if m else None)
                if earnings_status:
                    ws.cell(n,len(labels),o.get('estatus_remuneraciones'))
                for cell in ws[n][:len(labels)]:
                    cell.font=Font(name=FONT,size=10,color=INK)
                    cell.alignment=Alignment(vertical='center',horizontal='left' if cell.column==1 else 'right')
                ws.row_dimensions[n].height=18
            self.table_id+=1
            table=Table(displayName=f'Serie{self.table_id}',ref=f'A{header}:{letter(len(labels))}{header+len(data)}')
            table.tableStyleInfo=TableStyleInfo(name='TableStyleLight1',showRowStripes=False,showColumnStripes=False)
            ws.add_table(table)
            row=header+len(data)+4
        return row

    def finish_formulas(self):
        def ref(key,index,d):
            s,c=self.coords[(key,index,d)];return f"'{s.replace(chr(39),chr(39)*2)}'!{c}"
        for cell,key,(source,current,previous,operation) in self.pending:
            keys=[(key,source,d) for d in current+previous]
            if not all(k in self.coords for k in keys): continue
            cur=[ref(key,source,d) for d in current]; prev=[ref(key,source,d) for d in previous]
            a=f"SUM({','.join(cur)})" if len(cur)>1 else cur[0]
            b=f"SUM({','.join(prev)})" if len(prev)>1 else prev[0]
            check=','.join(cur+prev)
            if operation=='diff': result=f'{a}-{b}';valid=f'COUNT({check})={len(keys)}'
            else:
                result=f'({a}/{b}-1)'+('*100' if operation=='pct-raw' else '')
                valid=f'AND(COUNT({check})={len(keys)},{b}>0)'
            cell.value=f'=IF({valid},{result},"")';self.formulas+=1

    def chart(self,key,columns,ws,anchor,frequency):
        maps=[{d:coord for (k,i,d),coord in self.coords.items() if k==key and i==col} for col in columns]
        if any(not m for m in maps): return False
        dates=sorted(set.intersection(*(set(m) for m in maps)))
        if len(dates)<2:return False
        count=260 if frequency=='Diaria' else 156 if frequency=='Semanal' else 40 if frequency=='Trimestral' else 60
        dates=dates[-count:]
        # Un dato aislado no es una tendencia. Evitar líneas vacías y falsos históricos.
        for m in maps:
            populated=[self.wb[m[d][0]][m[d][1]] for d in dates]
            if sum(_number(c.value) or c.data_type=='f' for c in populated)<2:return False
        for m in maps:
            rows=[openpyxl.utils.cell.coordinate_from_string(m[d][1])[1] for d in dates]
            if rows!=list(range(rows[0],rows[-1]+1)):return False
        bar=(key=='PIB' and columns==[0]) or (key=='RESERVAS' and columns==[1]) or (key=='IED' and columns==[1,2,3]) or (key=='PIBSEC' and columns==[6,7])
        chart=BarChart() if bar else LineChart()
        chart.width=21;chart.height=11
        if bar:
            chart.type='col';chart.grouping='clustered';chart.overlap=0;chart.gapWidth=65
        chart.graphical_properties=GraphicalProperties(solidFill='FFFFFF',ln=GraphicalProperties().ln)
        chart.graphical_properties.line.noFill=True
        first_sheet,first_cell=maps[0][dates[0]];last_cell=maps[0][dates[-1]][1]
        fr=openpyxl.utils.cell.coordinate_from_string(first_cell)[1];lr=openpyxl.utils.cell.coordinate_from_string(last_cell)[1]
        cols={c['index']:c for c in self._indicators[key]['columns']}
        labels=[cols[c]['label'] for c in columns]
        titles={('EMIM',(3,4)):'Producción manufacturera: variaciones',('EMOE',(3,4,5,6)):'Confianza empresarial por sector',
                ('IGAE',(1,2)):'Actividad económica: variaciones',('IMFBCF',(1,2)):'Inversión fija: variaciones',
                ('INPC',(16,17)):'Incidencias en la inflación mensual',('INPP',(0,4)):'Precios al productor: índices',
                ('INPP',(2,6)):'Precios al productor: variación anual',
                ('PIB',(0,)):'PIB oportuno: variación trimestral',('PIB',(1,2)):'PIB oportuno: variación anual',
                ('PIBSEC',(5,)):'PIB a precios constantes',('PIBSEC',(6,7)):'PIB: variaciones trimestral y anual',
                ('INPC',(2,5)):'Inflación anual: general y subyacente',('IMFBCF',(0,3,6)):'Inversión fija: total y componentes',
                ('BCMM',(0,1)):'Exportaciones e importaciones',('BCMM',(2,)):'Saldo comercial',
                ('CONSUMO',(1,2)):'Consumo privado: variaciones',('IMAI',(1,2)):'Actividad industrial: variaciones',
                ('IED',(1,2,3)):'IED por tipo de inversión',('DESOCUP',(0,3)):'Desocupación y subocupación',
                ('TASA',(0,)):'Tasa objetivo',('TIPOCAMBIO',(0,)):'Tipo de cambio FIX',
                ('RESERVAS',(0,)):'Reservas internacionales',('RESERVAS',(1,)):'Cambio semanal de las reservas'}
        chart.title=titles.get((key,tuple(columns)),labels[0] if len(columns)==1 else 'Estimación e IC 95%' if key in ('IMOAM','IOAE') else ' / '.join(labels))
        chart.x_axis=DateAxis(crossAx=100);chart.x_axis.number_format='yyyy' if frequency.startswith('Anual') else 'mmm-yy';chart.x_axis.tickLblPos='low'
        span=(dates[-1].year-dates[0].year)*12+dates[-1].month-dates[0].month
        chart.x_axis.majorTimeUnit='years' if span>=60 else 'months'
        chart.x_axis.majorUnit=2 if span>=96 else 1 if span>=60 else 12 if span>=36 else 6 if span>=18 else 3 if span>=6 else 1
        chart.y_axis.crossAx=chart.x_axis.axId
        chart.x_axis.scaling.min=openpyxl.utils.datetime.to_excel(dates[0])
        chart.x_axis.scaling.max=openpyxl.utils.datetime.to_excel(dates[-1])
        chart.x_axis.title=None
        chart.x_axis.majorTickMark='none';chart.x_axis.minorTickMark='none'
        chart.y_axis.majorTickMark='none';chart.y_axis.minorTickMark='none'
        chart.y_axis.majorGridlines=ChartLines(spPr=GraphicalProperties(ln=GraphicalProperties().ln))
        chart.y_axis.majorGridlines.spPr.line.solidFill='E4E8E5'
        chart.y_axis.majorGridlines.spPr.line.width=6350
        chart.x_axis.spPr=GraphicalProperties();chart.x_axis.spPr.line.solidFill='BBC4BE'
        chart.y_axis.spPr=GraphicalProperties();chart.y_axis.spPr.line.noFill=True
        fmt=cols[columns[0]].get('fmt','num')
        chart.y_axis.numFmt='0.00"%"' if key.startswith('TASA') and fmt=='pct-raw' else _xl_fmt(fmt)
        chart.y_axis.title='Porcentaje' if fmt.startswith('pct') else 'Puntos porcentuales' if fmt=='pp' else 'Pesos por dólar' if fmt=='fx' else 'Millones de dólares' if fmt in ('usd','mdd','mdd-signed') else 'Puntos' if fmt in ('idx','emoe') else 'Nivel'
        if fmt=='pp':chart.y_axis.numFmt='0.000'
        if key=='PIBSEC' and columns[0] in (0,1,2,5):chart.y_axis.title='Millones de pesos de 2018'
        if key=='DESOCUP' and columns==[5]:chart.y_axis.title='Personas'
        for n,(column,m) in enumerate(zip(columns,maps)):
            sheet,cell=m[dates[0]];column_letter,rownum=openpyxl.utils.cell.coordinate_from_string(cell)
            ref=Reference(self.wb[sheet],min_col=openpyxl.utils.cell.column_index_from_string(column_letter),min_row=rownum,max_row=rownum+len(dates)-1)
            ser=Series(ref)
            hs,hc=self.headers[(key,column)]
            ser.tx=SeriesLabel(strRef=StrRef(f=f"'{hs.replace(chr(39),chr(39)*2)}'!${re.sub(r'[0-9]','',hc)}${re.sub(r'[^0-9]','',hc)}",strCache=StrData(ptCount=1,pt=[StrVal(idx=0,v=labels[n])])))
            palette=['1E5B4F','A5853D','77828A','B4BCB8']
            color=palette[n%4]
            if key in ('IMOAM','IOAE') and n>0:color='98A49D'
            if bar:
                ser.graphicalProperties.solidFill=color
                ser.graphicalProperties.line.noFill=True
            else:
                ser.graphicalProperties.line.solidFill=color
                ser.graphicalProperties.line.width=28575 if n==0 else 19050
                if key in ('IMOAM','IOAE') and n>0:ser.graphicalProperties.line.prstDash='sysDot'
                ser.marker.symbol='none';ser.smooth=False
            chart.series.append(ser)
        chart.set_categories(Reference(self.wb[first_sheet],min_col=1,min_row=fr,max_row=lr))
        chart.display_blanks='gap';chart.legend.position='b'
        chart.legend.overlay=False
        if len(columns)==1:chart.legend=None
        chart.txPr=_text_properties();chart.x_axis.txPr=_text_properties(9);chart.y_axis.txPr=_text_properties(9);
        if chart.legend:chart.legend.txPr=_text_properties(9)
        for title in (chart.title,chart.x_axis.title,chart.y_axis.title):
            if title and title.tx and title.tx.rich:
                for paragraph in title.tx.rich.p:
                    paragraph.pPr=ParagraphProperties(defRPr=CharacterProperties(latin=DrawingFont(typeface=FONT),sz=1200 if title is chart.title else 900,b=title is chart.title))
                    for run in paragraph.r:run.rPr=CharacterProperties(latin=DrawingFont(typeface=FONT),sz=1200 if title is chart.title else 900,b=title is chart.title)
        ws.add_chart(chart,anchor)
        return True

    def finish_charts(self):
        for key,ws,frequency,indices,anchors in self.chart_plans:
            count=0;used=set()
            candidates=CHARTS.get(key,[])
            for cols in candidates:
                if not all(c in indices for c in cols):continue
                anchor=anchors[min(count,len(anchors)-1)]
                if count:anchor=f"H{max(int(re.sub(r'[^0-9]', '',anchor)),int(re.sub(r'[^0-9]', '',anchors[0]))+23)}"
                if self.chart(key,cols,ws,anchor,frequency):count+=1;used.update(cols)
                if count==2:break
            if not count and indices:
                for col in indices:
                    if self.chart(key,[col],ws,anchors[0],frequency):break


def _special(ind,name):
    key=ind['key']
    if key=='IED' and name=='Acumulado comparable':
        cut=ind.get('metrics',{}).get('acumulado',{}).get('corte','')
        if not cut and ind.get('observations_acumulado'):
            cut=ind['observations_acumulado'][-1].get('period_acumulado','').rsplit(' ',1)[0]
        records={}
        for o in ind.get('observations_acumulado',[]):
            year=int(o['period']); records[date(year,1,1)]={'period':str(year),'values':o['values']}
        columns=[{'index':i,'label':label,'fmt':fmt} for i,(label,fmt) in enumerate([
            ('IED acumulada (mdd)','usd'),('Nuevas inversiones (mdd)','usd'),('Reinversión de utilidades (mdd)','usd'),
            ('Cuentas entre compañías (mdd)','usd'),('Variación anual del acumulado (%)','pct-frac')])]
        return records,columns,f'Acumulado comparable {cut} (millones de dólares y %)', 'Anual al mismo corte'
    if key=='TASA' and name=='Decisiones':
        records={date.fromisoformat(d['announcement_date']):{'period':d['announcement_date'],'values':[
            d.get('effective_date'), d.get('change_bp'),d.get('previous_rate'),d.get('new_rate'),d.get('comunicado_url')]} for d in ind.get('policy_decisions',[])}
        columns=[{'index':i,'label':label,'fmt':fmt} for i,(label,fmt) in enumerate([
            ('Entrada en vigor','text'),('Cambio (pb)','num'),('Tasa previa (%)','pct-raw'),('Nueva tasa (%)','pct-raw'),('Comunicado','text')])]
        return records,columns,'Decisiones por fecha de anuncio', 'Por decisión'
    return None


def build_workbook(indicators,general=False):
    model=Model();model._indicators={i['key']:i for i in indicators}
    for ind in indicators:
        key=ind['key']
        if key in ('PIBSEC','IGAE','IMAI','IMOAM','EMIM','CONSUMO','IMFBCF') and '2018' not in ind.get('unidad',''):
            raise ValueError(f'{key}: cambió o falta la base del índice/precios; revisar antes de exportar')
        specs=SHEETS.get(key,[(key,[(ind.get('nombre',key),[c['index'] for c in ind['columns']])])])
        regular=[(name,groups) for name,groups in specs if groups]
        if general:
            ordinary=[(n,g) for n,g in regular if not (key=='DESOCUP' and n=='Población ocupada')]
            rest=[(n,g) for n,g in regular if (key=='DESOCUP' and n=='Población ocupada')]
            regular=[(SIGLA.get(key,key),[group for _,groups in ordinary for group in groups])]+rest
        for name,groups in regular:
            frequency=('Trimestral' if name=='Población ocupada' else 'Mensual') if key=='DESOCUP' else ind.get('frecuencia','Mensual')
            method_note = ("Cambio YTD: diferencia respecto a la última observación semanal del año anterior, no al cierre oficial de Banxico."
                           if key == 'RESERVAS' and not general else None)
            ws=model.sheet(name,ind,frequency,method_note=method_note)
            row=7;anchors=[];indices=[]
            for title,ids in groups:
                ids=[i for i in ids if i<len(ind['columns'])]
                if not ids:continue
                anchors.append(f'H{row}');indices.extend(ids)
                row=model.block(ws,ind,title,ids,row)
            model.chart_plans.append((key,ws,frequency,indices,anchors or ['H7']))
        for name,groups in specs:
            if groups:continue
            special=_special(ind,name)
            if not special or not special[0]:continue
            records,columns,title,frequency=special
            sheet_name=f"{SIGLA.get(key,key)} {name}" if general else name
            ws=model.sheet(sheet_name[:31],ind,frequency)
            ws['A5']=title
            alias=f'{key}_{name}'
            special_ind={**ind,'key':alias,'columns':columns,'_excel_frequency':frequency}
            model._indicators[alias]=special_ind
            CHARTS[alias]=[[0],[1,2,3]] if key=='IED' else [[3]]
            model.block(ws,special_ind,title,list(range(len(columns))),7,records,columns)
            numeric_indices=[c['index'] for c in columns if c['fmt']!='text']
            model.chart_plans.append((alias,ws,frequency,numeric_indices,['H7','H30']))
        history=ind.get('imcp_history') if key=='CONSUMO' else None
        if history and history.get('observations'):
            revised={**ind,'key':'IMCP_revisado','observations':history['observations'],
                     'columns':[*ind['columns'][:5],{'index':5,'label':'Índice original (2018=100)','fmt':'idx'}],
                     'fuente':{'nombre':'INEGI vía Banxico (SIE CR362)','link':history['fuente']},
                     'fecha_publicacion':None,'fecha_publicacion_oficial':None,'fecha_consulta':history['consultado_en']}
            model._indicators[revised['key']]=revised
            ws=model.sheet('IMCP revisado',revised,'Mensual')
            ws['A5']='Serie revisada de una misma edición. Las cifras de los boletines se conservan en las hojas anteriores.'
            ws.row_dimensions[5].height=30
            model.block(ws,revised,'IMCP revisado',list(range(6)),7)
            model.chart_plans.append((revised['key'],ws,'Mensual',list(range(6)),['H7','H30']))
    model.finish_formulas();model.finish_charts()
    if any(i["key"]=="IED" for i in indicators) and (ROOT/"data/ied_estatal.json").exists():
        from ied_estatal import add_excel_sheets
        add_excel_sheets(model.wb,json.loads((ROOT/"data/ied_estatal.json").read_text()),general)
    return model


def validate_workbook(path):
    wb=openpyxl.load_workbook(path,data_only=False)
    if wb._external_links:raise ValueError(f'{path.name}: vínculos externos')
    report={'sheets':len(wb.worksheets),'charts':0,'formulas':0}
    for ws in wb:
        if ws.freeze_panes or ws.sheet_view.pane:raise ValueError(f'{path.name}: paneles inmovilizados')
        for row in ws:
            for c in row:
                if c.value is None:continue
                if c.data_type=='e':raise ValueError(f'{ws.title}!{c.coordinate}: {c.value}')
                if c.font.name!=FONT:raise ValueError(f'{ws.title}!{c.coordinate}: fuente no homologada')
                if c.data_type=='f':
                    report['formulas']+=1
                    if '#REF!' in c.value:raise ValueError(f'Referencia rota: {c.coordinate}')
        report['charts']+=len(ws._charts)
        for name,table in ws.tables.items():
            # El filtro debe cubrir exactamente el rango de la tabla.
            if not table:raise ValueError(f'Tabla vacía: {name}')
    def bounds(reference):
        sheet,area=reference.rsplit('!',1);sheet=sheet.strip("'").replace("''","'")
        if sheet not in wb.sheetnames:raise ValueError(f'Hoja referenciada inexistente: {sheet}')
        min_col,min_row,max_col,max_row=openpyxl.utils.cell.range_boundaries(area)
        if max_row>wb[sheet].max_row or max_col>wb[sheet].max_column:
            raise ValueError(f'Referencia fuera de los datos: {reference}')
        return max_row-min_row+1
    ns={'c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}
    with zipfile.ZipFile(path) as z:
        if z.testzip():raise ValueError(f'{path.name}: ZIP corrupto')
        for name in z.namelist():
            if name.startswith('xl/charts/chart') and name.endswith('.xml'):
                xml=ET.fromstring(z.read(name))
                for series in xml.findall('.//c:ser',ns):
                    vals=series.find('c:val/c:numRef/c:f',ns)
                    cats=series.find('c:cat/c:numRef/c:f',ns)
                    if vals is None or cats is None:raise ValueError(f'{name}: gráfica sin referencias reales')
                    if bounds(vals.text)!=bounds(cats.text):raise ValueError(f'{name}: periodos desalineados')
    wb.close();return report


def _save_single(ind,path):
    model=build_workbook([ind]);model.wb.save(path);validate_workbook(path)


# Entradas anteriores conservadas para las integraciones y las pruebas.
def _build_individual_workbook(ind,cfg,kpicfg,out_path):_save_single(ind,out_path)
def _build_pib_workbook(ind,out_path):_save_single(ind,out_path)
def _build_pibsec_workbook(ind,out_path):_save_single(ind,out_path)
def _build_imai_workbook(ind,out_path):_save_single(ind,out_path)
def _build_imfbcf_workbook(ind,out_path):_save_single(ind,out_path)
def _build_bcmm_workbook(ind,out_path):_save_single(ind,out_path)
def build_emim_workbook(ind,out_path):_save_single(ind,out_path)
def _build_desocup_workbook(ind,out_path):_save_single(ind,out_path)
def _build_ied_workbook(ind,out_path):_save_single(ind,out_path)
def _build_tasa_workbook(ind,out_path):_save_single(ind,out_path)


def _save_staged(workbook,path):
    # Cerrar el ZIP en memoria y persistirlo completo antes de leerlo/renombrarlo.
    buffer=io.BytesIO();workbook.save(buffer);content=buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        if archive.testzip():raise ValueError('Excel incompleto en staging')
    with path.open('wb') as stream:
        stream.write(content);stream.flush();os.fsync(stream.fileno())


def _digest(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True, allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def workbook_signatures(indicators):
    """Dependencias del libro individual y orden de las hojas del maestro."""
    generator = [hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                 for name in ('build_excel.py', 'excel_layout.py')]
    generator.append(openpyxl.__version__)
    signatures = {}
    for ind in indicators:
        key = ind['key']
        inputs = {field: ind.get(field) for field in ('key', 'nombre', 'frecuencia', 'unidad',
                  'columns', 'observations', 'data_variant', '_excel_frequency')}
        source = ind.get('fuente', {})
        inputs['source'] = [source.get('nombre'), source.get('link') or ind.get('url_fuente_oficial')
                            or ind.get('url_boletin_oficial')]
        inputs['publication'] = ind.get('fecha_publicacion') or ind.get('fecha_publicacion_oficial')
        inputs['consultation'] = ind.get('fecha_consulta') or ind.get('last_checked') or ind.get('last_updated')
        if key == 'TASA':
            inputs['decisions'] = ind.get('policy_decisions')
        if key == 'EMIM':
            inputs['remuneraciones'] = ind.get('historico_remuneraciones')
        if key == 'CONSUMO':
            history = ind.get('imcp_history') or {}
            inputs['revised'] = [history.get(k) for k in ('observations', 'fuente', 'consultado_en')]
        if key == 'IED':
            inputs['accumulated'] = ind.get('observations_acumulado')
            inputs['cut'] = ind.get('metrics', {}).get('acumulado', {}).get('corte')
            inputs['state_builder'] = hashlib.sha256((ROOT / 'scripts/ied_estatal.py').read_bytes()).hexdigest()
            for filename in ('ied_estatal.json', 'ied_estatal_actualizada.json'):
                path = ROOT / 'data' / filename
                if path.exists():
                    states = json.loads(path.read_bytes())
                    inputs[filename] = [states['source_url'], states['periods']]
                    if filename == 'ied_estatal.json':
                        inputs[filename].append([row['state'] for row in states['ranking']['rows']])
        signatures[key] = _digest([generator, inputs])
    signatures['general'] = _digest(list(signatures.items()))
    return signatures


def can_reuse(target, previous, signature):
    return (isinstance(previous, dict) and previous.get('workbook_signature') == signature
            and isinstance(previous.get('sheets'), int) and isinstance(previous.get('charts'), int)
            and isinstance(previous.get('formulas'), int) and target.is_file()
            and hashlib.sha256(target.read_bytes()).hexdigest() == previous.get('sha256'))


def replace_edition_files(staged, stage):
    """Restaura el lote anterior si falla un reemplazo, incluido el manifiesto."""
    backups = {}
    replaced = []
    try:
        for source, target in staged:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                backup = stage / f'{len(backups)}.previous'
                shutil.copy2(target, backup)
                backups[target] = backup
            os.replace(source, target)
            replaced.append(target)
    except OSError:
        for target in reversed(replaced):
            if target in backups:
                os.replace(backups[target], target)
            else:
                target.unlink(missing_ok=True)
        raise


def mark_workbooks_available(payload, report):
    for key in report:
        if key != 'general':
            payload['indicators'][key].update(xlsx_disponible=True, xlsx_causa=None,
                url_excel_individual=f'downloads/indicadores/{key}/{key}_datos.xlsx')


def generate(payload,out_dir=None, *, previous_edition=None, publication_inputs=None):
    """Construye y valida todo en staging antes de reemplazar el conjunto vigente."""
    out_dir=Path(out_dir or OUT_DIR);out_dir.mkdir(parents=True,exist_ok=True)
    order=payload.get('order') or list(payload['indicators'])
    missing=[k for k in order if not payload['indicators'].get(k,{}).get('observations')]
    if missing:raise ValueError('Sin historia para: '+', '.join(missing))
    indicators=[payload['indicators'][k] for k in order]
    selective = previous_edition is not None
    if selective:
        missing_books = previous_edition.keys() - set(order) - {'general'}
        if missing_books:
            raise ValueError('Faltan indicadores de la edición anterior: ' + ', '.join(sorted(missing_books)))
    signatures = workbook_signatures(indicators) if selective else {}
    report={};staged=[]
    with tempfile.TemporaryDirectory(prefix='.excel-',dir=out_dir) as tmp:
        stage=Path(tmp)
        for ind in indicators:
            key = ind['key']
            path = stage / f'{key}_datos.xlsx'
            target = out_dir / 'indicadores' / key / path.name
            if selective:
                prior = previous_edition.get(key)
                if can_reuse(target, prior, signatures[key]) and isinstance(prior.get('coverage'), list):
                    report[key] = prior.copy()
                    continue
            model = build_workbook([ind])
            _save_staged(model.wb, path)
            report[key]={**validate_workbook(path),'coverage':model.coverage,'omitted_redundancy':EXCLUDED.get(key,{}),'data_variant':ind.get('data_variant')}
            staged.append((path,target))
        path = stage / OUT_XLSX.name
        target = out_dir / path.name
        prior = previous_edition.get('general') if selective else None
        if selective and can_reuse(target, prior, signatures['general']):
            report['general'] = prior.copy()
        else:
            master = build_workbook(indicators, general=True)
            _save_staged(master.wb, path)
            report['general'] = validate_workbook(path)
            staged.append((path, target))
        source_fields=('columns','observations','observations_acumulado','policy_decisions')
        snapshot={i['key']:{f:i.get(f) for f in source_fields} for i in indicators}
        report['general']['input_sha256']=hashlib.sha256(json.dumps(snapshot,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if 'IED' in report and (ROOT/'data/ied_estatal.json').exists():
            states=json.loads((ROOT/'data/ied_estatal.json').read_text())
            for k in ('IED','general'):
                report[k]['state_source_sha256']=states['source_sha256']
                report[k]['state_period']=states['ranking']['period']
        if selective:
            for key, item in report.items():
                item['workbook_signature'] = signatures[key]
        for source,target in staged:
            validate_workbook(source)
            report_key='general' if source.name==OUT_XLSX.name else source.stem.removesuffix('_datos')
            report[report_key]['sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
        previous_path=L.DATA_DIR/'excel'/'estado.json'
        previous = previous_edition or {}
        if out_dir == OUT_DIR and publication_inputs is None and previous_path.exists():
            previous = json.loads(previous_path.read_text())
        if previous:
            for key,item in report.items():
                if key=='IED':
                    from ied_original import original_transition
                    if original_transition(payload['indicators']['IED'],previous.get(key,{}),ROOT):
                        item['previous_variant_archive']='data/ied_nacional_legado.json'
                        continue
                old={(c['key'],c['column']):c for c in previous.get(key,{}).get('coverage',[])}
                if selective:
                    retained = {(c['key'], c['column']) for c in item.get('coverage', [])}
                    if old.keys() - retained:
                        raise ValueError(f'{key}: desapareció una serie completa; se conserva la edición anterior')
                for c in item.get('coverage',[]):
                    if (c['key'],c['column']) in old:
                        was=old[c['key'],c['column']]
                        # Una etiqueta distinta indica una serie redefinida (p. ej. de original a desestacionalizada):
                        # no es la misma historia, así que se documenta en el reporte en lugar de compararla.
                        if was.get('label') is not None and was.get('label')!=c['label']:
                            item.setdefault('redefined_series',[]).append({'column':c['column'],'before':was.get('label'),'after':c['label'],
                                                                           'before_count':was.get('count'),'after_count':c['count']})
                            continue
                        if c['first']>was['first'] or c['last']<was['last'] or c['count']<was['count']:
                            raise ValueError(f'{key}: se acortó la historia de {c["label"]}; se conserva la publicación anterior')
        if selective:
            if report != previous_edition:
                manifest = stage / 'estado_excel.json'
                with manifest.open('w', encoding='utf-8') as stream:
                    json.dump(report, stream, ensure_ascii=False)
                    stream.flush()
                    os.fsync(stream.fileno())
                staged.append((manifest, previous_path if publication_inputs is not None else out_dir / manifest.name))
            if publication_inputs is not None:
                initial_data, initial_state = publication_inputs
                mark_workbooks_available(payload, report)
                if payload != json.loads(initial_data):
                    snapshot = stage / 'indicadores.json'
                    snapshot.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                    staged.append((snapshot, L.DATA_FILE))
                live_state = previous_path.read_bytes() if previous_path.exists() else None
                if L.DATA_FILE.read_bytes() != initial_data or live_state != initial_state:
                    raise ValueError('La edición institucional cambió mientras se preparaban los Excel')
            replace_edition_files(staged, stage)
        else:
            for source,target in staged:
                target.parent.mkdir(parents=True,exist_ok=True);os.replace(source,target)
    return report


def build_individual_files(payload,pilot=None):
    indicators=payload['indicators']
    for key,ind in indicators.items():
        if pilot and key not in pilot:continue
        if not ind.get('observations'):continue
        path=IND_DIR/key/f'{key}_datos.xlsx';path.parent.mkdir(parents=True,exist_ok=True)
        _save_single(ind,path)
        ind.update(xlsx_disponible=True,xlsx_causa=None,url_excel_individual=f'downloads/indicadores/{key}/{key}_datos.xlsx')


def generate_selective_preview(payload, out_dir):
    """Mantiene la edición de prueba fuera del directorio de descargas publicado."""
    import fcntl
    out_dir = Path(out_dir).resolve()
    if out_dir.is_relative_to(OUT_DIR.resolve()) or out_dir == ROOT:
        raise ValueError('La prueba selectiva requiere un directorio separado de las descargas publicadas')
    out_dir.mkdir(parents=True, exist_ok=True)
    state = out_dir / 'estado_excel.json'
    with (out_dir / '.excel.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            previous = json.loads(state.read_bytes())
        except (FileNotFoundError, ValueError):
            previous = {}
        if not isinstance(previous, dict):
            previous = {}
        previous = {key: entry for key, entry in previous.items() if isinstance(entry, dict)}
        return generate(payload, out_dir, previous_edition=previous)


def generate_published_selective():
    import fcntl
    lock_dir = ROOT / '.notes-work'
    lock_dir.mkdir(parents=True, exist_ok=True)
    with (lock_dir / '.excel.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = L.DATA_FILE.read_bytes()
        path = L.DATA_DIR / 'excel/estado.json'
        state = path.read_bytes() if path.exists() else None
        previous = json.loads(state) if state is not None else {}
        if not isinstance(previous, dict) or not all(isinstance(v, dict) for v in previous.values()):
            raise ValueError('Manifiesto de Excel inválido')
        return generate(json.loads(data), OUT_DIR, previous_edition=previous, publication_inputs=(data, state))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=OUT_DIR)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--selectiva', action='store_true', help='Reutilizar libros vigentes en la edición institucional')
    mode.add_argument('--prueba-selectiva', action='store_true',
                        help='Reutilizar libros validados en un directorio de prueba con --output-dir')
    args=parser.parse_args(argv if argv is not None else ([] if 'pytest' in sys.modules else None))
    if args.selectiva:
        if args.output_dir != OUT_DIR:
            parser.error('--selectiva usa el directorio de descargas institucional')
        report = generate_published_selective()
        print(f'Excel institucionales verificados: {len(report) - 1} individuales y el maestro.')
        return 0
    payload=L.load_data()
    if args.prueba_selectiva:
        report = generate_selective_preview(payload, args.output_dir)
    else:
        report = generate(payload, args.output_dir)
    if args.output_dir==OUT_DIR:
        before=json.dumps(payload,ensure_ascii=False)
        mark_workbooks_available(payload, report)
        if json.dumps(payload,ensure_ascii=False)!=before:
            L.DATA_FILE.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
        report_path=L.DATA_DIR/'excel'/'estado.json';report_path.parent.mkdir(parents=True,exist_ok=True)
        report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(f'OK: {len(report)-1} Excel individuales y libro general; '+str(sum(v['charts'] for v in report.values()))+' gráficas nativas.')
    return 0


import sys
if __name__=='__main__':raise SystemExit(main())
