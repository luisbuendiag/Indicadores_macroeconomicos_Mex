"""Notas de Banxico e IED desde el snapshot oficial, sin inferencias causales."""
import argparse
import hashlib,json,math,os
from pathlib import Path
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx import Document
from docx.shared import Inches
from lib_format import per_long
from notas_layout import Layout
import notas_word as W
import build_auto_notes as A
from sources.inegi import label_to_ym
ROOT=Path(__file__).resolve().parents[1]
KEYS=('TIPOCAMBIO','TASA','RESERVAS','IED','REMESAS')
TITLES={'TIPOCAMBIO':'Tipo de cambio FIX','TASA':'Tasa objetivo','RESERVAS':'Reservas internacionales','IED':'Inversión extranjera directa','REMESAS':'Ingresos por remesas'}
UNITS={'TIPOCAMBIO':'Pesos por dólar','TASA':'Porcentaje','RESERVAS':'Millones de dólares','IED':'Millones de dólares','REMESAS':'Millones de dólares'}
def valid(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def facts(ind):
    key=ind['key'];k=ind['metrics']['kpi']
    series=ind.get('observations_acumulado') if key=='IED' else ind['observations']
    today=datetime.now(ZoneInfo('America/Mexico_City')).date().isoformat()
    if key == 'REMESAS':
        series = [r for r in series if valid(r['values'][0])
                  and (ym := label_to_ym(r['period'])) and ym <= today[:7]]
    else:
        series=[r for r in series if valid(r['values'][0]) and (key=='IED' or r['period']<=today)]
    if key=='IED':
        span=series[-1]['period_acumulado'].rsplit(' ',1)[0]
        series=[r for r in series if r['period_acumulado'].rsplit(' ',1)[0]==span]
    if not series or not valid(k['ultimoRaw']):raise ValueError('Serie o KPI incompleto')
    last=series[-1];v=last['values'][0]
    if key=='IED' and ind.get('data_variant')=='originalmente_publicadas':
        if len(series)>1 and series[-2]['values'][0]>0:
            expected=(v/series[-2]['values'][0]-1)*100
            if abs(expected-k['varMag'])>1e-8:raise ValueError('IED: variación y acumulados originales no concilian')

    if abs(v-k['ultimoRaw'])>0.005:raise ValueError('El último dato no concilia con la ficha')
    fmt=lambda n:f'{n:,.4f}' if key=='TIPOCAMBIO' else f'{n:,.2f}'
    reading=f'{TITLES[key]}: {fmt(v)} {"%" if key=="TASA" else UNITS[key].lower()}. Referencia: {k["ultimoP"]}.'
    label = 'Corte ' + k['ultimoP']
    extra=[]
    if key=='TIPOCAMBIO':
        delta=(v/series[-2]['values'][0]-1)*100
        extra=[f'El FIX varió {delta:+.2f}% respecto a la observación hábil anterior. '+('El aumento representa una depreciación del peso frente al dólar.' if delta>0 else 'La disminución representa una apreciación del peso frente al dólar.' if delta<0 else 'El tipo de cambio se mantuvo sin cambio.'),'El FIX es un tipo de cambio de referencia; no equivale a una cotización de compra o venta al público.']
    elif key=='TASA':
        effective_date = k.get('vigenteDesdeP')
        label = (f'Vigente desde el {per_long(effective_date)}' if effective_date
                 else f'Corte al {per_long(last["period"])}')
        reading = f'Tasa objetivo: {fmt(v)} %.'
        extra=[f'Último ajuste registrado: {k["varText"]}.','La serie registra el nivel de la tasa objetivo. Una observación diaria repetida no constituye una nueva decisión de política monetaria.']
    elif key=='RESERVAS':
        if len(last['values'])>1 and valid(last['values'][1]):extra.append(f'El cambio semanal publicado fue {last["values"][1]:+,.1f} millones de dólares.')
        extra.append('El saldo de reservas es una variable de balance. Su cambio no identifica por sí solo operaciones de intervención cambiaria.')
    elif key=='REMESAS':
        if last['period'] != k['ultimoP'] or last['period'] != ind['last_observation']:
            raise ValueError('Remesas: el último periodo no concilia con la ficha')
        _, annual, accumulated, accumulated_annual = last['values']
        if valid(annual):
            extra.append(f'La variación anual del ingreso mensual fue de {annual:+.2%}, con cifras originales.')
        if valid(accumulated):
            text = f'El acumulado de enero al mes de referencia fue de {fmt(accumulated)} millones de dólares'
            if valid(accumulated_annual):
                text += f', una variación de {accumulated_annual:+.2%} frente al mismo lapso del año previo'
            extra.append(text + '.')
    else:
        extra=[f'El dato principal corresponde al acumulado {last["period_acumulado"]}.']
        if ind.get('corte_de_comunicado'):
            extra.append('Cifra preliminar del comunicado 114 de la Secretaría de Economía, publicado el 24 de noviembre de 2026.')
        if len(last['values'])>=4 and all(valid(x) for x in last['values'][1:4]):
            amounts=last['values'][1:4]
            if abs(sum(amounts)-v)>2:raise ValueError('Los componentes de IED no concilian')
            extra.append('Del total acumulado, '+', '.join(f'{name}: {n:,.0f} millones de dólares ({n/v*100:.1f}%)' for name,n in zip(['nuevas inversiones','reinversión de utilidades','cuentas entre compañías'],amounts))+'.')
        extra.append('Los flujos registrados son revisables. La IED no representa anuncios de inversión ni el total de la formación bruta de capital fijo.')
    recent=series[-6:]
    return dict(key=key,period=ind['last_observation'],label=k['ultimoP'],value=v,reading=reading,extra=extra,series=series,table=[['Periodo',UNITS[key]]]+[[r.get('period_acumulado',r['period']),fmt(r['values'][0])] for r in recent],source=ind['url_boletin_oficial'] if ind.get('corte_de_comunicado') else ind['fuente']['link'],source_name=ind['fuente']['nombre'])


def chart_rows(f):
    count = {'IED': 8, 'RESERVAS': 52, 'REMESAS': 24}.get(f['key'], 260)
    return f['series'][-count:]


def note_recipe(template):
    from importlib.metadata import version
    import matplotlib as mpl
    from matplotlib.font_manager import FontProperties, findfont

    files = [template, Path(__file__), Path(W.__file__), Path(__file__).with_name('notas_layout.py'),
             Path(findfont(FontProperties(family='Noto Sans'))), Path(mpl.matplotlib_fname())]
    return ([hashlib.sha256(p.read_bytes()).hexdigest() for p in files],
            [version(p) for p in ('matplotlib', 'python-docx', 'numpy', 'pillow')])


def note_signature(f, recipe):
    visible = {name: value for name, value in f.items() if name != 'series'}
    visible['chart'] = [(row.get('period_acumulado', row['period']), row['values'][0]) for row in chart_rows(f)]
    data = json.dumps([visible, recipe], ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def build(f,template,out):
    x=Layout(template,out);key=f['key'];x.p(TITLES[key],bold=True,size=14);x.p(f['label'],size=10)
    x.h('Lectura del indicador');x.p(f['reading'])
    for line in f['extra']:x.bullet(line)
    x.h('Evolución reciente');
    import matplotlib.pyplot as plt
    rows = chart_rows(f)
    with plt.rc_context({'font.family':'Noto Sans','font.size':9,'axes.unicode_minus':False}):
        fig,ax=plt.subplots(figsize=(6.1,2));ys=[r['values'][0] for r in rows];xs=list(range(len(rows)))
        if key=='TASA':ax.step(xs,ys,where='post',color='#1E5B4F')
        else:ax.plot(xs,ys,color='#1E5B4F',linewidth=1.6)
        ticks=sorted(set([0,len(rows)//2,len(rows)-1]));ax.set_xticks(ticks,[rows[i].get('period_acumulado',rows[i]['period']) for i in ticks]);ax.set_ylabel(UNITS[key]);ax.spines[['top','right']].set_visible(False);ax.grid(axis='y',alpha=.2);fig.tight_layout();p=out.parent/'historia.png';fig.savefig(p,dpi=200);plt.close(fig)
    x.doc.add_picture(str(p),width=Inches(6.05));x.note('Serie del mismo concepto y unidad. '+('Mismo acumulado de cada año.' if key=='IED' else 'Observaciones disponibles en sus fechas de referencia.'))
    x.h('Últimas observaciones');x.table(f['table']);x.note('Fuente: '+f['source_name']+'. '+f['source']);
    for p in x.doc.paragraphs:
        if p.runs and p.runs[0].font.size and p.runs[0].font.size.pt==8:p.alignment=WD_ALIGN_PARAGRAPH.LEFT
    x.save(TITLES[key])
    d=Document(out)
    if len(d.inline_shapes)!=1 or len(d.tables)!=1 or [[c.text for c in r.cells] for r in d.tables[0].rows]!=f['table']:raise ValueError('El Word no concilia con la serie')
def decorate(ind,root=ROOT):
    state_path=root/'data/notas/financieras.json'
    states=json.loads(state_path.read_text()) if state_path.exists() else {};s=states.get(ind['key'],{});path=f'downloads/indicadores/{ind["key"]}/nota/{ind["key"]}_nota.docx'
    pdfpath=path.removesuffix('.docx')+'.pdf'
    pdfok=s.get('period')==ind.get('last_observation') and (root/pdfpath).exists() and hashlib.sha256((root/pdfpath).read_bytes()).hexdigest()==s.get('pdf_sha256')
    docxok=s.get('period')==ind.get('last_observation') and (root/path).exists() and hashlib.sha256((root/path).read_bytes()).hexdigest()==s.get('docx_sha256')
    ok=pdfok or docxok
    selected=pdfpath if pdfok else path
    ind.update(nota_disponible=ok,nota_causa=None if ok else 'Nota pendiente de actualizar',url_nota_individual=selected if ok else None,nota=dict(available=ok,format='pdf' if pdfok else 'docx',automatic=False,generated_from='snapshot_oficial',periodo=s.get('period'),path=selected,status='vigente' if ok else 'pendiente'))

    if ok and ind['key']=='TASA' and s.get('observed_through'):
        ind['nota']['observed_through']=s['observed_through']


def run(root=ROOT, keys=None):
    _generate(root, keys, selective=False)


def _emission_date():
    # En estas cinco notas la referencia puede ser anterior o posterior al día de emisión.
    return datetime.now(ZoneInfo('America/Mexico_City')).date().isoformat()


def _generate(root, keys, *, selective):
    keys = KEYS if keys is None else tuple(dict.fromkeys(keys))
    payload_path = root / 'data/indicadores.json'
    state_path = root / 'data/notas/financieras.json'
    initial_data = payload_path.read_bytes()
    initial_state = state_path.read_bytes() if state_path.exists() else None
    payload = json.loads(initial_data)
    states = json.loads(initial_state) if initial_state is not None else {}
    cfg = json.loads((root / 'config/notas_automaticas.json').read_bytes())
    issued = _emission_date()
    pending = set()
    try:
        A.validate_template(root, cfg, issued)
        template = root / cfg['template']
    except (ValueError, OSError, KeyError):
        template = None
        print('::warning::Se requiere el membrete institucional validado para ' + issued[:4])
    recipe = note_recipe(template) if template is not None and selective else None
    work_dir = root / '.notes-work' if selective else Path(os.environ.get('NOTES_WORK_DIR', str(root / '.notes-work')))
    documents = {}
    for key in keys:
        f = facts(payload['indicators'][key])
        if key == 'IED' and (root / 'data/ied_estatal.json').is_file():
            from ied_nacional_se import comparar
            detalle = comparar(json.loads((root / 'data/ied_estatal.json').read_bytes()), payload['indicators'][key])
            if detalle:
                f['extra'].insert(1, detalle)
        dest = root / f'downloads/indicadores/{key}/nota/{key}_nota.docx'
        prior = states.get(key) or {}
        same_file = (prior.get('period') == f['period'] and prior.get('source') == f['source']
                     and dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == prior.get('docx_sha256'))
        # Comparar el contenido publicado aunque ya no exista el membrete anterior.
        content_digest = note_signature(f, None)
        if template is None:
            if not same_file or prior.get('content_sha256') != content_digest:
                pending.add(key)
            continue
        if selective:
            signature = note_signature(f, recipe)
            if same_file and prior.get('input_sha256') == signature:
                continue
        work = work_dir / key
        work.mkdir(parents=True, exist_ok=True)
        out = work / f'{key}_nota.docx'
        build(f, template, out)
        _, pages = W.render(out, 2)
        if not 1 <= len(pages) <= 2:
            raise ValueError('Extensión inválida')
        documents[dest] = out.read_bytes()
        states[key] = dict(period=f['period'], content_sha256=content_digest, docx_sha256=hashlib.sha256(documents[dest]).hexdigest(),
                           source=f['source'], generated_at=datetime.now(timezone.utc).isoformat())
        if key == 'TASA':
            states[key]['observed_through'] = f['series'][-1]['period']
        if selective:
            states[key]['input_sha256'] = signature

    if documents:
        # No reemplazar la edición si el lote cruza el cambio de año o cambia la plantilla.
        A.validate_template(root, cfg, _emission_date())
    latest_state = state_path.read_bytes() if state_path.exists() else None
    if payload_path.read_bytes() != initial_data or latest_state != initial_state:
        raise ValueError('La edición institucional cambió mientras se preparaban las notas')
    backups = {path: path.read_bytes() if path.exists() else None for path in documents}
    backups[state_path] = initial_state
    written = []
    try:
        for path, content in documents.items():
            A.atomic(path, content)
            written.append(path)
        if documents:
            A.write_json(state_path, states)
            written.append(state_path)
        for key in keys:
            ind = payload['indicators'][key]
            decorate(ind, root)
            if key in pending:
                ind.update(nota_disponible=False, url_nota_individual=None,
                           nota_causa='Nota pendiente de actualización del membrete institucional.')
                ind['nota'].update(available=False, status='pendiente', path=None,
                                   pending_reason='membrete')
        if not selective or payload != json.loads(initial_data):
            A.write_json(payload_path, payload)
    except Exception:
        for path in reversed(written):
            previous = backups[path]
            if previous is None:
                path.unlink(missing_ok=True)
            else:
                A.atomic(path, previous)
        raise
    if pending:
        print('Notas pendientes por membrete: ' + ', '.join(sorted(pending)))
    elif selective:
        print(f'Notas regeneradas: {len(documents)}. Reutilizadas: {len(keys) - len(documents)}.')
    else:
        print('Notas financieras validadas:',', '.join(keys))


def preview(root, keys=None):
    root = Path(root).resolve()
    if root.is_relative_to(ROOT) or ROOT.is_relative_to(root):
        raise ValueError('La prueba requiere una copia separada del proyecto')
    outputs = [root / 'data/indicadores.json', root / 'data/notas/financieras.json',
               root / '.notes-work', root / '.notes-work/.notas.lock']
    for key in (keys or KEYS):
        outputs.extend([root / f'downloads/indicadores/{key}/nota/{key}_nota.docx',
                        root / '.notes-work' / key])
    if any(not path.resolve().is_relative_to(root) for path in outputs):
        raise ValueError('Las salidas de la prueba deben pertenecer a la copia')
    run_selective(root, keys)


def run_selective(root=ROOT, keys=None):
    import fcntl
    work_dir = root / '.notes-work'
    work_dir.mkdir(exist_ok=True)
    with (work_dir / '.notas.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _generate(root, keys, selective=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--key', action='append', choices=KEYS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--selectiva', action='store_true', help='Reutilizar notas vigentes de la edición institucional')
    mode.add_argument('--prueba-selectiva', type=Path, metavar='COPIA',
                        help='Reutilizar las notas válidas solo en una copia aislada del proyecto')
    args = parser.parse_args()
    if args.selectiva:
        run_selective(ROOT, args.key)
    elif args.prueba_selectiva:
        preview(args.prueba_selectiva, args.key)
    else:
        run(keys=args.key)
