// assets/js/calendar.js - Modulo de calendario de publicaciones (ES)
// UI/UX redisenada para data/calendario.json; compatible con data/calendario_publicaciones.json
import { downloadCalendar } from "./calendar-export.js?v=calendario-word-20261105";
import { ORDER, LABELS, SIGLA } from "./config.js";


const MES_NOMBRES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const MES_CORTOS = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"];
const DIA_CORTOS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"];

const FILE_ICON = (letter) => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" role="img"><title>${letter}</title><path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><polyline points="13 2 13 9 20 9"/><text x="12" y="17" font-size="8" font-family="sans-serif" font-weight="700" text-anchor="middle" fill="currentColor">${letter}</text></svg>`;

const SHORT_LABELS = {
  IMAI:"Actividad industrial", IGAE:"Actividad económica", IMOAM:"Actividad manufacturera oportuna",
  IOAE:"Actividad económica oportuna", EMIM:"Industria manufacturera", CONSUMO:"Consumo privado",
  INPC:"Precios al consumidor", INPP:"Precios al productor", EMOE:"Confianza empresarial"
};
const DEFAULT_CATEGORIES = {
  "Actividad económica": "#0d47a1",
  "Precios": "#b71c1c",
  "Consumo e inversión": "#1b5e20",
  "Mercado laboral": "#e65100",
  "Sector externo": "#4a148c",
  "Financiero": "#006064",
};

// Mapa de respaldo por clave cuando el evento no trae categoria
const CATEGORY_BY_CLAVE = {
  PIB: "Actividad económica",
  PIBSEC: "Actividad económica",
  SIC: "Actividad económica",
  IGAE: "Actividad económica",
  IMAI: "Actividad económica",
  IOAE: "Actividad económica",
  EMOE: "Actividad económica",
  INPC: "Precios",
  INPP: "Precios",
  CONSUMO: "Consumo e inversión",
  IMFBCF: "Consumo e inversión",
  DESOCUP: "Mercado laboral",
  BCMM: "Sector externo",
  BALANZA: "Sector externo",
  IED: "Sector externo",
  TIPOCAMBIO: "Financiero",
  TASA: "Financiero",
  RESERVAS: "Financiero",
};

const calState = {
  category: "",
  source: "",
  frequency: "",
  indicator: "",
  mode: "mensual",
  months: 1,
  sort: { col: "fecha", dir: 1 },
  current: null,
};

// ---------- Helpers de fecha ----------
export function parseIso(iso) {
  if (!iso) return null;
  const m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (m) return new Date(parseInt(m[1], 10), parseInt(m[2], 10) - 1, parseInt(m[3], 10));
  const d = new Date(iso);
  if (!isNaN(d.getTime())) return d;
  return null;
}

export function displayDate(iso) {
  const d = parseIso(iso);
  if (!d) return iso || "—";
  return `${d.getDate()} de ${MES_NOMBRES[d.getMonth()]} de ${d.getFullYear()}`;
}

export function shortDate(iso) {
  const d = parseIso(iso);
  if (!d) return iso || "—";
  return `${String(d.getDate()).padStart(2, "0")} ${MES_CORTOS[d.getMonth()]} ${String(d.getFullYear()).slice(-2)}`;
}

// Para comparaciones sin problemas de zona horaria
function compareDate(iso) {
  return iso ? new Date(`${iso}T00:00:00`) : null;
}

function monthKey(year, month) {
  return `${year}-${String(month).padStart(2, "0")}`;
}

function isSameMonth(d, year, month) {
  return d && d.getFullYear() === year && d.getMonth() + 1 === month;
}

function addMonths(year, month, delta) {
  const d = new Date(year, month - 1 + delta, 1);
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
}

// ---------- Estado y normalizacion ----------
function getCal(ctx) {
  return ctx.state.calendario || {};
}

function rawEvents(ctx) {
  const cal = getCal(ctx);
  if (Array.isArray(cal.events)) return cal.events;
  if (Array.isArray(cal.items)) return cal.items;
  return [];
}

function rawRules(ctx) {
  const cal = getCal(ctx);
  if (Array.isArray(cal.rules)) return cal.rules;
  // El esquema antiguo incluye reglas dentro de items
  if (Array.isArray(cal.items)) return cal.items.filter((it) => (it.estatus || it.type) === "regla");
  return [];
}

export function normalizeEvent(e) {
  const clave = (e.clave || e.indicator || e.sigla || "").toString().trim();
  const isRule = (e.type === "rule" || e.estatus === "regla");
  const fechaIso = e.fecha_iso || e.publication_date || e.fecha || null;
  let anio = e.anio;
  let mes = e.mes;
  if (fechaIso && (!anio || !mes)) {
    const d = parseIso(fechaIso);
    if (d) { anio = d.getFullYear(); mes = d.getMonth() + 1; }
  }
  const cat = e.categoria || e.category || CATEGORY_BY_CLAVE[clave] || "";
  const src = e.source || e.fuente || e.institucion || e.institution || "";
  return {
    clave,
    indicador: e.indicador || e.product || e.producto || e.name || e.program || clave,
    producto: e.producto || e.product || e.name || e.indicador || clave,
    program: e.program || e.programa || "",
    fecha_publicacion: e.fecha_publicacion || e.publication_date_display || displayDate(fechaIso),
    fecha_iso: fechaIso,
    anio,
    mes,
    periodo_referencia: referenceLabel(e),
    periodo_referencia_fuente: e.periodo_referencia || e.reference_period || e.period || "",
    frecuencia: /trimestre/i.test(e.periodo_referencia || e.reference_period || e.period || "") ? "Trimestral" : (e.frecuencia || e.frequency || ""),
    sigla: SIGLA[clave] || clave,
    nombre_corto: (e.producto || e.product || "").includes("trimestrales") ? "Resultados trimestrales" :
      (e.producto || e.product || "").includes("sin boletín") ? "Datos sin boletín" : (SHORT_LABELS[clave] || LABELS[clave] || clave),
    situacion: publicationSituation(e),
    estatus: e.publication_confirmed === false && (e.estatus || e.status) === "publicado"
      ? "sin_confirmar" : (e.estatus || e.status || ""),
    source: src,
    institucion: e.institucion || e.institution || src,
    categoria: cat,
    url_boletin: e.publication_evidence_url || e.url_boletin || e.url || "",
    comentario: e.comentario || e.notes || "",
    deliverables: Array.isArray(e.deliverables) ? e.deliverables : [],
    type: isRule ? "rule" : (e.type || "event"),
    raw: e,
  };
}

