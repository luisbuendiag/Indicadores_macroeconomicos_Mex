"""Word de dos páginas con cuadros, bullets y visuales de encuestas."""
from notas_word import fecha_boletin
from docx import Document
from docx.shared import Pt,Inches,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH as ALIGN
import notas_word as W
from notas_imoam import period_text

def movement(value, *, points=False, plural=False):
    if value == 0:
        return 'se mantuvieron sin cambio' if plural else 'se mantuvo sin cambio'
    if value > 0:
        verb = 'subieron' if plural else 'subió'
    else:
        verb = 'bajaron' if plural else 'bajó'
    unit = ('punto' if abs(value) == 1 else 'puntos') if points else '%'
    return f'{verb} {abs(value):.1f}\u00a0{unit}'


def scope(n):
    return ('en ningún sector', 'en un sector', 'en dos sectores',
            'en tres sectores', 'en los cuatro sectores')[n]


def threshold(subject, n, above):
    relation = 'superó' if above else 'quedó por debajo de'
    return f'{subject} {"no " if not n else ""}{relation} 50 puntos {scope(n)}.'


def confidence_change(rows):
    changes = [r['mom'] for r in rows]
    if len(set(changes)) == 1:
        return 'Frente al mes anterior, la confianza ' + movement(changes[0], points=True) + ' en los cuatro sectores.'
    if all(v < 0 for v in changes):
        lead = 'Frente al mes anterior, la confianza bajó en los cuatro sectores.'
    elif all(v > 0 for v in changes):
        lead = 'Frente al mes anterior, la confianza subió en los cuatro sectores.'
    else:
        counts = ((sum(v > 0 for v in changes), 'subió'), (sum(v < 0 for v in changes), 'bajó'),
                  (changes.count(0), 'se mantuvo sin cambio'))
        clauses = [verb + ' ' + scope(n) for n, verb in counts if n]
        return 'Frente al mes anterior, la confianza ' + ', '.join(clauses[:-1]) + ' y ' + clauses[-1] + '.'
    extreme = max(changes, key=abs)
    if changes.count(extreme) == 1:
        direction = 'mayor alza' if extreme > 0 else 'mayor caída'
        label = rows[changes.index(extreme)]['label'].lower()
        unit = 'punto' if abs(extreme) == 1 else 'puntos'
        lead += f' La {direction} se observó en {label} ({abs(extreme):.1f} {unit}).'
    return lead


def manufacturing_count(f):
    positive = f['counts']['producción al alza']
    both = f['counts']['producción y empleo al alza']
    number = len(f['sectors'])
    if not positive:
        return f'La producción no creció en ninguno de los {number} subsectores.'
    first = f'La producción creció en {positive} de los {number} subsectores.'
    if both == positive:
        return first + (' En ese mismo subsector también creció el empleo.' if positive == 1
                        else ' En todos ellos también creció el empleo.')
    if not both:
        return first + ' En ninguno de ellos aumentó el empleo.'
    return first + f' En {both} de ellos también aumentó el empleo.'


def selected_rows(sectors):
    ordered = sorted(sectors, key=lambda r: (r['production'], r['code']), reverse=True)
    return ordered[:3] + ordered[-3:]


def tables(f):
    rows=f['rows']
    if f['indicator']=='EMIM':
        selected = selected_rows(f['sectors'])
        return [
            [['Variable','Mensual (%)','Anual (%)']]+[[r['label'],f'{r["mom"]:.1f}',f'{r["yoy"]:.1f}'] for r in rows],
            [['Variable','Índice original','Anual original (%)']]+[[r['label'],f'{r["index"]:.1f}',f'{r["original"]:.1f}'] for r in rows],
            [['Subsector','Producción (%)','Empleo (%)']]+[[r['label'],f'{r["production"]:.1f}',f'{r["employment"]:.1f}'] for r in selected]]
    def c(sector,label):return next(r['level'] for r in f['components'] if r['sector']==sector and r['label']==label)
    return [
        [['Sector y serie','Nivel (pts)','Mensual (pts)','Anual (pts)']]+[[r['label']+(' (D)' if r['series']=='desestacionalizada' else ' (O)'),f'{r["level"]:.1f}',f'{r["mom"]:.1f}',f'{r["yoy"]:.1f}'] for r in rows],
        [['Sector','Invertir¹','Empresa hoy','Empresa futura']]+[[r['label']]+[f'{c(r["label"],s):.1f}' for s in ['Momento para invertir','Situación presente de la empresa','Situación futura de la empresa']] for r in rows]]

