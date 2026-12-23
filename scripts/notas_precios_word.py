"""Notas de precios: tasas en porcentaje e incidencias en puntos porcentuales."""
from notas_word import fecha_boletin
from docx.shared import Inches
from notas_layout import Layout
from notas_imoam import period_text

def selected(f):
    up=sorted([r for r in f['generics'] if r['incidence']>0],key=lambda r:-r['incidence'])[:3]
    down=sorted([r for r in f['generics'] if r['incidence']<0],key=lambda r:r['incidence'])[:3]
    if len(up)!=3 or len(down)!=3:raise ValueError('Faltan incidencias positivas o negativas')
    return up+down

def hero(f):
    r=f['rows'][0]
    return [[f['indicator']+' · '+period_text(f['ym']).capitalize(),'INEGI · '+fecha_boletin(f['publication_date'])],
            [f'Índice {f["index"]:.3f}' if f['index'] is not None else 'Total incluido petróleo',f'Mensual {r["mom"]:.2f}% | Anual {r["yoy"]:.2f}%']]

def core(f):
    ids=['total','subyacente','mercancias','servicios','no_subyacente','agro','energia_tarifas'] if f['indicator']=='INPC' else [r['id'] for r in f['rows']]
    return [next(r for r in f['rows'] if r['id']==i) for i in ids]

def tables(f):
    return [hero(f),[['Componente','Mensual (%)','Anual (%)']]+[[r['label'],f'{r["mom"]:.2f}',f'{r["yoy"]:.2f}'] for r in core(f)],
            [['Producto genérico','Mensual (%)','Incidencia (pp)']]+[[r['label'],f'{r["mom"]:.2f}',f'{r["incidence"]:.3f}'] for r in selected(f)]]

def movement(value, period):
    if not value:
        return 'no cambió en el '+period
    verb = 'subió' if value > 0 else 'bajó'
    return f'{verb} {abs(value):.2f} % '+('mensual' if period == 'mes' else 'anual')


def rate_change(previous, current):
    if current == previous:
        return f'se mantuvo en {current:.2f} %'
    return ('subió' if current > previous else 'bajó')+f' a {current:.2f} %'


def headline(f):
    row = f['rows'][0]
    if f['indicator'] == 'INPP':
        return 'El INPP '+movement(row['mom'], 'mes')+' y '+movement(row['yoy'], 'año')
    if not f.get('history'):
        return f'La inflación anual fue de {row["yoy"]:.2f} %'
    old, new = f['history'][-2:]
    general = rate_change(old['general'], new['general'])
    core = rate_change(old['core'], new['core'])
    if general.split()[0] == core.split()[0]:
        core = ', '+core.split(' ', 1)[1] if core.startswith(('bajó', 'subió')) else f', en {new["core"]:.2f} %'
    else:
        core = ' '+core
    return f'La inflación anual {general} y la subyacente{core}'


def contributions(f):
    """Dos de los genéricos destacados. Sumar milésimas de punto, nunca tasas."""
    row = f['rows'][0]
    total = row['mom']
    if not total:
        return None
    same_sign = [g for g in selected(f) if g['incidence']*total > 0]
    if len(same_sign) < 2:
        return None
    a, b = same_sign[:2]
    amount = sum(round(g['incidence']*1000) for g in (a, b))
    # El INPP no publica la incidencia total en este cuadro. No usar la
    # variación a dos decimales como si fuera un total a tres decimales.
    net = round(row['incidence']*1000) if f['indicator'] == 'INPC' else 0
    share = None
    if amount*net > 0 and abs(amount) < abs(net):
        pct = round(100*amount/net)
        if 0 < pct < 100:
            share = pct
    return a, b, amount/1000, share


def contribution_text(f):
    result = contributions(f)
    if result is None:
        return ('El cuadro de productos muestra por separado las incidencias positivas '
                'y negativas en la variación mensual.')
    a, b, amount, share = result
    verb = 'aportaron' if amount > 0 else 'restaron'
    s = f'Los rubros «{a["label"]}» y «{b["label"]}» {verb} en conjunto {abs(amount):.3f} puntos porcentuales'
    if share is not None:
        direction = 'del aumento' if amount > 0 else 'de la caída'
        s += f', cerca del {share} % {direction} mensual'
    else:
        s += ' a la variación mensual'
    return s+'.'