function normalizeRule(r) {
  const clave = (r.indicator || r.clave || r.sigla || "").toString().trim();
  return {
    clave,
    indicador: r.name || r.product || r.producto || r.indicador || clave,
    producto: r.product || r.producto || r.name || clave,
    regla_publicacion: r.rule_text || r.regla_publicacion || "",
    frecuencia: r.frequency || r.frecuencia || "",
    institucion: r.institution || r.institucion || r.source || "",
    categoria: r.category || r.categoria || CATEGORY_BY_CLAVE[clave] || "",
    url: r.url || r.url_boletin || "",
    type: "rule",
    raw: r,
  };
}

function getEvents(ctx) {
  return rawEvents(ctx).filter((e) => (e.type || e.estatus) !== "regla").map(normalizeEvent);
}

function getRules(ctx) {
  return rawRules(ctx).map(normalizeRule);
}

function getRulesForKey(ctx, key) {
  return getRules(ctx).filter((r) => r.clave === key);
}

function getEventsForKey(ctx, key) {
  return getEvents(ctx).filter((e) => e.clave === key).sort((a, b) => (b.fecha_iso || "").localeCompare(a.fecha_iso || ""));
}

function asOfIso(ctx) {
  return getCal(ctx).as_of || getCal(ctx).actualizado || null;
}

function asOfDate(ctx) {
  const iso = asOfIso(ctx);
  return iso ? compareDate(iso) : new Date();
}

function getCategoriesMap(ctx) {
  return getCal(ctx).categories || DEFAULT_CATEGORIES;
}

// ---------- Estatus y color ----------
export function statusLabel(st) {
  if (st === "publicado") return "Publicado";
  if (st === "proximo" || st === "próximo") return "Próxima publicación";
  if (st === "pendiente") return "Pendiente";
  if (st === "sin_confirmar") return "Publicación sin confirmar";
  if (st === "no_anunciada") return "Fecha oficial no anunciada";
  if (st === "evento") return "Decisión / anuncio";
  if (st === "reprogramado") return "Reprogramado";
  if (st === "regla") return "Regla de publicación";
  return st || "—";
}

export function statusClass(st) {
  const s = (st || "").toString().toLowerCase().trim();
  if (["publicado"].includes(s)) return "publicado";
  if (["proximo", "próximo", "pendiente", "sin_confirmar"].includes(s)) return "próximo";
  if (["no_anunciada"].includes(s)) return "no_anunciada";
  if (["evento"].includes(s)) return "evento";
  if (["reprogramado"].includes(s)) return "reprogramado";
  return s || "na";
}

function statusChip(st) {
  const cls = statusClass(st);
  return el("span", { class: `cal-status ${cls}` }, statusLabel(st));
}

function sourceDotClass(status) {
  const s = (status || "").toString().toLowerCase().trim();
  if (s === "ok") return "ok";
  if (["warning", "warn"].includes(s)) return "warn";
  if (["error", "fail"].includes(s)) return "error";
  return "ok";
}

export function categoryColor(ctx, category) {
  const map = getCategoriesMap(ctx);
  if (category && map[category]) return map[category];
  return DEFAULT_CATEGORIES[category] || "#5c5f6a";
}

function shortSource(ev) {
  const s = (ev.source || ev.institucion || ev.institution || "").toString().toLowerCase();
  if (/inegi/.test(s)) return "INEGI";
  if (/banxico/.test(s)) return "Banxico";
  if (/secretar[ií]a de econom[ií]a|direccion general de inversion|se/.test(s)) return "SE";
  if (/banco de méxico|banco de mexico/.test(s)) return "Banxico";
  return ev.source || ev.institucion || ev.institution || "";
}

// ---------- Wrappers de compatibilidad con app.js ----------
export function nextPublication(ctx, key) {
  const asOf = asOfDate(ctx);
  const events = getEventsForKey(ctx, key).filter((c) => {
    if (["próximo", "no_anunciada"].includes(c.estatus)) return true;
    if (c.estatus === "evento" && c.fecha_iso) {
      const d = compareDate(c.fecha_iso);
      return d && d > asOf;
    }
    return c.estatus === "próximo";
  });
  events.sort((a, b) => (a.fecha_iso || "9999-12-31").localeCompare(b.fecha_iso || "9999-12-31"));
  return events[0] || null;
}

export function upcomingPublications(ctx, n = 8) {
  const asOf = asOfDate(ctx);
  const events = getEvents(ctx).filter((c) => {
    if (["próximo", "pendiente", "no_anunciada"].includes(c.estatus)) return true;
    if (c.estatus === "evento" && c.fecha_iso) {
      const d = compareDate(c.fecha_iso);
      return d && d >= asOf;
    }
    return false;
  });
  events.sort((a, b) => (a.fecha_iso || "9999-12-31").localeCompare(b.fecha_iso || "9999-12-31"));
  return events.slice(0, n);
}

export function calendarioDisponible(ctx, ind) {
  if (!ind) return false;
  if (ind.regla_publicacion) return true;
  if (ind.proxima_publicacion) return true;
  if (ind.observations_original && ind.observations_original.length) return true;
  if (getEventsForKey(ctx, ind.key).some((c) => c.fecha_iso || c.url_boletin)) return true;
  if (getRulesForKey(ctx, ind.key).length) return true;
  return false;
}

export function openCalendarioFiltro(ctx, ind) {
  ctx.openModal(`Calendario de publicaciones · ${ind.nombre}`, buildCalendarioPanel(ctx, ind));
}