def build(f,url,template,out):
    W.fonts()
    import matplotlib.pyplot as plt
    doc=Document(template)
    for node in list(doc.element.body):
        if node.tag!=qn('w:sectPr'):doc.element.body.remove(node)
    for st in doc.styles:
        if st.type==1:st.font.name='Noto Sans';st.font.size=Pt(11)
    def p(text='',size=11,bold=False,color='000000',keep=False):
        x=doc.add_paragraph();x.alignment=ALIGN.JUSTIFY
        pf=x.paragraph_format;pf.space_before=Pt(0);pf.space_after=Pt(0);pf.line_spacing=1;pf.keep_with_next=keep
        r=x.add_run(text);r.font.name='Noto Sans';r.font.size=Pt(size);r.bold=bold;r.font.color.rgb=RGBColor.from_string(color);return x
    def h(t):p('',6.5);p(t,bold=True,color='10312B',keep=True)
    def note(t):p(t,8,color='666666')
    # Lista nativa independiente de estilos/IDs específicos del machote.
    numbering=doc.part.numbering_part.element
    aid=max([int(n.get(qn('w:abstractNumId'))) for n in numbering.findall(qn('w:abstractNum'))]+[-1])+1
    nid=max([int(n.get(qn('w:numId'))) for n in numbering.findall(qn('w:num'))]+[0])+1
    a=OxmlElement('w:abstractNum');a.set(qn('w:abstractNumId'),str(aid));lvl=OxmlElement('w:lvl');lvl.set(qn('w:ilvl'),'0')
    for tag,val in [('numFmt','bullet'),('lvlText','•'),('suff','space')]:
        n=OxmlElement('w:'+tag);n.set(qn('w:val'),val);lvl.append(n)
    a.append(lvl);numbering.append(a);n=OxmlElement('w:num');n.set(qn('w:numId'),str(nid));x=OxmlElement('w:abstractNumId');x.set(qn('w:val'),str(aid));n.append(x);numbering.append(n)
    def bullet(t):
        x=p(t);pr=OxmlElement('w:numPr')
        for tag,val in [('ilvl','0'),('numId',str(nid))]:
            n=OxmlElement('w:'+tag);n.set(qn('w:val'),val);pr.append(n)
        x._p.get_or_add_pPr().append(pr)
    def table(data,hero=False):
        t=doc.add_table(rows=0,cols=len(data[0]));t.autofit=False
        widths={2:[3.05,3.05],3:[2.87,1.50,1.73],4:[2.23,1.08,1.31,1.48]}[len(data[0])]
        for col,w in zip(t.columns,widths):col.width=Inches(w)
        for i,row in enumerate(data):
            rr=t.add_row();rr._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
            for j,(c,txt,w) in enumerate(zip(rr.cells,row,widths)):
                c.width=Inches(w);c.text=str(txt);shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'10312B' if hero or i==0 else ('F4F4F2' if i%2 else 'FFFFFF'));c._tc.get_or_add_tcPr().append(shade)
                for x in c.paragraphs:
                    x.paragraph_format.space_before=Pt(0);x.paragraph_format.space_after=Pt(0);x.paragraph_format.line_spacing=1
                    if j and not hero:x.alignment=ALIGN.RIGHT
                    for r in x.runs:r.font.name='Noto Sans';r.font.size=Pt(10 if hero else 8);r.bold=hero or i==0;r.font.color.rgb=RGBColor.from_string('FFFFFF' if hero or i==0 else '000000')
        return t
    def plot(name,labels,vals,title,unit,other=None):
        with plt.rc_context({'font.family':'Noto Sans','font.size':9,'axes.unicode_minus':False}):
            fig,ax=plt.subplots(figsize=(6.1,1.62 if len(vals)<=4 else 2.1));ys=list(range(len(vals)))
            if other is None:ax.barh(ys,vals,color=['#235B4C' if v>=0 else '#611232' for v in vals])
            else:
                ax.barh([y-.17 for y in ys],vals,height=.32,color='#235B4C')
                ax.barh([y+.17 for y in ys],other,height=.32,color='#A57F2C')
                if name == 'expectativas':
                    ax.axvline(50,color='#611232',ls='--',lw=1)
            ax.set_yticks(ys,labels);ax.invert_yaxis();ax.set_title(title,fontsize=11,color='#10312B');ax.set_xlabel(unit)
            ax.axvline(0,color='#888888',lw=.6)
            values=vals+(other or [])+([50] if name == 'expectativas' else []);pad=max(1,max(abs(v) for v in values))*.31;ax.set_xlim(min(0,min(values))-pad,max(0,max(values))+pad)
            for i,v in enumerate(vals):ax.text(v,i if other is None else i-.17,f' {v:.1f}' if v>=0 else f'{v:.1f} ',va='center',ha='left' if v>=0 else 'right',fontsize=8)
            if other:
                for i, v in enumerate(other):
                    ax.text(v, i+.17, f' {v:.1f}' if v >= 0 else f'{v:.1f} ', va='center',
                            ha='left' if v>=0 else 'right', fontsize=8)
            ax.spines[['top','right']].set_visible(False);fig.tight_layout();path=out.parent/(name+'.png');fig.savefig(path,dpi=300);plt.close(fig)
        doc.add_picture(str(path),width=Inches(6.05))
    key=f['indicator'];rows=f['rows'];data=tables(f)
    hero=rows[0] if key=='EMIM' else f['globalrow']
    table([[key+' · '+period_text(f['ym']).capitalize(),'INEGI · '+fecha_boletin(f['publication_date'])],
           [f'Producción mensual {hero["mom"]:.1f}%' if key=='EMIM' else f'IGOEC {hero["level"]:.1f} puntos',f'Anual {hero["yoy"]:.1f}'+('%' if key=='EMIM' else ' puntos')]],True)
    p('Encuesta Mensual de la Industria Manufacturera' if key=='EMIM' else 'Confianza empresarial',bold=True,color='10312B')
    def headline(text):
        title = p(text, 13, True, '10312B', keep=True)
        title.alignment = ALIGN.CENTER
        title.paragraph_format.space_before = Pt(6)
        title.paragraph_format.space_after = Pt(4)
    if key=='EMIM':
        headline(f'En un año, la producción {movement(rows[0]["yoy"])} y el empleo '
                 f'{movement(rows[1]["yoy"])}')
        note('Variaciones anuales con cifras desestacionalizadas.')
        h('Resumen ejecutivo')
        bullet(f'Frente al mes previo, la producción {movement(rows[0]["mom"])} '
               f'y el personal ocupado {movement(rows[1]["mom"])}.')
        bullet(f'A tasa anual, las horas trabajadas {movement(rows[2]["yoy"], plural=True)} '
               f'y las remuneraciones medias reales {movement(rows[3]["yoy"], plural=True)}.')
        h('Producción y condiciones laborales')
        table(data[0]);note('Fuente: INEGI, cuadro 1, p. 3. Comparaciones desestacionalizadas; tasas publicadas, sin sumar componentes.')
        plot('anual',[r['label'] for r in rows],[r['yoy'] for r in rows],'Balance anual de las cuatro variables','Variación anual (%) · cifras desestacionalizadas')
        h('Cifras originales del sector manufacturero')
        table(data[1])
        note(f'INEGI, cuadro 2, p. 4. Índices originales ({f["base"]} = 100). Cifras preliminares.')
        prod = rows[0]
        if prod['original'] * prod['yoy'] < 0:
            p(f'Sin ajuste estacional, la producción {movement(prod["original"])} anual. '
              'La diferencia de signo corresponde a dos series con distinto tratamiento estacional.')
        p(manufacturing_count(f)).paragraph_format.space_before = Pt(4)
        note('Cambios anuales en cifras originales. Cada subsector cuenta una vez, sin ponderar su tamaño.')
        doc.add_page_break()
        h('Desempeño por subsector')
        headline('Producción y empleo en seis subsectores')
        p('Tasas anuales en cifras originales. La selección reúne las tres tasas de producción más altas '
          'y las tres más bajas entre los 21 subsectores.')
        table(data[2])
        note('INEGI, cuadro 2, p. 4. En caso de empate se utiliza el orden del código de actividad.')
        selected = selected_rows(f['sectors'])
        plot('subsectores',[r['label'] for r in selected],[r['production'] for r in selected],
             'Producción y personal ocupado', 'Variación anual (%) · producción en verde y empleo en dorado',
             [r['employment'] for r in selected])
        h('Lectura sectorial')
        for r in (selected[0], selected[-1]):
            bullet(f'En {r["label"].lower()}, la producción {movement(r["production"])} '
                   f'y el personal ocupado {movement(r["employment"])}.')
        note('Las tasas de cada subsector miden su propio cambio. Su contribución al total depende de su peso.')
        h('Notas metodológicas')
        p('El INEGI descuenta el efecto de los precios en las remuneraciones medias mediante el INPC. '
          'Para estimar la productividad se requiere información comparable de producción y trabajo.')
        note('Cifras originales preliminares. Los agregados desestacionalizados se ajustan de forma independiente. El empleo EMIM no equivale a puestos afiliados al IMSS. La encuesta manufacturera no mide toda la actividad industrial.')
    else:
        headline(f'La confianza empresarial {movement(hero["mom"], points=True)} en el mes')
        h('Resumen ejecutivo')
        p(f'El Indicador Global de Opinión Empresarial de Confianza (IGOEC) se ubicó en '
          f'{hero["level"]:.1f} puntos con ajuste estacional. Frente a un año antes, '
          f'{movement(hero["yoy"], points=True)}.')
        streak = f.get('igoec_streak')
        if streak:
            bullet(f'El IGOEC acumuló {streak["months"]} meses consecutivos por {streak["side"]} de 50 puntos.')

        bullet(confidence_change(rows))
        below = sum(r['level'] < 50 for r in rows)
        above = sum(r['level'] > 50 for r in rows)
        if above + below == 0:
            bullet('Los cuatro indicadores sectoriales se situaron en 50 puntos.')
        else:
            bullet(threshold('El indicador de confianza', max(above, below), above > below))
        h('Confianza por sector')
        table(data[0])
        note('D indica cifras desestacionalizadas y O, cifras originales. INEGI, indicador global en p. 1 '
             'y cuadros 1 a 4 en pp. 2 a 4. Las diferencias se expresan en puntos.')
        plot('mensual',[r['label'] for r in rows],[r['mom'] for r in rows],'Diferencia mensual de la confianza por sector','Puntos · con ajuste estacional solo en manufacturas')
        h('Lectura del umbral')
        p('Un valor superior a 50 puntos refleja una percepción favorable. Por debajo de ese umbral, '
          'la percepción es menos favorable. El INEGI calcula el IGOEC como un promedio ponderado '
          'de los cuatro indicadores sectoriales.')
        doc.add_page_break();h('Percepciones de inversión y de la empresa')
        table(data[1]);note('Niveles en puntos. ¹ Inversión: manufacturas y construcción ajustadas; comercio y servicios originales. Empresa presente y futura: originales en los cuatro sectores. Fuente: cuadros 1–4.')
        def comp(label):return [next(c['level'] for c in f['components'] if c['sector']==r['label'] and c['label']==label) for r in rows]
        present=comp('Situación presente de la empresa');future=comp('Situación futura de la empresa')
        plot('expectativas',[r['label'] for r in rows],present,'Situación presente y futura de la empresa','Puntos · presente verde y futura dorado · originales · umbral 50',future)
        h('Balance de expectativas')
        now, later = sum(v > 50 for v in present), sum(v > 50 for v in future)
        if now == later == 4:
            bullet('En los cuatro sectores, tanto la percepción sobre la situación actual de la empresa '
                   'como la expectativa sobre su futuro superaron los 50 puntos.')
        else:
            bullet(threshold('La percepción sobre la situación actual de la empresa', now, True))
            bullet(threshold('La expectativa sobre la situación futura de la empresa', later, True))
        invest = comp('Momento para invertir')
        bullet(threshold('La valoración del momento para invertir', sum(v < 50 for v in invest), False))
        h('Notas metodológicas')
        p('Los resultados reflejan opiniones sobre la empresa y su entorno. El INEGI calcula los cambios con cifras sin redondear. Por ello pueden diferir de la resta de los niveles publicados.')
        p('El IGOEC y la confianza manufacturera se presentan con ajuste estacional. Para la confianza de construcción, '
          'comercio y servicios se utilizan cifras originales. Los datos originales del mes son preliminares.')
        note('La situación presente de la empresa es una percepción del informante; la situación futura es una expectativa. No se atribuyen causalidad, crecimiento observado ni aportaciones sectoriales a estos índices.')
    p('',6.5)
    note(f'INEGI, boletín {f["bulletin"]}, publicado el {fecha_boletin(f["publication_date"])}. Cuadros y metodología de la misma edición. Cifras sujetas a revisión.')
    note(url);doc.core_properties.title=key+' '+f['period'];doc.save(out)

def validate(f,doc):
    expected=tables(f)
    if len(doc.tables)!=len(expected)+1 or len(doc.inline_shapes)!=2:raise ValueError('Faltan cuadros o visuales')
    for actual,wanted in zip(doc.tables[1:],expected):
        if [[c.text for c in r.cells] for r in actual.rows]!=wanted:raise ValueError('El cuadro Word difiere del boletín')
