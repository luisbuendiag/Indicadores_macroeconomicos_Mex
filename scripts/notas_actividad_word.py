"""Notas de actividad. Las tasas y comparaciones se toman de una sola edición."""
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
from docx.shared import Inches, Pt

from notas_imoam import period_text
from notas_layout import Layout, acumulado
from notas_word import fecha_boletin

VERDE = '10312B'
UP, DOWN, FLAT = '#235B4C', '#611232', '#666666'
TITLES = {'IMAI': 'Indicador Mensual de la Actividad Industrial',
          'IGAE': 'Indicador Global de la Actividad Económica'}
NAMES = {
    'Actividades primarias': 'las actividades primarias',
    'Actividades secundarias': 'la industria',
    'Actividades terciarias': 'las actividades terciarias',
    'Minería': 'la minería', 'Generación, transmisión': 'el suministro de electricidad, agua y gas',
    'Construcción': 'la construcción', 'Industrias manufactureras': 'las manufacturas',
}


def change(value, plural=False):
    if not value:
        return 'se mantuvieron sin cambio' if plural else 'se mantuvo sin cambio'
    verb = ('crecieron' if plural else 'creció') if value > 0 else ('cayeron' if plural else 'cayó')
    return f'{verb} {abs(value):.1f}\u00a0%'


def headline(total, igae):
    subject = 'La actividad económica' if igae else 'La actividad industrial'
    if total['mom'] == total['yoy'] == 0:
        return subject + ' se mantuvo sin cambio\nen las comparaciones mensual y anual'
    return (f'{subject} {change(total["mom"])} en el mes\n'
            f'y {change(total["yoy"])} frente a un año antes')


def balance(parts, field):
    """Mostrar una coincidencia de signo o dos contrastes en el mismo horizonte."""
    def clause(row):
        name = NAMES[row['label']]
        return name + ' ' + change(row[field], name.startswith('las '))

    high = max(parts, key=lambda r: r[field])
    low = min(parts, key=lambda r: r[field])
    unit = 'las tres grandes actividades' if len(parts) == 3 else 'los cuatro sectores industriales'
    if low[field] == high[field]:
        return unit + ' ' + change(high[field], True)
    if low[field] > 0 or high[field] < 0:
        leader = high if low[field] > 0 else low
        movement = 'crecieron' if low[field] > 0 else 'retrocedieron'
        if sum(r[field] == leader[field] for r in parts) > 1:
            return unit + ' ' + movement
        noun = 'el mayor avance' if low[field] > 0 else 'la mayor caída'
        name = NAMES[leader['label']]
        verb = 'registraron' if name.startswith('las ') else 'registró'
        return (f'{unit} {movement}. {name.capitalize()} {verb} {noun} '
                f'({abs(leader[field]):.1f}\u00a0%)')
    return clause(high) + ' y ' + clause(low)


def accumulated(ym):
    return acumulado(ym).capitalize()


def component_table(x, rows, fields, headers):
    data = [['Actividad', *headers]]
    for i, row in enumerate(rows):
        label = 'Total' if i == 0 else row['label'].replace('Generación, transmisión', 'Electricidad, agua y gas')
        data.append([label, *(f'{row[k]:.1f}' for k in fields)])
    table = x.table(data)
    for col, width in zip(table.columns, (2.72, 1.47, 1.91)):
        col.width = Inches(width)
    for i, row in enumerate(table.rows):
        for j, cell in enumerate(row.cells):
            cell.width = table.columns[j].width
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            if j:
                p.alignment = Align.RIGHT
            if i == 1:
                p.runs[0].bold = True


def figure(x, name, fig, description):
    import matplotlib.pyplot as plt
    path = x.out.parent / (name + '.png')
    fig.savefig(path, dpi=300, facecolor='white')
    plt.close(fig)
    p = x.p(keep=True)
    p.alignment = Align.CENTER
    shape = p.add_run().add_picture(str(path), width=Inches(6.05))
    shape._inline.docPr.set('descr', description)


def breadth_plot(x, rows, fields, headings):
    """Conteo de observaciones por signo. Se muestran también los ceros publicados."""
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.1, 1.0))
    fig.subplots_adjust(left=0, bottom=0, right=1, top=1)
    ax.set(xlim=(0, 1), ylim=(0, 3))
    ax.axis('off')
    desc = []
    for i, (field, label) in enumerate(zip(fields, headings)):
        values = [r[field] for r in rows]
        counts = (sum(v > 0 for v in values), values.count(0), sum(v < 0 for v in values))
        y = 1.6 - i
        ax.text(0, y, label, va='center', fontsize=9)
        for j, (name, color, count) in enumerate(zip(('Alza', 'Sin cambio', 'Baja'), (UP, FLAT, DOWN), counts)):
            start = .29 + j * .24
            if not i:
                ax.text(start, 2.56, name, va='center', fontsize=9, color=color, weight='bold')
            ax.barh(y, .165 * count / len(rows), height=.48, left=start, color=color)
            ax.text(start+.2, y, str(count), va='center', ha='right', fontsize=9.5, weight='bold')
            desc.append(f'{label}, {name.lower()} {count}')
    figure(x, 'balance', fig, '. '.join(desc))