export function buildCalendarioPanel(ctx, ind) {
  const all = getEventsForKey(ctx, ind.key).filter((c) => c.type !== "rule");
  const rule = getRulesForKey(ctx, ind.key)[0];
  const asOf = asOfDate(ctx);

  const isFuture = (c) => c.fecha_iso && compareDate(c.fecha_iso) > asOf;
  const latest = all.find((c) => c.estatus === "publicado" || (c.estatus === "evento" && !isFuture(c)));
  const nextCandidates = all.filter((c) =>
    ["próximo", "no_anunciada"].includes(c.estatus) || (c.estatus === "evento" && isFuture(c))
  );
  const next = nextCandidates.sort((a, b) => (a.fecha_iso || "9999-12-31").localeCompare(b.fecha_iso || "9999-12-31"))[0];

  const wrap = el("div", { class: "ind-cal" });

  const hero = el("div", { class: "cal-hero" });
  hero.append(el("div", { class: "cal-hero-lbl" }, ind.nombre));
  if (latest) {
    hero.append(el("div", { class: "cal-hero-date" }, latest.fecha_publicacion));
    const lbl = latest.estatus === "evento" ? "Última decisión" : "Última publicación";
    hero.append(el("div", {}, `${lbl}: ${latest.periodo_referencia} · ${statusLabel(latest.estatus)}`));
    if (latest.url_boletin) {
      hero.append(el("a", { href: latest.url_boletin, target: "_blank", rel: "noopener" }, "Comunicado / boletín oficial"));
    }
  }
  if (next) {
    if (next.estatus === "no_anunciada") {
      hero.append(el("div", { class: "cal-hero-ind" }, `Próxima publicación: ${next.periodo_referencia}`));
      hero.append(el("div", { class: "cal-hero-src" }, next.comentario || "Próxima fecha oficial no anunciada"));
    } else if (next.estatus === "evento") {
      hero.append(el("div", { class: "cal-hero-ind" }, `Próxima decisión: ${next.fecha_publicacion} · ${next.periodo_referencia}`));
      hero.append(el("div", { class: "cal-hero-src" }, `${next.producto} — ${next.institucion}`));
    } else {
      hero.append(el("div", { class: "cal-hero-ind" }, `Próxima publicación: ${next.fecha_publicacion} · ${next.periodo_referencia}`));
      hero.append(el("div", { class: "cal-hero-src" }, `${next.producto} — ${next.institucion}`));
    }
  } else if (!latest) {
    hero.append(el("div", { class: "muted" }, "Sin fechas registradas para este indicador."));
  }

  if (rule || ind.regla_publicacion) {
    hero.append(el("div", { class: "cal-hero-rule" }, `Frecuencia: ${ind.frecuencia_original || ind.frecuencia} · ${rule?.regla_publicacion || ind.regla_publicacion}`));
  }
  if (ind.fecha_ultima_observacion) {
    hero.append(el("div", { class: "cal-hero-src" }, `Última observación disponible: ${ind.fecha_ultima_observacion}`));
  }
  const url = ind.url_fuente_oficial || ind.url_boletin_oficial || (ind.fuente && ind.fuente.link) || null;
  if (url) {
    hero.append(el("a", { href: url, target: "_blank", rel: "noopener" }, "Consultar fuente oficial"));
  }
  wrap.append(hero);

  const histWrap = el("div", { class: "panel cal-hist" });
  histWrap.append(el("h3", {}, "Histórico reciente"));
  if (all.length) {
    const ul = el("ul", { class: "cal-list" });
    all.slice(0, 12).forEach((c) => {
      const li = el("li", {},
        el("span", { class: "cal-list-date" }, c.fecha_publicacion || "—"),
        el("span", {}, ` · ${c.periodo_referencia} · ${statusLabel(c.estatus)}`)
      );
      if (c.clave && ctx.getInd(c.clave)) {
        li.classList.add("clickable");
        li.addEventListener("click", () => { ctx.closeModal(); ctx.setView(c.clave); });
      }
      ul.append(li);
    });
    histWrap.append(ul);
  } else if (ind.observations_original) {
    const recent = [...ind.observations_original].reverse().slice(0, 12);
    const ul = el("ul", { class: "cal-list" });
    recent.forEach((o) => {
      ul.append(el("li", {},
        el("span", { class: "cal-list-date" }, o.period),
        el("span", {}, ` · Valor: ${o.values[0]}`)
      ));
    });
    histWrap.append(ul);
  } else {
    histWrap.append(el("div", { class: "muted" }, "No hay publicaciones registradas."));
  }
  wrap.append(histWrap);

  return wrap;
}

// ---------- Render del calendario completo ----------
export async function subscriptionAvailable(url) {
  try {
    const response = await fetch(url, {method:"HEAD", cache:"no-cache"});
    return response.ok && /^text[/]calendar(?:;|$)/i.test(response.headers.get("content-type") || "");
  } catch {
    return false;
  }
}

export function renderCalendar(ctx) {
  const sec = ctx.$("#view-calendario");
  if (!sec) return;
  sec.innerHTML = "";
  sec.append(el("div", { class: "section-title" }, "Calendario de publicaciones"));

  const cal = getCal(ctx);
  const events = getEvents(ctx);

  if (!cal || (!events.length && !Object.keys(cal).length)) {
    sec.append(el("div", { class: "notice" }, "El calendario oficial se integra a partir de data/calendario.json. Mientras tanto se muestran las próximas fechas indicativas de cada indicador."));
    const panel = el("div", { class: "panel" });
    const fallback = (ctx.state.data?.indicators ? Object.values(ctx.state.data.indicators) : [])
      .filter((ind) => ind && (ind.proximo || ind.fecha_publicacion));
    fallback.forEach((ind) => {
      panel.append(el("div", { class: "cal-item" },
        el("span", { class: "date" }, ind.proximo || ind.fecha_publicacion),
        el("span", {}, `${LABELS[ind.key] || ind.nombre} · ${ind.fuente?.nombre || ""} · ${ind.frecuencia || ""}`)
      ));
    });
    if (!panel.children.length) panel.append(el("div", { class: "muted" }, "Sin fechas confirmadas."));
    sec.append(panel);
    return;
  }

  sec.classList.add("calendar-agenda");
  renderHeaderAndLegend(ctx, sec);
  sec.append(el("h3", {class:"cal-next-heading"}, "Próximas publicaciones"), el("div", { id: "cal-next" }));
  sec.append(renderControls(ctx));
  sec.append(el("div", { id: "cal-body" }));
  drawCalBody(ctx);
}

function renderHeaderAndLegend(ctx, sec) {
  const cal = getCal(ctx);
  const sourceMap = cal.sources || {};
  const asOf = asOfIso(ctx);
  const asOfText = asOf ? displayDate(asOf) : "—";

  const sub = el("div", { class: "section-sub" },
    `Corte del calendario: ${asOfText}.`
  );

  const srcChips = el("div", { class: "cal-legend" });
  Object.entries(sourceMap).forEach(([name, info]) => {
    const dotCls = sourceDotClass(info.status);
    const chip = el("span", { class: "cal-leg-item", title: info.message || `${name}: ${info.status || "ok"}` },
      el("span", { class: `cal-src-dot ${dotCls}` }),
      name
    );
    srcChips.append(chip);
  });

  const context=el("div",{class:"cal-source-context"},sub,srcChips);
  sec.append(context);
}

