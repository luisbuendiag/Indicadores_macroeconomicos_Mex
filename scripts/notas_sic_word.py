"""Nota SIC de dos páginas; cifras en puntos, sin reconstruir niveles históricos."""
from notas_word import fecha_boletin
from docx.shared import Inches
from notas_layout import Layout, diferencia
from notas_imoam import period_text

def tables(f):
    c,a=f['groups']
    hero=[['Sistema de Indicadores Cíclicos','INEGI · '+fecha_boletin(f['publication_date'])]]
    for g in [c,a]:hero.append([g['name']+' · '+g['period'],f'{g["level"]:.1f} puntos | {diferencia(g["delta"], 2)} mensual'])
    return [hero]+[[['Componente cíclico','Cambio mensual (puntos)','Relación con actividad']]+[[r['label'],diferencia(r["delta"], 2),'Inversa' if r['inverse'] else 'Directa'] for r in g['components']] for g in f['groups']]

def position(g):
    return 'por arriba de la tendencia de largo plazo' if g['level']>100 else 'por debajo de la tendencia de largo plazo' if g['level']<100 else 'en la referencia de tendencia de largo plazo'

def lectura(g):
    d = g['delta']
    cambio = 'se mantuvo sin cambio al redondeo publicado'
    if d:
        cambio = ('subió' if d > 0 else 'bajó') + f' {abs(d):.2f} puntos frente al mes anterior'
    frase = (f'En {period_text(g["ym"])}, el Indicador {g["name"]} {cambio}. '
             f'Se ubicó en {g["level"]:.1f} puntos, {position(g)}.')
    if d and g['history'][-1]['values'][0] == d:
        meses = 0
        for fila in reversed(g['history']):
            if fila['values'][0] * d <= 0:
                break
            meses += 1
        if meses > 1:
            direccion = 'avances' if d > 0 else 'descensos'
            frase += f' El cuadro registra {meses} {direccion} mensuales consecutivos.'
    return frase


def chart(x,g):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FormatStrFormatter
    h=g['history'];ys=[r['values'][0] for r in h];labels=[r['ym'][5:]+'/'+r['ym'][2:4] for r in h]
    with plt.rc_context({'font.family':'Noto Sans','font.size':9,'axes.unicode_minus':False}):
        fig,ax=plt.subplots(figsize=(6.1,1.75));ax.plot(range(12),ys,color='#235B4C',marker='o',markersize=3,lw=1.7);ax.axhline(0,color='#777',lw=.7)
        ax.annotate(diferencia(ys[-1], 2),(11,ys[-1]),xytext=(-8,10),textcoords='offset points',ha='right',color='#10312B',fontsize=9)
        ax.set_xticks([0,2,4,6,8,11],[labels[i] for i in [0,2,4,6,8,11]]);ax.yaxis.set_major_formatter(FormatStrFormatter('%.2f'));ax.margins(y=.30)
        ax.set_title('Cambios mensuales del Indicador '+g['name'],fontsize=11,color='#10312B');ax.set_ylabel('Puntos');ax.spines[['top','right']].set_visible(False)
        fig.tight_layout();path=x.out.parent/(g['name']+'.png');fig.savefig(path,dpi=300);plt.close(fig)
    x.doc.add_picture(str(path),width=Inches(6.05));x.note('Fuente: '+h[-1]['location']+'. Cada observación es una diferencia frente al mes previo; la línea cero representa ausencia de cambio, no la tendencia de 100 puntos.')

def build(f,url,template,out):
    x=Layout(template,out);c,a=f['groups'];data=tables(f)
    x.table(data[0],True);x.p('Sistema de indicadores cíclicos',bold=True,color='10312B')
    x.h('Resumen ejecutivo')
    x.p(lectura(c), gray=True)
    x.bullet(lectura(a), True)
    x.bullet('El Coincidente refleja el estado general de la economía; el Adelantado busca anticipar sus puntos de giro. Sus meses de referencia son distintos y sus cambios no son tasas de crecimiento del PIB.',True)
    x.h('Componentes del Coincidente en '+c['period']);x.table(data[1]);x.note('Cuadro 1, p. 3. Cambios de los componentes cíclicos, no de las variables originales. En la desocupación urbana, la relación con la actividad es inversa.')
    chart(x,c)
    pos=sum(r['delta']>0 for r in c['components']);neg=sum(r['delta']<0 for r in c['components'])
    x.p(f'Entre los seis componentes hubo {pos} ' + ('alza' if pos == 1 else 'alzas') +
        f', {neg} ' + ('baja' if neg == 1 else 'bajas') + f' y {6-pos-neg} sin cambio. '
        'El conteo considera los cambios publicados, sin ponderación.')
    x.doc.add_page_break();x.h('Componentes del Adelantado en '+a['period']);x.table(data[2]);x.note('Cuadro 2, p. 6. Momento adecuado para invertir: sector manufacturero. IPC en términos reales. Tipo de cambio real y TIIE: relación inversa con la actividad económica.')
    chart(x,a)
    x.h('Contrastes en los componentes')
    direct=[r for r in a['components'] if not r['inverse']];best=max(direct,key=lambda r:r['delta']);worst=min(direct,key=lambda r:r['delta'])
    x.p(f'Entre los componentes de relación directa, {best["label"].lower()} registró el mayor cambio ({diferencia(best["delta"], 2)} puntos) y {worst["label"]}, el menor ({diferencia(worst["delta"], 2)} puntos). Son diferencias de componentes cíclicos, no rendimientos financieros.')
    x.h('Lectura de la posición cíclica')
    x.bullet('La referencia de 100 puntos representa la tendencia de largo plazo. La posición respecto a esa línea y el cambio mensual se analizan conjuntamente.')
    x.bullet('El cruce de 100 no determina por sí solo una recesión. El ciclo clásico identifica periodos entre picos y valles y se distingue del ciclo de crecimiento.')
    x.h('Notas y fuente')
    x.note('Series desestacionalizadas corregidas por atípicos, filtro Hodrick-Prescott aplicado dos veces y estandarización. Los cuadros conservan el signo publicado; la relación inversa se considera al interpretarlo. Las trayectorias pueden revisarse con nueva información.')
    x.note(f'INEGI, boletín {f["bulletin"]}, publicado el {fecha_boletin(f["publication_date"])}. Cuadros: pp. 3 y 6; interpretación: pp. 9–12; metodología: p. 13. Niveles a un decimal; cambios a dos.');x.note(url)
    x.save('SIC '+c['period']+' y '+a['period'])

def validate(f,doc):
    expected=tables(f)
    if len(doc.tables)!=3 or len(doc.inline_shapes)!=2:raise ValueError('Faltan tablas o gráficas SIC')
    for actual,wanted in zip(doc.tables,expected):
        if [[c.text for c in r.cells] for r in actual.rows]!=wanted:raise ValueError('Cuadro Word distinto al SIC publicado')