def detail_plot(x, rows, fields, headings):
    """Una escala común para la primera columna y ambas tasas exactas al lado."""
    import matplotlib.pyplot as plt
    rows = sorted(rows, key=lambda r: r[fields[0]])
    n = len(rows)
    largest = max(1, *(abs(r[fields[0]]) for r in rows))
    fig, ax = plt.subplots(figsize=(6.1, min(4.55, (n+1)*.228)))
    fig.subplots_adjust(left=0, bottom=0, right=1, top=1)
    ax.set(xlim=(0, 1), ylim=(n+.5, -.5))
    ax.axis('off')
    ax.axhspan(-.5, .5, color='#'+VERDE)
    for pos, title in ((.01, 'Actividad'), (.82, headings[0]), (.99, headings[1])):
        ax.text(pos, 0, title, va='center', ha='left' if pos < .1 else 'right',
                fontsize=8.8, weight='bold', color='white')
    desc = []
    for i, row in enumerate(rows, 1):
        if i % 2:
            ax.axhspan(i-.5, i+.5, color='#F3F2EE')
        value, other = (row[k] for k in fields)
        ax.text(.01, i, row['label'], va='center', fontsize=8.6)
        ax.barh(i, value / largest * .104, left=.59, color=UP if value > 0 else DOWN, height=.53)
        for pos, v in ((.82, value), (.99, other)):
            ax.text(pos, i, f'{v:+.1f}' if v else '0.0', va='center', ha='right',
                    fontsize=9, weight='bold' if pos == .82 else 'normal')
        desc.append(f'{row["label"]} {value:.1f} y {other:.1f}')
    ax.plot([.59, .59], [.5, n+.5], color=FLAT, lw=.65)
    figure(x, 'sectores', fig, ' y '.join(headings) + ' (%). ' + '. '.join(desc))


def breadth_title(rows, field):
    igae = field == 'mom'
    kind = 'sectores' if igae else 'subsectores manufactureros'
    when = 'en el mes' if igae else 'a tasa anual'
    down = sum(r[field] < 0 for r in rows)
    up = sum(r[field] > 0 for r in rows)
    if not (up or down):
        return f'Los {len(rows)} {kind} se mantuvieron sin cambio {when}'
    count = max(up, down)
    if down > up:
        verb = 'retrocedió' if count == 1 else 'retrocedieron'
    else:
        verb = 'creció' if count == 1 else 'crecieron'
    if not igae:
        verb = ('cayó' if count == 1 else 'cayeron') if down > up else verb
        return f'{count} de {len(rows)} {kind} {verb} {when}'
    return f'{count} de los {len(rows)} {kind} {verb} {when}'


def sector_comment(rows, parts, igae):
    if igae:
        by_code = {r['code']: r for r in rows}
        wholesale, retail = by_code['43'], by_code['46']
        return (f'El comercio al por mayor {change(wholesale["mom"])} mensual y '
                f'{change(wholesale["yoy"])} anual. El minorista '
                f'{change(retail["mom"])} en el mes y {change(retail["yoy"])} frente a un año antes.')
    return (f'En cifras originales, la actividad manufacturera {change(parts[-1]["original"])} '
            f'frente a un año antes. En el mismo periodo, la fabricación de equipo de transporte '
            f'{change(next(r["original"] for r in rows if r["code"] == "336"))}.')