function renderHighlights(ctx) {
  const wrap = el("div", { class: "cal-highlights" });

  // Próximas publicaciones
  const left = el("div", { class: "panel cal-upcoming" });
  left.append(el("h3", {}, "Próximas publicaciones"));
  const upcoming = upcomingPublications(ctx, 8);
  const nextOne = upcoming[0];

  // Hero compacto de la siguiente publicación
  if (nextOne) {
    const hero = el("div", { class: "cal-hero-sm" });
    hero.append(el("div", { class: "cal-hero-sm-label" }, "Próxima publicación"));
    hero.append(el("div", { class: "cal-hero-sm-date" }, nextOne.fecha_publicacion));
    hero.append(el("div", { class: "cal-hero-sm-main" }, `${nextOne.indicador} · ${nextOne.periodo_referencia}`));
    hero.append(el("div", { class: "cal-hero-sm-src" }, `${nextOne.producto} — ${nextOne.institucion}`));
    hero.append(statusChip(nextOne.estatus));
    left.append(hero);
  } else {
    left.append(el("div", { class: "muted" }, "Sin próximas publicaciones registradas."));
  }

  const upcomingList = el("div", { class: "cal-upcoming-list" });
  upcoming.slice(1).forEach((c) => {
    const src = shortSource(c);
    const row = el("div", { class: "cal-list-row" },
      el("span", { class: "cal-row-date" }, shortDate(c.fecha_iso)),
      el("div", { class: "cal-row-main" },
        el("span", { class: "cal-row-title" }, c.indicador),
        c.periodo_referencia ? el("span", { class: "cal-row-period" }, c.periodo_referencia) : null
      ),
      src ? el("span", { class: "cal-row-source" }, src) : null
    );
    if (c.clave && ctx.getInd(c.clave)) {
      row.classList.add("clickable");
      row.addEventListener("click", () => ctx.setView(c.clave));
    }
    upcomingList.append(row);
  });
  left.append(upcomingList);
  wrap.append(left);

  // Últimas publicaciones
  const right = el("div", { class: "panel cal-recent" });
  right.append(el("h3", {}, "Últimas publicaciones"));
  const recent = recentPublications(ctx, 8);
  const recentList = el("div", { class: "cal-recent-list" });
  if (recent.length) {
    recent.forEach((c) => {
      let actions = null;
      if (c.deliverables?.length) {
        actions = el("div", { class: "cal-row-actions" });
        c.deliverables.forEach((d) => actions.append(deliverableBtn(d)));
      }
      const row = el("div", { class: "cal-list-row" },
        el("span", { class: "cal-row-date" }, shortDate(c.fecha_iso)),
        el("div", { class: "cal-row-main" },
          el("span", { class: "cal-row-title" }, c.indicador),
          c.periodo_referencia ? el("span", { class: "cal-row-period" }, c.periodo_referencia) : null,
          c.raw.publication_verification === "fuera_de_alcance"
            ? el("span", { class: "cal-row-period" }, "Fecha de calendario · consultar fuente") : null
        ),
        actions
      );
      row.classList.add("clickable");
      row.addEventListener("click", () => openCalEvent(ctx, c));
      recentList.append(row);
    });
  } else {
    recentList.append(el("div", { class: "muted" }, "Sin publicaciones recientes."));
  }
  right.append(recentList);
  wrap.append(right);

  return wrap;
}

function recentPublications(ctx, n = 8) {
  const cal = getCal(ctx);
  if (Array.isArray(cal.recent) && cal.recent.length && cal.recent[0].product) {
    return cal.recent.slice(0, n).map(normalizeEvent);
  }
  return getEvents(ctx)
    .filter((c) => c.estatus === "publicado" || c.estatus === "evento")
    .sort((a, b) => (b.fecha_iso || "").localeCompare(a.fecha_iso || ""))
    .slice(0, n);
}

function deliverableBar(list) {
  if (!list || !list.length) return el("span", { class: "muted" }, "—");
  const wrap = el("span", { class: "cal-event-actions" });
  list.forEach((d) => wrap.append(deliverableBtn(d)));
  return wrap;
}

function deliverableBtn(d) {
  const fmt = (d.format || d.type || "enlace").toString().toLowerCase();
  let kind = "Enlace";
  let cls = "cal-dl-link";
  let letter = "↗";
  if (fmt.includes("pdf")) { kind = "PDF"; cls = "cal-dl-pdf"; letter = "P"; }
  else if (fmt.includes("doc") || fmt.includes("word")) { kind = "Word"; cls = "cal-dl-word"; letter = "W"; }
  else if (fmt.includes("xls") || fmt.includes("excel")) { kind = "Excel"; cls = "cal-dl-excel"; letter = "E"; }
  const label = d.label || d.name || kind;
  return el("a", {
    class: `cal-dl-btn ${cls}`,
    href: d.url || "#",
    target: "_blank",
    rel: "noopener",
    title: `${label}${d.size ? ` · ${d.size}` : ""}`,
    onclick: (e) => { e.stopPropagation(); },
  },
    el("span", { class: "cal-dl-icon", html: FILE_ICON(letter) }),
    el("span", { class: "cal-dl-kind" }, kind),
    d.size ? el("span", { class: "cal-dl-size" }, d.size) : null
  );
}