def summary(x, f):
    row = f['rows'][0]
    if f['indicator'] == 'INPP':
        inter, final = (group[0] for group in f['groups'][1:])
        x.p('Con petróleo incluido, el índice de precios de uso intermedio '+
            movement(inter['mom'], 'mes')+' y el de bienes y servicios finales '+
            movement(final['mom'], 'mes')+'.', gray=True)
        x.bullet(f'En términos anuales, la variación de los precios de uso intermedio fue de '
                 f'{inter["yoy"]:.2f} % y la de los finales, de {final["yoy"]:.2f} %.', True)
    else:
        rows = {r['id']:r for r in f['rows']}
        if f.get('history'):
            old, new = f['history'][-2:]
            start = period_text(old['ym']).split()[0]
            end = period_text(new['ym']).split()[0]
            x.p(f'En {start}, la inflación general anual era de {old["general"]:.2f} % y la subyacente, '
                f'de {old["core"]:.2f} %. De {start} a {end}, la inflación no subyacente pasó de '
                f'{old["noncore"]:.2f} a {new["noncore"]:.2f} %.', gray=True)
        else:
            x.p(f'En {period_text(f["ym"])}, la inflación subyacente fue de {rows["subyacente"]["yoy"]:.2f} % '
                f'anual y la no subyacente, de {rows["no_subyacente"]["yoy"]:.2f} %.', gray=True)
        tariff = ' '+f['tariff'] if f.get('tariff') else ''
        x.bullet('El nivel general de precios '+movement(row['mom'], 'mes')+'.'+tariff, True)
    x.bullet(contribution_text(f), True)


def add_chart(x, fig, name, description):
    import matplotlib.pyplot as plt
    path = x.out.parent/(name+'.png')
    try:
        fig.savefig(path, dpi=300, bbox_inches='tight', pad_inches=.05)
    finally:
        plt.close(fig)
    picture = x.doc.add_picture(str(path), width=Inches(6.05))
    picture._inline.docPr.set('descr', description)


def bars(x, name, labels, values, title, unit, digits=2):
    import matplotlib.pyplot as plt
    from textwrap import shorten
    # La tabla nativa conserva el nombre completo. El título se centra sobre
    # el lienzo entero para que un nombre largo no lo desplace hacia el borde.
    short = {'Jitomate (incluye jitomate de invernadero)':'Jitomate',
             'Paquetes de internet, telefonía y televisión de paga':'Internet, telefonía y TV'}
    labels = [shorten(short.get(s,s), width=30, placeholder='…') for s in labels]
    with plt.rc_context({'font.family':'Noto Sans','font.size':9,'axes.unicode_minus':False}):
        fig, ax = plt.subplots(figsize=(6.1, 1.92 if len(values)>4 else 1.7))
        ys = list(range(len(values)))
        colors = ['#235B4C' if v > 0 else '#611232' if v < 0 else '#827B74' for v in values]
        ax.barh(ys, values, color=colors, height=.62)
        ax.set_yticks(ys, labels)
        ax.invert_yaxis()
        ax.axvline(0, color='#777777', lw=.7)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0)
        ax.set_xticks([])
        fig.suptitle(title, fontsize=11, color='#10312B', weight='bold')
        ax.set_xlabel(unit, fontsize=9)
        lo, hi = min(0, min(values)), max(0, max(values))
        pad = max(.001, hi-lo)*.24
        ax.set_xlim(lo-pad, hi+pad)
        for y, value in enumerate(values):
            sign = 1 if value >= 0 else -1
            ax.annotate(f'{value:.{digits}f}', (value, y), (3*sign, 0), textcoords='offset points',
                        ha='left' if sign > 0 else 'right', va='center', fontsize=8.7)
        fig.tight_layout(pad=.3)
        add_chart(x, fig, name, title+'. '+unit+'. Valores en la tabla anterior.')