def build(f, url, template, out):
    x = Layout(template, out, table_size=8)
    import matplotlib.pyplot as plt
    key, ym = f['indicator'], f['ym']
    igae = key == 'IGAE'
    period = period_text(ym)
    month = period.split()[0]
    span = accumulated(ym)
    rows, sectors = f['rows'], f.get('sectors', [])
    parts, total = rows[1:], rows[0]
    adjusted = ('mom', 'yoy')
    original = ('original', 'ytd')
    fields = adjusted if igae else original
    headings = ('Mensual', 'Anual') if igae else ('Anual', 'Acum.')
    source = 'Cuadro 1, p. 2. Cifras desestacionalizadas' if igae else 'Cuadro 2, p. 4. Cifras originales preliminares'

    published = f['publication_date']
    header = x.table([[key + ' · ' + period.capitalize(), 'INEGI · ' + fecha_boletin(published)]], True)
    for cell in header.rows[0].cells:
        cell.paragraphs[0].paragraph_format.space_before = Pt(3)
        cell.paragraphs[0].paragraph_format.space_after = Pt(3)
    x.p(TITLES[key], 10, True, VERDE).paragraph_format.space_before = Pt(4)
    title = x.p(headline(total, igae), 15, True, VERDE, keep=True)
    title.alignment = Align.CENTER
    title.paragraph_format.space_before = Pt(6)
    title.paragraph_format.space_after = Pt(6)
    x.p(f'Variación real con ajuste estacional. Índice de {total["index"]:.1f} puntos ({f["base"]} = 100).',
        9, color='56514C').alignment = Align.CENTER
    x.h('Resumen ejecutivo')
    x.bullet('En el mes, ' + balance(parts, 'mom') + '.')
    x.bullet('A tasa anual, ' + balance(parts, 'yoy') + '.')
    x.h('Actividad por componente con ajuste estacional')
    component_table(x, rows, adjusted, ('Mensual (%)', 'Anual (%)'))
    x.note('INEGI, cuadro 1, p. 2. Comparaciones con el mes anterior y con el mismo mes de un año antes.')

    if sectors and igae:
        x.h(f'¿Cuántos de los {len(sectors)} sectores subieron o bajaron?')
        with plt.rc_context({'font.family': 'Noto Sans'}):
            breadth_plot(x, sectors, fields, headings)
        x.note('Conteo sin ponderar el tamaño de cada sector. ' + source + '.')
    x.h('Cifras originales y acumulado del año')
    component_table(x, rows, original, (month.capitalize() + ' (%)', span + ' (%)'))
    x.note(f'INEGI, cuadro 2, p. 4. Variación real frente al mismo periodo de {int(ym[:4])-1}. Cifras preliminares.')
    if month != 'enero':
        contrast = next((r for r in parts if r['original'] * r['ytd'] < 0), total)
        name = 'la actividad' if contrast is total else NAMES[contrast['label']]
        plural = name.startswith('las ')
        x.p(f'En {month}, {name} {change(contrast["original"], plural)} anual. '
            f'De enero a {month} {change(contrast["ytd"], plural)} frente al mismo periodo del año anterior.').paragraph_format.space_before = Pt(4)
    if sectors and not igae:
        x.h('Distribución de los cambios en las manufacturas')
        with plt.rc_context({'font.family': 'Noto Sans'}):
            breadth_plot(x, sectors, fields, ('Anual', span))
        x.note('Conteo sin ponderar el tamaño de cada subsector. ' + source + '.')
    if not sectors:
        x.h('Variación mensual por actividad')
        x.bars('mensual', [r['label'].replace('Generación, transmisión', 'Electricidad, agua y gas') for r in parts],
               [r['mom'] for r in parts], '', 'Variación mensual real (%) · cifras desestacionalizadas')

    if sectors:
        page = x.p(breadth_title(sectors, fields[0]), 14, True, VERDE)
        page.alignment = Align.CENTER
        page.paragraph_format.page_break_before = True
        page.paragraph_format.space_after = Pt(8)
        if igae:
            industry = {r['code']: r['mom'] for r in sectors}
            x.p(f'Frente al mes previo, la construcción {change(industry["23"])} y las '
                f'manufacturas {change(industry["31-33"], True)}.').paragraph_format.space_after = Pt(4)
        x.p(sector_comment(sectors, parts, igae))
        x.h('Variación real por sector (%)' if igae else 'Variación real por subsector (%)')
        x.note(period.capitalize() + '. ' + source + '. Las barras muestran la tasa ' + headings[0].lower() + '.')
        with plt.rc_context({'font.family': 'Noto Sans'}):
            detail_plot(x, sectors, fields, headings)
        x.note('Nombres abreviados. ' + ('Cada sector cuenta una vez.' if igae else
               f'El acumulado compara {span.lower()} con el mismo periodo del año anterior.'))
    else:
        page = x.p('Comparación anual por actividad', 14, True, VERDE)
        page.paragraph_format.page_break_before = True
        x.bars('anual', [r['label'].replace('Generación, transmisión', 'Electricidad, agua y gas') for r in parts],
               [r['yoy'] for r in parts], '', 'Variación anual real (%) · cifras desestacionalizadas')
        x.note('INEGI, cuadro 1, p. 2. Tasas de los componentes principales.')
    x.h('Notas metodológicas')
    x.p('El INEGI ajusta cada serie de manera independiente. El peso de las actividades en el total varía, '
        'por lo que sus tasas no se suman ni se promedian.')
    x.p('El IGAE aproxima la evolución mensual de la economía con una cobertura menor que la del PIB.' if igae else
           'El IMAI cubre la industria en su conjunto. Su medición de manufacturas difiere de la EMIM.', 9, color='555555').paragraph_format.space_before = Pt(5)
    x.p(f'INEGI, boletín {f["bulletin"]}. Cuadros 1 y 2, pp. 2 y 4. Ficha metodológica, p. 5.',
        8, color='555555').paragraph_format.space_before = Pt(6)
    x.note(url)
    x.save(TITLES[key] + ' · ' + period)