function renderControls(ctx) {
  const events = getEvents(ctx);
  const wrap = el("div", { class: "cal-controls no-print" });

  const filters = el("div", { class: "cal-filters" });

  // Categoria
  const cats = Object.keys(getCategoriesMap(ctx));
  const catSel = el("select", { onchange: (e) => { calState.category = e.target.value; drawCalBody(ctx); } },
    el("option", { value: "" }, "Todas las categorías"),
    ...cats.map((c) => el("option", { value: c, selected: calState.category === c ? "" : null }, c))
  );
  filters.append(filterGroup("Categoría", catSel));

  // Fuente
  const srcSet = [...new Set(events.map(shortSource))].sort();
  const srcSel = el("select", { onchange: (e) => { calState.source = e.target.value; drawCalBody(ctx); } },
    el("option", { value: "" }, "Todas las fuentes"),
    ...["INEGI", "Banxico", "SE", ...srcSet].filter((v, i, a) => a.indexOf(v) === i).map((s) =>
      el("option", { value: s, selected: calState.source === s ? "" : null }, s)
    )
  );
  filters.append(filterGroup("Fuente", srcSel));

  // Frecuencia
  const freqSet = [...new Set(events.map((e) => e.frecuencia).filter(Boolean))].sort();
  const freqSel = el("select", { onchange: (e) => { calState.frequency = e.target.value; drawCalBody(ctx); } },
    el("option", { value: "" }, "Todas las frecuencias"),
    ...freqSet.map((f) => el("option", { value: f, selected: calState.frequency === f ? "" : null }, f))
  );
  filters.append(filterGroup("Frecuencia", freqSel));

  // Indicador
  const indSel = el("select", { onchange: (e) => { calState.indicator = e.target.value; drawCalBody(ctx); } },
    el("option", { value: "" }, "Todos los indicadores")
  );
  ORDER.forEach((k) => {
    indSel.append(el("option", { value: k, selected: calState.indicator === k ? "" : null }, LABELS[k] || k));
  });
  filters.prepend(filterGroup("Indicador", indSel));

  const query = el("input",{type:"search",placeholder:"Nombre o sigla",value:calState.query || "",
    oninput:e=>{calState.query=e.target.value;drawCalBody(ctx);}});
  const only = el("input",{type:"checkbox",onchange:e=>{calState.only=e.target.checked;drawCalBody(ctx);}});
  only.checked=Boolean(calState.only);
  filters.append(filterGroup("Buscar",query),el("label",{class:"cal-filter-group"},only,"Con nota SE"));
  const week = el("button",{type:"button",class:"win-btn",onclick:()=>{
    const [start,end]=weekCDMX();
    calState.week=true;
    calState.mode="agenda";
    calState.current=new Date(start+"T12:00:00");
    calState.months=start.slice(0,7)===end.slice(0,7)?1:2;
    drawCalBody(ctx);
  }},"Esta semana");

  // Vista mensual / tabular
  const viewToggle = el("div", { class: "cal-view-toggle", role: "group", "aria-label": "Vista del calendario" });
  [["mensual", "Calendario"], ["agenda", "Agenda"], ["tabla", "Tabla"]].forEach(([m, lbl]) => {
    viewToggle.append(el("button", {
      class: "win-btn", type: "button", "aria-pressed": String(calState.mode === m),
      onclick: () => { calState.mode = m; drawCalBody(ctx); },
    }, lbl));
  });

  // Rango 1 / 3 meses
  const rangeToggle = el("div", { class: "cal-view-toggle", role: "group", "aria-label": "Meses visibles" });
  [[1, "1 mes"], [3, "3 meses"]].forEach(([n, lbl]) => {
    rangeToggle.append(el("button", {
      class: "win-btn", type: "button", "aria-pressed": String(calState.months === n),
      onclick: () => { calState.week=false;calState.months = n; drawCalBody(ctx); },
    }, lbl));
  });

  // Navegacion
  const nav = el("div", { class: "cal-period-nav", role:"group", "aria-label":"Navegar por meses" });
  nav.append(week,
    el("button", { class: "win-btn cal-nav-arrow", type: "button", "aria-label":"Mes anterior", title:"Mes anterior", onclick: () => shiftCurrent(ctx, -1) }, "←"),
    el("button", { class: "win-btn", type: "button", onclick: () => resetCurrent(ctx) }, "Hoy"),
    el("button", { class: "win-btn cal-nav-arrow", type: "button", "aria-label":"Mes siguiente", title:"Mes siguiente", onclick: () => shiftCurrent(ctx, 1) }, "→")
  );

  const reset = el("button", { id:"cal-reset", class: "cal-reset", type: "button", onclick: () => {
    Object.assign(calState, { category: "", source: "", frequency: "", indicator: "", week:false, query:"", only:false });
    renderCalendar(ctx);
  } }, "Limpiar filtros");
  const download = el("button", { id: "cal-word", class: "btn btn-primary", type: "button", onclick: () => {
    const cur = ensureCurrent(ctx);
    try {
      downloadCalendar({ events: visibleEvents(ctx), year: cur.getFullYear(), month: cur.getMonth()+1,
        count: calState.months, asOf: asOfIso(ctx) || "", filters: selectionLabel() },
        `Calendario_${monthKey(cur.getFullYear(),cur.getMonth()+1)}_${calState.months}meses.docx`);
      document.getElementById("cal-export-status").textContent = "Word generado con el periodo y los filtros seleccionados.";
    } catch (error) {
      document.getElementById("cal-export-status").textContent = "No se pudo generar el Word. Intenta de nuevo.";
      console.error("Calendar export", error);
    }
  } }, "↓ Descargar Word");
  const actions = el("div",{class:"cal-download-block"},download,
    el("small",{},"Word editable con el periodo y los filtros seleccionados"));
  const pdfButton=el("button",{type:"button",class:"btn btn-ghost",onclick:async()=>{
    const cur=ensureCurrent(ctx);
    pdfButton.disabled=true;
    try {
      const {calendarDocx}=await import("./calendar-export.js");
      const {docxPdf,savePdf}=await import("./note-pdf.mjs");
      const bytes=calendarDocx({events:visibleEvents(ctx),year:cur.getFullYear(),month:cur.getMonth()+1,
        count:calState.months,asOf:asOfIso(ctx)||"",filters:selectionLabel()});
      savePdf(await docxPdf(bytes),"SE_Calendario_"+monthKey(cur.getFullYear(),cur.getMonth()+1)+".pdf");
    }catch{document.getElementById("cal-export-status").textContent="No se pudo generar el PDF. El Word sigue disponible.";}
    finally{pdfButton.disabled=false;}
  }},"Descargar PDF");
  actions.append(pdfButton);
  const feed = new URL("data/calendario.ics", document.baseURI);
  subscriptionAvailable(feed).then(available => {
    if (!available) return;
    actions.append(el("a",{href:feed.href.replace(/^https?:/,"webcal:"), id:"cal-subscribe", class:"btn btn-primary"},
      "Suscribirme al calendario"),
      el("small",{},"Todas las publicaciones con fecha, sin filtros"));
  });
  wrap.append(
    el("div", { class:"cal-toolbar-head" },
      el("div", {class:"cal-period-block"}, nav, el("div",{},
        el("h2", {id:"cal-period-title",class:"cal-period-title"}),
        el("div", {id:"cal-selection",class:"cal-result-count","aria-live":"polite"}))),
      actions),
    el("div", {class:"cal-toolbar-views"},
      el("div",{class:"cal-control-cluster"},el("span",{class:"cal-control-label"},"Vista"),viewToggle),
      el("div",{class:"cal-control-cluster"},el("span",{class:"cal-control-label"},"Periodo"),rangeToggle)),
    el("div",{class:"cal-toolbar-filters"},
      el("div",{class:"cal-filter-heading"},el("span",{},"Filtrar publicaciones"),reset),
      filters,el("div",{id:"cal-active-filters",class:"cal-active-filters","aria-label":"Filtros activos"})),
    el("div", {id:"cal-export-status",role:"status",class:"cal-export-status"}));
  return wrap;
}

function filterGroup(label, select) {
  const id = `cal-filter-${label.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"")}`;
  select.id=id;
  return el("div", { class: "cal-filter-group" },
    el("label", {for:id}, label),
    select
  );
}

function ensureCurrent(ctx) {
  if (!calState.current) {
    const asOf = asOfDate(ctx);
    calState.current = new Date(asOf.getFullYear(), asOf.getMonth(), 1);
  }
  return calState.current;
}

function resetCurrent(ctx) {
  calState.week=false;
  const asOf = asOfDate(ctx);
  calState.current = new Date(asOf.getFullYear(), asOf.getMonth(), 1);
  drawCalBody(ctx);
}

function shiftCurrent(ctx, delta) {
  calState.week=false;
  const cur = ensureCurrent(ctx);
  calState.current = new Date(cur.getFullYear(), cur.getMonth() + delta, 1);
  drawCalBody(ctx);
}