def trend_title(history):
    """Contar sólo la secuencia final de tasas estrictamente crecientes o decrecientes."""
    changes = [b['general']-a['general'] for a,b in zip(history, history[1:])]
    count = 0
    for change in reversed(changes):
        if change*changes[-1] <= 0:
            break
        count += 1
    if count < 2:
        return 'Evolución de la inflación general y subyacente'
    verb = 'subió' if changes[-1] > 0 else 'bajó'
    return f'La inflación general anual {verb} durante {count} meses consecutivos'


def annual_chart(x, f):
    from sources.inegi import ym_to_label
    import matplotlib.pyplot as plt
    history = f.get('history')
    if not history:
        x.h('Comparación con el mismo mes de un año antes')
        row = f['rows'][0]
        prior = str(int(f['ym'][:4])-1)+f['ym'][4:]
        x.p(f'La variación anual del {f["indicator"]} fue de {row["prior_yoy"]:.2f} % en {period_text(prior)} '
            f'y de {row["yoy"]:.2f} % en {period_text(f["ym"])}.')
        ids = (['mercancias','servicios','agro','energia_tarifas'] if f['indicator']=='INPC'
               else ['primarias','secundarias','terciarias'])
        rows = [next(v for v in f['rows'] if v['id']==i) for i in ids]
        bars(x, 'anual', [r['label'] for r in rows], [round(r['yoy']-r['prior_yoy'],2) for r in rows],
             'Cambio de la tasa anual por componente', 'Diferencia en puntos porcentuales')
        x.note(f'Cálculo con datos del cuadro 1 del INEGI. Tasa anual de {period_text(f["ym"])} '
               f'menos la de {period_text(prior)}.')
        return
    x.h(trend_title(history))
    with plt.rc_context({'font.family':'Noto Sans', 'font.size':9,'axes.unicode_minus':False}):
        fig, ax = plt.subplots(figsize=(6.1, 2.15))
        for field, label, color, marker in [('general','General','#146355','o'),('core','Subyacente','#995622','s')]:
            ax.plot([r[field] for r in history], color=color, lw=1.8, marker=marker, ms=3.5, label=label)
        ax.set_xticks(range(0,13,2), [ym_to_label(r['ym'],8) for r in history[::2]])
        ax.spines[:].set_visible(False)
        ax.grid(axis='y', color='#DED8D2', lw=.65)
        ax.tick_params(length=0)
        ax.set_ylabel('Tasa anual (%)')
        ax.legend(loc='lower center', bbox_to_anchor=(.5,1), ncol=2, frameon=False)
        fig.tight_layout(pad=.35)
        desc = 'Inflación anual en porcentaje, general y subyacente. '+'. '.join(
            f'{r["ym"]} {r["general"]:.2f} y {r["core"]:.2f}' for r in history)
        add_chart(x, fig, 'anual', desc)
    x.note('Fuente: INEGI, serie mensual. Cada tasa compara los precios con el mismo mes de un año antes.')


def interpretation(x, f):
    rows = {r['id']:r for r in f['rows']}
    if f['indicator']=='INPC':
        x.h('Dentro de la inflación subyacente')
        x.p('El índice de mercancías '+movement(rows['mercancias']['mom'],'mes')+' y el de servicios '+
            movement(rows['servicios']['mom'],'mes')+'. La subyacente excluye los productos agropecuarios, '
            'los energéticos y las tarifas autorizadas por el gobierno.')
    else:
        dest = {r['id']:r for r in f['destinations']}
        x.h('Bienes y servicios finales por destino')
        x.p(f'Los precios para la demanda interna registraron una variación anual de {dest["interna"]["yoy"]:.2f} % '
            f'y los de exportación, de {dest["exportacion"]["yoy"]:.2f} %. Estas tasas miden precios, '
            'no volúmenes de producción ni montos exportados.')
        x.note('Fuente: INEGI, cuadro 6, p. 7. Incluye petróleo.')


