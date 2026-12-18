const calendar = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/Mexico_City", year: "numeric", month: "2-digit", day: "2-digit",
});
export const civilDay = date => calendar.format(date);
const officialDate = new Intl.DateTimeFormat("es-MX", {
  timeZone: "America/Mexico_City", day: "numeric", month: "long", year: "numeric",
});
function sameDate(date, iso) {
  return date === iso || date?.toLowerCase() === officialDate.format(new Date(iso + "T12:00:00Z"));
}

// El respaldo anual usa «Noviembre 2026» y Sala de Prensa «Noviembre de 2026».
function samePeriod(a, b) {
  if (a === b) return true;
  const monthly = /^(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre) (?:de )?([0-9]{4})$/i;
  const left = monthly.exec(a), right = monthly.exec(b);
  return Boolean(left && right && left[1].toLowerCase() === right[1].toLowerCase() && left[2] === right[2]);
}

export function dailyRows(state, now = new Date()) {
  const day = civilDay(now);
  const indicators = state.data.indicators;
  const published = new Map(), revisions = [];
  let pending = false;
  for (const event of state.calendario?.events || []) {
    if (event.publication_date !== day || event.solo_agenda || event.usar_para_frescura === false) continue;
    const key = event.indicator, ind = indicators[key];
    if (!ind || !event.reference_period) continue;
    const weekly = key === "RESERVAS" && ind.fecha_ultima_observacion && sameDate(event.reference_period, ind.fecha_ultima_observacion);
    const confirmed = event.publication_confirmed === true &&
      sameDate(ind.fecha_publicacion_oficial, day) && samePeriod(ind.periodo_referencia_oficial, event.reference_period);
    const kpi = ind.metrics?.kpi;
    if ((!weekly && !confirmed) || ind.estado !== "ACTUALIZADO" || !Number.isFinite(kpi?.ultimoRaw) ||
        !kpi.ultimoFmt || !kpi.ultimoP) {
      if (event.publication_verification !== "fuera_de_alcance") pending = true;
      continue;
    }
    const note = ind.nota;
    const valid = note?.available && note.status === "vigente" && note.path === ind.url_nota_individual &&
      [kpi.ultimoP, ind.fecha_ultima_observacion, ind.periodo_referencia_oficial].filter(Boolean).includes(note.periodo);
    const source = ind.url_boletin_oficial || event.url || ind.url_fuente_oficial;
    published.set(key, {key, period: kpi.ultimoP, value: kpi.ultimoFmt,
      note: valid && /^downloads\/indicadores\/[A-Z0-9_]+\/nota\/[\w.-]+\.docx$/.test(note.path) ? note.path : null,
      source: /^https:\/\//.test(source) ? source : null});
  }
  for (const [key, change] of Object.entries(state.revisiones?.ultimas || {})) {
    const at = new Date(change.edicion);
    if (indicators[key] && change.n > 0 && Number.isFinite(at.getTime()) && civilDay(at) === day) revisions.push(key);
  }
  return {day, published: [...published.values()], pending, revisions};
}

export function mountDaily(el, host, state, labels) {
  const block = el("section", {class:"panel", "aria-label":"Publicaciones del día"});
  let shown;
  function refresh() {
    const model = dailyRows(state);
    if (model.day === shown) return;
    shown = model.day;
    if (!model.published.length && !model.revisions.length && !model.pending) {
      block.remove();
      return;
    }
    block.replaceChildren(el("h3", {}, "Publicaciones del día · " + shown.split("-").reverse().join("/")));
    for (const {key, period, value, note, source} of model.published) {
      block.append(el("p", {}, el("a", {href:"#"+key}, labels[key] || key),
        " · " + period + " · ", el("strong", {}, value),
        note ? el("a", {href:note, download:""}, " · Nota Word") : null,
        source ? el("a", {href:source, target:"_blank", rel:"noopener noreferrer"}, " · Fuente oficial") : null));
    }
    if (model.pending) block.append(el("p", {class:"muted"}, "Hay publicaciones programadas aún sin confirmar en esta edición."));
    if (model.revisions.length) {
      const p = el("p", {}, el("strong", {}, "Revisiones de cifras anteriores"));
      for (const key of model.revisions) p.append(" · ", el("a", {href:"#"+key}, labels[key] || key));
      block.append(p);
    }
    host.prepend(block);
  }
  refresh();
  window.addEventListener("pageshow", refresh);
  window.addEventListener("hashchange", refresh);
  document.addEventListener("visibilitychange", refresh);
  window.setInterval(refresh, 60000);
}