function drawCalBody(ctx) {
  const host = document.getElementById("cal-body");
  if (!host) return;
  host.innerHTML = "";
  const items = visibleEvents(ctx);
  const cur = ensureCurrent(ctx), last = addMonths(cur.getFullYear(), cur.getMonth()+1, calState.months-1);
  const range = calState.week ? weekCDMX().map(displayDate).join(" – ") : `${MES_NOMBRES[cur.getMonth()]} ${cur.getFullYear()}${calState.months>1 ? ` – ${MES_NOMBRES[last.month-1]} ${last.year}` : ""}`;
  const selection = document.getElementById("cal-selection");
  if (selection) selection.textContent = `${items.length} ${items.length===1 ? "publicación" : "publicaciones"}${selectionLabel()==="Todos los indicadores" ? " · Todos los indicadores" : " · Selección filtrada"}`;
  const periodTitle=document.getElementById("cal-period-title");
  if(periodTitle) periodTitle.textContent=range.charAt(0).toUpperCase()+range.slice(1);
  const active=document.getElementById("cal-active-filters");
  if(active) {
    active.replaceChildren();
    for(const [key,label,id] of [["indicator","Indicador","indicador"],["category","Categoría","categoria"],["source","Fuente","fuente"],["frequency","Frecuencia","frecuencia"]]) {
      const value=calState[key];
      const select=document.getElementById(`cal-filter-${id}`);
      if(select) select.value=value;
      if(!value) continue;
      const text=key==="indicator" ? (SIGLA[value] || value) : value;
      active.append(el("button",{type:"button",class:"cal-filter-chip","aria-label":`Quitar filtro ${label}: ${text}`,
        onclick:()=>{calState[key]="";drawCalBody(ctx);document.getElementById(`cal-filter-${id}`)?.focus();}},
        el("span",{},`${label}: ${text}`),el("span",{"aria-hidden":"true"},"×")));
    }
    active.hidden=!active.children.length;
  }
  const reset=document.getElementById("cal-reset");
  if(reset) reset.hidden=!Object.values({week:calState.week,query:calState.query,only:calState.only,category:calState.category,source:calState.source,frequency:calState.frequency,indicator:calState.indicator}).some(Boolean);
  const message = document.getElementById("cal-export-status"); if (message) message.textContent = "";
  const next = document.getElementById("cal-next");
  if (next) {
    next.replaceChildren();
    const today = new Date().toLocaleDateString("en-CA", {timeZone:"America/Mexico_City"});
    const upcoming = filterEvents(getEvents(ctx)).filter(e=>e.fecha_iso>today).sort((a,b)=>a.fecha_iso.localeCompare(b.fecha_iso)).slice(0,3);
    upcoming.forEach(e=>next.append(el("button", {class:"cal-next-item",type:"button",onclick:()=>openCalEvent(ctx,e)},
      el("span", {class:"cal-next-date"}, shortDate(e.fecha_iso)),
      el("strong", {}, e.sigla), el("span", {}, e.periodo_referencia), el("small", {}, e.frecuencia))));
  }
  document.querySelectorAll(".cal-view-toggle button[aria-pressed]").forEach(b=>{
    const mode = {Calendario:"mensual",Agenda:"agenda",Tabla:"tabla"}[b.textContent];
    b.setAttribute("aria-pressed", String(mode ? calState.mode===mode : calState.months===Number(b.textContent.split(" ")[0])));
  });
  if (calState.mode === "agenda") drawAgenda(ctx, host, items);
  else if (calState.mode === "tabla") drawCalTable(ctx, host);
  else drawCalMonths(ctx, host);
}