def build(f, url, template, out):
    x = Layout(template, out, table_size=8)
    key, data = f['indicator'], tables(f)
    title = 'Precios al consumidor' if key=='INPC' else 'Precios al productor'
    x.table(data[0], True)
    x.p('',6.5)
    x.p(headline(f), size=14, bold=True, color='10312B')
    x.note(title+'   ·   Base: '+f['base']+'.')
    x.h('Resumen ejecutivo')
    summary(x, f)
    x.h('Variaciones por componente')
    x.table(data[1])
    x.note('Fuente: INEGI, cuadro 1, p. 2. Tasas del mes frente al mes previo y frente al mismo mes de un año antes.')
    annual_chart(x, f)
    x.doc.add_page_break()
    x.h('Productos con mayor incidencia mensual')
    x.table(data[2])
    x.note('Tres incidencias positivas y tres negativas entre los productos destacados por el INEGI. '
           'La incidencia se expresa en puntos porcentuales (pp).')
    rr = selected(f)
    bars(x, 'incidencias', [v['label'] for v in rr], [v['incidence'] for v in rr],
         'Incidencia mensual por producto', 'Puntos porcentuales', 3)
    x.note('Fuente: INEGI, '+('cuadro 2, p. 4' if key=='INPC' else 'cuadro 3, p. 5')+
           '. Los nombres largos se abrevian en la gráfica.')
    x.h('Cómo leer las incidencias')
    result = contributions(f)
    if result:
        a, b, amount, share = result
        details = (f'Las incidencias de «{a["label"]}» ({a["incidence"]:.3f} pp) y '
                   f'«{b["label"]}» ({b["incidence"]:.3f} pp) sumaron {amount:.3f} puntos porcentuales.')
        if share is not None:
            details += (f' Para calcular su participación, se dividió esa suma entre la incidencia '
                        f'total del cuadro 1 ({f["rows"][0]["incidence"]:.3f} pp).')
        x.p(details)
    # Un ejemplo sólo cuando el orden por tasa difiere del orden por incidencia.
    down = f['rows'][0]['mom'] < 0
    group = rr[3:] if down else rr[:3]
    fastest = max(group, key=lambda g:abs(g['mom']))
    if abs(fastest['mom']) > abs(group[0]['mom']) and abs(fastest['incidence']) < abs(group[0]['incidence']):
        direction = 'a la baja' if down else 'al alza'
        change = 'la mayor caída' if down else 'el mayor aumento'
        x.p(f'Entre los tres productos {direction}, «{fastest["label"]}» tuvo {change} de precio '
            f'({abs(fastest["mom"]):.2f} %), pero «{group[0]["label"]}» tuvo mayor incidencia. '
            'La incidencia también depende del peso de cada producto en la canasta.')
    else:
        x.p('La variación indica cuánto cambió el precio. La incidencia mide su aporte al movimiento del índice '
            'y depende también del peso de cada producto.')
    interpretation(x, f)
    x.h('Notas metodológicas')
    x.note('Las seis incidencias seleccionadas no reconstruyen la variación de toda la canasta.')
    if key=='INPC':
        x.note('Cifras mensuales nacionales. El INPC mide el cambio de precios de una canasta representativa '
               'del consumo de los hogares. Las incidencias pueden diferir del total por redondeo.')
    else:
        x.note('El INPP incluye petróleo en todos los cuadros de esta nota. Los resultados son preliminares '
               'y pueden actualizarse hasta cinco meses después de su publicación.')
    x.p('',6.5)
    x.note(f'INEGI, boletín {f["bulletin"]}, publicado el {fecha_boletin(f["publication_date"])}. '
           f'Ficha metodológica en la página {len(f["pages"])}.')
    x.note(url)
    x.save(title+' · '+f['period'])


def validate(f,doc):
    expected=tables(f)
    if len(doc.tables)!=3 or len(doc.inline_shapes)!=2:raise ValueError('Faltan tablas o gráficas')
    for actual,wanted in zip(doc.tables,expected):
        if [[c.text for c in r.cells] for r in actual.rows]!=wanted:raise ValueError('El Word difiere del boletín')