export function weekCDMX(now=new Date()) {
  const day = new Date(now.toLocaleDateString("en-CA",{timeZone:"America/Mexico_City"})+"T12:00:00Z");
  day.setUTCDate(day.getUTCDate()-(day.getUTCDay()+6)%7);
  return [0,6].map(n=>new Date(day.getTime()+86400000*n).toISOString().slice(0,10));
}
const normalized = value=>String(value||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim();
export function sameNote(ev,ind) {
  return Boolean(!ev.raw?.solo_agenda && ind?.nota?.available && ind.nota.status==="vigente" &&
    ind.url_nota_individual && ind.nota.path===ind.url_nota_individual &&
    ev.fecha_publicacion===(ind.fecha_publicacion_oficial||ind.fecha_publicacion) &&
    (ev.periodo_referencia_fuente||ev.periodo_referencia) && (ev.periodo_referencia_fuente||ev.periodo_referencia)===ind.periodo_referencia_oficial);
}
function matchQuery(e,query){
  return !query || normalized([e.clave,e.indicador,e.producto,SIGLA[e.clave],LABELS[e.clave]].join(" ")).includes(normalized(query));
}
function filterEvents(events) {
  return events.filter((e) => {
    if (calState.category && e.categoria !== calState.category) return false;
    if (calState.source && shortSource(e) !== calState.source) return false;
    if (calState.frequency && e.frecuencia !== calState.frequency) return false;
    if (calState.indicator && e.clave !== calState.indicator) return false;
    return true;
  });
}

function selectionLabel() {
  return [calState.query,calState.only?"Con nota SE":"",calState.week?"Semana actual":"",calState.category, calState.source, calState.frequency,
    calState.indicator ? (SIGLA[calState.indicator] || calState.indicator) : ""].filter(Boolean).join(" · ") || "Todos los indicadores";
}

export function selectRange(events, year, month, count, filters = {}) {
  const start = monthKey(year, month), last = addMonths(year, month, count);
  const end = monthKey(last.year, last.month);
  return events.filter(e => {
    const m = (e.fecha_iso || "").slice(0,7);
    return m >= start && m < end && (!filters.category || e.categoria===filters.category)
      && (!filters.source || shortSource(e)===filters.source)
      && (!filters.frequency || e.frecuencia===filters.frequency)
      && (!filters.indicator || e.clave===filters.indicator);
  }).sort((a,b)=>(a.fecha_iso||"").localeCompare(b.fecha_iso||"") || a.clave.localeCompare(b.clave));
}

function visibleEvents(ctx) {
  const cur=ensureCurrent(ctx);
  const [start,end]=weekCDMX();
  return selectRange(getEvents(ctx),cur.getFullYear(),cur.getMonth()+1,calState.months,calState)
    .filter(e=>(!calState.week || (e.fecha_iso>=start && e.fecha_iso<=end)) &&
      matchQuery(e,calState.query) && (!calState.only || sameNote(e,ctx.getInd(e.clave))));
}

function drawAgenda(ctx, host, items) {
  if (!items.length) {host.append(el("div", {class:"panel muted"}, "Sin publicaciones para el periodo y los filtros seleccionados.")); return;}
  let previous="", group;
  for(const e of items) {
    if(e.fecha_iso!==previous) {
      group=el("section",{class:"cal-agenda-day"},el("h3",{},e.fecha_publicacion)); host.append(group); previous=e.fecha_iso;
    }
    group.append(el("button",{type:"button",class:"cal-agenda-event",onclick:()=>openCalEvent(ctx,e)},
      el("strong",{},e.sigla),el("span",{class:"cal-agenda-name"},e.producto),
      el("span",{},e.periodo_referencia),el("small",{},`${shortSource(e)} · ${e.frecuencia} · ${e.situacion}`)));
  }
}

// An elapsed scheduled date is not evidence that a bulletin was published.
export function referenceLabel(e) {
  const ref=e.periodo_referencia || e.reference_period || e.period || "";
  const iso=e.fecha_iso || e.publication_date || "";
  const match=ref.toLowerCase().match(/^([a-záéíóú]+) de (\d{4})$/);
  if(match && iso) {
    const month=MES_NOMBRES.indexOf(match[1])+1;
    if(month && monthKey(Number(match[2]),month)>iso.slice(0,7)) return "Periodo por confirmar";
  }
  return ref;
}

export function publicationSituation(e) {
  if (e.solo_agenda) return "Fecha informativa del INEGI · sin actualización automática de ficha nacional";
  const confirmed = e.publication_confirmed === true;
  const d = e.fecha_iso || e.publication_date || "";
  const today = new Date().toLocaleDateString("en-CA", {timeZone:"America/Mexico_City"});
  if (confirmed) return "Publicación confirmada";
  if (e.publication_confirmed === false) return "Fecha oficial · boletín aún sin confirmar";
  if (e.publication_verification === "fuera_de_alcance") return "Fecha de calendario · consultar fuente";
  if (!d || d === "9999-12-31") return "Fecha por anunciar";
  return d < today ? "Fecha transcurrida · consultar fuente" : "Programada";
}

function drawCalMonths(ctx, host) {
  const events = visibleEvents(ctx);
  if (!events.length) { host.append(el("div", { class: "panel muted" }, "Sin publicaciones para el filtro seleccionado.")); return; }

  const cur = ensureCurrent(ctx);
  const months = [];
  for (let i = 0; i < calState.months; i++) {
    const { year, month } = addMonths(cur.getFullYear(), cur.getMonth() + 1, i);
    months.push({ year, month });
  }

  // Leyenda de categorias presentes
  const presentCats = [...new Set(events.map((e) => e.categoria).filter(Boolean))];
  const legend = el("div", { class: "cal-legend cal-category-legend", "aria-label":"Categorías de publicaciones" });
  presentCats.forEach((cat) => {
    legend.append(el("span", { class: "cal-leg-item" },
      el("span", { class: "cal-leg-dot", style: `background:${categoryColor(ctx, cat)}` }),
      cat
    ));
  });
  const grid = el("div", { class: `cal-months ${calState.months === 3 ? "three" : ""}` });
  months.forEach(({ year, month }) => {
    const monthEvents = events.filter((e) => e.anio === year && e.mes === month);
    grid.append(monthCard(ctx, year, month, monthEvents));
  });
  host.append(grid, legend);
}

function monthCard(ctx, year, month, events) {
  const card = el("div", { class: "panel cal-month" });
  if(calState.months !== 1) card.append(el("div", { class: "cal-month-title" }, `${MES_NOMBRES[month - 1]} ${year}`));

  const byDay = new Map();
  events.forEach((p) => {
    const d = parseIso(p.fecha_iso);
    const day = d ? d.getDate() : null;
    if (day) {
      if (!byDay.has(day)) byDay.set(day, []);
      byDay.get(day).push(p);
    }
  });

  const isMobile = typeof window !== "undefined" && window.innerWidth <= 760;

  if (isMobile) {
    const list = el("div", { class: "cal-mobile-list" });
    const days = [...byDay.keys()].sort((a, b) => a - b);
    if (!days.length) list.append(el("div", { class: "muted" }, "Sin publicaciones este mes."));
    days.forEach((day) => {
      const dayEvents = byDay.get(day);
      const dayItem = el("div", { class: "cal-mobile-day" },
        el("div", { class: "cal-mobile-daynum" }, String(day))
      );
      const chips = el("div", { class: "chips" });
      dayEvents.forEach((ev) => chips.append(renderChip(ctx, ev, { stacked: true })));
      dayItem.append(chips);
      list.append(dayItem);
    });
    card.append(list);
    return card;
  }

  const table = el("table", { class: "cal-grid" });
  table.append(el("thead", {}, el("tr", {}, ...DIA_CORTOS.map((d) => el("th", {}, d)))));
  const first = new Date(year, month - 1, 1);
  const startDow = (first.getDay() + 6) % 7;
  const daysIn = new Date(year, month, 0).getDate();
  const tb = el("tbody");
  let day = 1 - startDow;
  while (day <= daysIn) {
    const tr = el("tr", {});
    for (let i = 0; i < 7; i++, day++) {
      if (day < 1 || day > daysIn) { tr.append(el("td", { class: "cal-cell empty" })); continue; }
      const dayEvents = byDay.get(day) || [];
      const dayIso = `${year}-${String(month).padStart(2,"0")}-${String(day).padStart(2,"0")}`;
      const today = new Date().toLocaleDateString("en-CA", {timeZone:"America/Mexico_City"});
      const cell = el("td", { class: `cal-cell${dayIso === today ? " cal-today" : ""}` });
      const num = el("div", { class: "cal-daynum" }, String(day));
      const chips = el("div", { class: "chips" });
      const visible = dayEvents.slice(0, 3);
      const hidden = dayEvents.slice(3);
      visible.forEach((ev) => chips.append(renderChip(ctx, ev)));
      if (hidden.length) {
        const more = el("button", { type: "button", class: "cal-more", title: `${hidden.length} más` }, `+${hidden.length} más`);
        more.addEventListener("click", (evClick) => {
          evClick.stopPropagation();
          openCalDay(ctx, dayIso, dayEvents);
        });
        chips.append(more);
      }
      cell.append(num, chips);
      tr.append(cell);
    }
    tb.append(tr);
  }
  table.append(tb);
  card.append(el("div", { class: "table-wrap", style: "max-height:none;border:none;overflow:visible" }, table));
  return card;
}

function renderChip(ctx, ev, { stacked = false } = {}) {
  const color = categoryColor(ctx, ev.categoria);
  const sigla = SIGLA[ev.clave] || ev.sigla || ev.clave;
  const chip = el("button", {
    type: "button", class: "cal-chip", style: `--event-color:${color}`,
    title: `${ev.producto} · ${ev.periodo_referencia} · ${ev.frecuencia}`,
  }, el("strong", {}, sigla), el("span", {class:"cal-chip-period"}, ev.nombre_corto), el("span", {class:"cal-chip-period"}, ev.periodo_referencia || ev.frecuencia));
  chip.addEventListener("click", (e) => { e.stopPropagation(); openCalEvent(ctx, ev); });
  return chip;
}

function drawCalTable(ctx, host) {
  let items = visibleEvents(ctx);
  if (!items.length) {host.append(el("div",{class:"panel muted"},"Sin publicaciones para el periodo y los filtros seleccionados.")); return;}
  items = sortTable(items, calState.sort);

  const table = el("table");
  const headers = ["Fecha", "Hora", "Indicador", "Producto", "Periodo", "Frecuencia", "Fuente", "Estatus", "Descargas"];
  const thead = el("thead", {}, el("tr", {},
    ...headers.map((h, i) => el("th", { class: "sortable", onclick: () => toggleSort(ctx, i) }, h))
  ));
  table.append(thead);

  const tb = el("tbody");
  items.forEach((c) => {
    const tr = el("tr", { class: "clickable" });
    tr.append(
      el("td", {}, c.fecha_publicacion || "—"),
      el("td", {}, "—"),
      el("td", {}, SIGLA[c.clave] || c.clave || "—"),
      el("td", {}, c.producto || "—"),
      el("td", {}, c.periodo_referencia || "—"),
      el("td", {}, c.frecuencia || "—"),
      el("td", {}, shortSource(c) || c.institucion || "—"),
      el("td", {}, c.situacion),
      el("td", {}, deliverableBar(c.deliverables))
    );
    tr.addEventListener("click", () => openCalEvent(ctx, c));
    tb.append(tr);
  });
  table.append(tb);
  host.append(el("div", { class: "panel", style: "padding:0;overflow:hidden" },
    el("div", { class: "table-wrap", style: "max-height:none;border:none" }, table)
  ));
}

const SORT_COLS = ["fecha", "hora", "indicador", "producto", "periodo", "frecuencia", "fuente", "estatus", "descargas"];

function sortTable(items, sort) {
  const col = sort.col;
  const dir = sort.dir;
  const sorted = [...items];
  sorted.sort((a, b) => {
    let av, bv;
    switch (col) {
      case "fecha":
        av = a.fecha_iso || ""; bv = b.fecha_iso || ""; break;
      case "indicador":
        av = SIGLA[a.clave] || a.clave; bv = SIGLA[b.clave] || b.clave; break;
      case "estatus":
        av = a.estatus; bv = b.estatus; break;
      case "producto":
        av = a.producto; bv = b.producto; break;
      case "periodo":
        av = a.periodo_referencia; bv = b.periodo_referencia; break;
      case "frecuencia":
        av = a.frecuencia; bv = b.frecuencia; break;
      case "fuente":
        av = shortSource(a) || a.institucion; bv = shortSource(b) || b.institucion; break;
      default:
        av = a.fecha_iso || ""; bv = b.fecha_iso || "";
    }
    if (av == null) av = "";
    if (bv == null) bv = "";
    const cmp = String(av).localeCompare(String(bv), "es");
    return cmp * dir;
  });
  return sorted;
}

function toggleSort(ctx, index) {
  const col = SORT_COLS[index] || "fecha";
  if (calState.sort.col === col) calState.sort.dir *= -1;
  else calState.sort = { col, dir: 1 };
  drawCalBody(ctx);
}

// ---------- Modales ----------
function openCalEvent(ctx, ev) {
  const title = `${ev.producto} · ${ev.fecha_publicacion || displayDate(ev.fecha_iso)}`;
  const wrap = el("div", { class: "cal-event-modal" });

  wrap.append(el("h3", {}, ev.indicador));

  const meta = el("div", { class: "cal-event-meta" });
  [
    ["Indicador", ev.clave],
    ["Programa", ev.program],
    ["Periodo", ev.periodo_referencia],
    ["Frecuencia", ev.frecuencia],
    ["Fuente", shortSource(ev) || ev.source],
    ["Institución", ev.institucion],
    ["Categoría", ev.categoria],
    ["Situación", ev.situacion],
  ].forEach(([k, v]) => meta.append(el("div", {}, el("strong", {}, `${k}:`), " ", v || "—")));
  wrap.append(meta);

  if (ev.deliverables && ev.deliverables.length) {
    wrap.append(el("h3", {}, "Descargas"));
    const actions = el("div", { class: "cal-event-actions" });
    ev.deliverables.forEach((d) => actions.append(deliverableBtn(d)));
    wrap.append(actions);
  }

  if (ev.periodo_referencia === "Periodo por confirmar") wrap.append(el("p",{class:"notice"},
    `La fuente indica “${ev.periodo_referencia_fuente}”, posterior a la fecha de publicación. Consultar la fuente antes de utilizar ese periodo.`));
  if (ev.comentario) {
    wrap.append(el("h3", {}, "Notas"));
    wrap.append(el("p", {}, ev.comentario));
  }

  if (ev.url_boletin && /^https?:\/\//i.test(ev.url_boletin)) wrap.append(el("a", {
    class:"btn btn-ghost", href:ev.url_boletin, target:"_blank", rel:"noopener noreferrer"
  }, "Consultar fuente oficial"));
  const ind = ev.raw?.solo_agenda ? null : ctx.getInd(ev.clave);
  // Only link a current institutional note when its edition matches this event.
  if (sameNote(ev,ind)) {
    wrap.append(el("a", {class:"btn btn-ghost", href:ind.url_nota_individual, download:""}, "Nota Análisis Indicador"));
  }
  if (ind) {
    wrap.append(el("button", {
      class: "btn btn-primary",
      type: "button",
      onclick: () => { ctx.closeModal(); ctx.setView(ev.clave); },
    }, "Ver ficha del indicador"));
  }

  ctx.openModal(title, wrap);
}

function openCalDay(ctx, iso, events) {
  const d = parseIso(iso);
  const title = `Publicaciones del ${displayDate(iso)}`;
  const wrap = el("div", { class: "cal-event-modal" });
  const list = el("div", {});
  events.forEach((ev) => {
    const row = el("div", { class: "cal-list-row clickable" },
      statusChip(ev.estatus),
      el("span", {}, `${ev.indicador} · ${ev.periodo_referencia} · ${ev.institucion}`)
    );
    row.addEventListener("click", () => openCalEvent(ctx, ev));
    list.append(row);
  });
  wrap.append(list);
  ctx.openModal(title, wrap);
}

// Helper local `el` para no depender de ctx.el cuando no se pasa
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "html") n.innerHTML = v;
    else if (k.startsWith("on") && typeof v === "function") n.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined) n.setAttribute(k, v);
  }
  for (const kid of kids) { if (kid == null) continue; n.append(kid.nodeType ? kid : document.createTextNode(kid)); }
  return n;
}
