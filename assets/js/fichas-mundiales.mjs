import { identities, monthly, plot, workbook, annualInvestment } from "./series-se.mjs";
import { botonExcel, socios as excelSocios } from "./comparacion-excel.mjs";
// Panorama Mundial de la Secretaría de Economía. Los importes del histórico se expresan en miles de USD.

const NS = "http://www.w3.org/2000/svg";
const PAL = {
  seq: ["#e1f0e9", "#aed7c5", "#70b297", "#2c7961", "#10312b"],
  div: { neg2: "#8A2E3B", neg1: "#D9A3A6", cero: "#E9E5E0", pos1: "#A9CBB6", pos2: "#2F6B4F" },
  none: "#e4e9e6", x: "#2c7961", m: "#bb925e",
};
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const MESES_L = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const CAPAS = [["T", "Comercio total"], ["X", "Exportaciones de México"], ["M", "Importaciones de México"], ["B", "Saldo de México"]];
const ALIAS = { USA: ["eua", "ee uu", "eeuu", "usa", "estados unidos"], KOR: ["corea"], GBR: ["inglaterra", "uk", "gran bretana"], NLD: ["holanda"], CHN: ["china"], TWN: ["taiwan"], RUS: ["rusia"] };

const h = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k.startsWith("on") && typeof v === "function") n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null && c !== "") n.append(c.nodeType ? c : document.createTextNode(c));
  return n;
};
const s = (tag, attrs = {}) => { const n = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); return n; };

const nf = (d) => new Intl.NumberFormat("es-MX", { minimumFractionDigits: d, maximumFractionDigits: d });
/** Miles de USD → millones de dólares, con signo tipográfico. */
export function mdd(milesUsd, d = 1) {
  if (milesUsd == null) return "—";
  const monto = Math.abs(milesUsd) / 1000;
  const digits = monto && monto < 1 ? Math.max(3, d) : d;
  return (milesUsd < 0 ? "−" : "") + nf(digits).format(monto);
}
export const participacionComercial = (v) => v > 0 && v < 0.01 ? "menos de 0.01 %" : nf(2).format(v) + " %";
export const pct = (v, d = 1) => (v == null || !Number.isFinite(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${nf(d).format(Math.abs(v))} %`);
export function valIed(celda) {
  if (celda?.estado === "confidencial") return "Confidencial";
  if (celda?.mdd == null) return "Sin dato";
  const monto = Math.abs(celda.mdd);
  const decimales = monto === 0 ? 0 : monto < 0.01 ? 6 : monto < 1 ? 3 : 1;
  return `${nf(decimales).format(celda.mdd)} mdd`;
}
export const normaliza = (t) => String(t).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim();

/** "2026-09" → "sep 2026" */
export function mesLargo(p) { const [y, m] = p.split("-"); return `${MESES[+m - 1]} ${y}`; }
/** Ventana de n meses terminada en `fin` ("YYYY-MM"), del más antiguo al más reciente. */
export function ventana(fin, n) {
  let [y, m] = fin.split("-").map(Number); const out = [];
  for (let i = 0; i < n; i++) { out.unshift(`${y}-${String(m).padStart(2, "0")}`); m -= 1; if (!m) { m = 12; y -= 1; } }
  return out;
}
const suma = (serie, meses, k) => {
  let t = 0;
  for (const p of meses) { const v = serie?.[p]?.[k]; if (v == null) return null; t += v; }
  return t;
};

/**
 * Resumen de los últimos 12 meses de cada país y del total de México, con variación frente a los 12 previos.
 * Un país sin los 12 meses completos queda fuera del ranking (nunca se completa con ceros).
 */
export function resumir(data) {
  const fin = data.comercio.periodo_ultimo;
  const act = ventana(fin, 12), prev = ventana(ventana(fin, 13)[0], 12);
  const tot = data.comercio.total_mexico;
  const T = { X: suma(tot, act, "X"), M: suma(tot, act, "M") };
  const filas = [], incompletos = {};
  for (const [iso, p] of Object.entries(data.comercio.paises)) {
    const X = suma(p.mensual, act, "X"), M = suma(p.mensual, act, "M");
    if (X == null || M == null) {
      incompletos[iso] = { iso, nombre: p.nombre, X, M, faltan: act.filter((m) => p.mensual?.[m]?.X == null || p.mensual?.[m]?.M == null) };
      continue;
    }
    const Xp = suma(p.mensual, prev, "X"), Mp = suma(p.mensual, prev, "M");
    const v = (a, b) => (b ? (a / b - 1) * 100 : null);
    filas.push({ iso, nombre: p.nombre, region: p.region, X, M, T: X + M, B: X - M,
      vX: Xp == null ? null : v(X, Xp), vM: Mp == null ? null : v(M, Mp), vT: Xp == null || Mp == null ? null : v(X + M, Xp + Mp) });
  }
  filas.sort((a, b) => b.T - a.T);
  const totalOk = T.X != null && T.M != null && T.X + T.M > 0;
  filas.forEach((f, i) => { f.lugar = i + 1; f.part = totalOk ? (f.T / (T.X + T.M)) * 100 : null; });
  return { fin, inicio: act[0], meses: act, total: T, filas, porIso: Object.fromEntries(filas.map((f) => [f.iso, f])), incompletos };
}

/** Lectura automática: solo lugar, tamaño, dirección del saldo y cambio anual. Sin adjetivos. */
export function lectura(f, n, periodo) {
  const partes = [`${f.nombre} es el ${f.lugar}.º socio comercial de México entre ${n} economías: en los 12 meses a ${periodo} el comercio sumó ${mdd(f.T)} millones de dólares${f.part == null ? "." : `, ${participacionComercial(f.part)} del total.`}`];
  if (f.X > 0 && f.M > 0) {
    const r = f.M > f.X ? f.M / f.X : f.X / f.M;
    if (r >= 1.5) partes.push(f.M > f.X ? `México le compra ${nf(1).format(r)} veces lo que le vende.` : `México le vende ${nf(1).format(r)} veces lo que le compra.`);
    else partes.push("Las compras y ventas de México tienen montos parecidos.");
  }
  if (f.vT != null && Math.abs(f.vT) >= 0.05) partes.push(`El comercio ${f.vT > 0 ? "sube" : "baja"} ${nf(1).format(Math.abs(f.vT))} % frente a los 12 meses previos.`);
  return partes.join(" ");
}

/** Buscador tolerante a acentos y alias ("Japon", "EUA", "Corea"). */
export function buscar(filas, q, max = 8) {
  // Los socios con meses faltantes también se encuentran (sin lugar: se ordenan al final).
  const t = normaliza(q);
  if (!t) return [];
  const pts = (f) => { const n = normaliza(f.nombre); if (n === t) return 0; if (n.startsWith(t)) return 1; if ((ALIAS[f.iso] || []).some((a) => a.startsWith(t))) return 1; return n.includes(t) ? 2 : 9; };
  return filas.map((f) => [pts(f), f]).filter(([p]) => p < 9).sort((a, b) => a[0] - b[0] || (a[1].lugar ?? 1e9) - (b[1].lugar ?? 1e9)).slice(0, max).map(([, f]) => f);
}

export function cortes(vals) {
  const v = vals.filter((x) => x != null).sort((a, b) => a - b);
  return [0.2, 0.4, 0.6, 0.8].map((p) => v[Math.min(v.length - 1, Math.floor(v.length * p))]);
}
function colorDe(capa, f, ctx) {
  if (f?.[capa] == null) return PAL.none;
  if (capa === "B") {
    const a = Math.abs(f.B);
    if (a <= ctx.cero) return PAL.div.cero;
    return f.B < 0 ? (a > ctx.alto ? PAL.div.neg2 : PAL.div.neg1) : (a > ctx.alto ? PAL.div.pos2 : PAL.div.pos1);
  }
  let i = 0; while (i < 4 && f[capa] > ctx.cuts[i]) i++;
  return PAL.seq[i];
}

/** Acuerdos de un país, vigentes primero y por fecha. */
export function acuerdosDe(cat, iso) {
  if (!cat) return [];
  const orden = { TLC: 0, Regional: 1, ALADI: 2, APPRI: 3, "Inversión": 4 };
  return cat.acuerdos.filter((a) => a.paises.includes(iso))
    .map((a) => ({ ...a, vigor: a.vigor_pais?.[iso] ?? a.vigor }))
    .sort((a, b) => (a.estatus !== "vigente") - (b.estatus !== "vigente") || orden[a.tipo] - orden[b.tipo] || String(a.vigor).localeCompare(String(b.vigor)));
}

/**
 * Totales por año calendario desde el primer año con datos. El año en curso se marca como parcial
 * (enero al último mes publicado). Si falta un mes, ese flujo del año queda en null (no se suma como cero).
 */
export function criterioComercio(mensual, meses = Object.keys(mensual)) {
  const conVentas = meses.filter(m => mensual[m]?.X != null);
  const antes = conVentas.some(m => m < "2002-01");
  const despues = conVentas.some(m => m >= "2002-01");
  const criterio = antes && despues ? "país comprador hasta 2001 y país de destino desde 2002"
    : antes ? "país comprador (hasta 2001)" : "país de destino (desde 2002)";
  const ventas = conVentas.length ? "Exportaciones por " + criterio + " (CE86)." : "Sin exportaciones observadas (CE86).";
  return "Banxico · " + ventas + " Importaciones por país de origen (CE85).";
}

export function anuales(mensual, fin) {
  const claves = Object.keys(mensual || {}).sort();
  if (!claves.length) return [];
  const y0 = +claves[0].slice(0, 4), [yf, mf] = fin.split("-").map(Number), out = [];
  for (let y = y0; y <= yf; y++) {
    const n = y === yf ? mf : 12, meses = Array.from({ length: n }, (_, i) => `${y}-${String(i + 1).padStart(2, "0")}`);
    const X = suma(mensual, meses, "X"), M = suma(mensual, meses, "M");
    out.push({ anio: y, meses: n, parcial: n < 12, X, M, T: X == null || M == null ? null : X + M, B: X == null || M == null ? null : X - M, vT: null });
  }
  out.forEach((f, i) => { const a = out[i - 1]; if (a && !f.parcial && !a.parcial && a.T && f.T != null) f.vT = (f.T / a.T - 1) * 100; });
  return out;
}

const TRIM_MES = { 1: "mar", 2: "jun", 3: "sep", 4: "dic" };
/** "2026-T3" → "ene–sep 2026" */
export const tramoIed = (corte) => { const [y, q] = corte.split("-T"); return `ene–${TRIM_MES[+q]} ${y}`; };

/**
 * IED del país de origen del inversionista directo. Fuente: RNIE de la SE.
 * Devuelve null si el país no tiene ninguna cifra publicada ni confidencial que mostrar.
 * La variación solo compara el mismo tramo de la misma serie original; nunca cruza series
 * ni trata «confidencial» o «sin dato» como cero.
 */
export function modeloIed(ied, iso) {
  const p = ied?.version === 1 ? ied.paises?.[iso] : null;
  if (!p) return null;
  const celdas = [...Object.values(p.reciente || {}), ...Object.values(p.anual || {})];
  if (!celdas.some((c) => c.estado === "publicado" || c.estado === "confidencial")) return null;
  const tot = p.reciente?.total, prev = p.previo, totMx = ied.original.total_mexico?.mdd;
  const ok = (c) => c?.estado === "publicado" && c.mdd != null;
  return {
    tramo: tramoIed(ied.original.corte), tramoPrevio: tramoIed(ied.original.previo),
    total: tot || { mdd: null, estado: "sin_dato" },
    tipos: p.reciente ? [["Nuevas inversiones", p.reciente.nuevas], ["Reinversión de utilidades", p.reciente.reinversion], ["Cuentas entre compañías", p.reciente.cuentas]] : [],
    variacion: ok(tot) && ok(prev) && prev.mdd > 0 && tot.mdd >= 0 ? (tot.mdd / prev.mdd - 1) * 100 : null,
    participacion: ok(tot) && tot.mdd > 0 && totMx > 0 ? (tot.mdd / totMx) * 100 : null,
    lugar: p.lugar ?? null, positivos: ied.original.origenes_positivos,
    anual: ied.revisada.anios.map((a) => ({ anio: a, ...(p.anual?.[String(a)] || { mdd: null, estado: "sin_dato" }) })),
    revision: ied.revisada.corte,
  };
}

// Comparador de socios (2 a 4): un renglón por medida, una columna por socio. Solo socios con los
// 12 meses completos (los mismos del ranking). Barras solo en montos, relativas a los elegidos.
export const MAX_SOCIOS = 4;
export function comparisonRoute(isos,measure,period) {
  const base = isos.length ? "cmp-"+isos.join("-") : "cmp";
  return isos.length>=2 && /^(monto|saldo|peso|anual|ied)$/.test(measure) &&
    /^\d{4}(-(0[1-9]|1[0-2]))?$/.test(period) ? base+"~"+measure+"~"+period : base;
}
export function clavesCmpMundial(route, R) {
  const m = /^cmp((?:-(?:SIE-SE[0-9]+|[A-Z]{3})){0,4})$/.exec(route || "");
  if (!m) return null;
  return [...new Set((m[1].match(/SIE-SE[0-9]+|[A-Z]{3}/g) || []))].filter((iso) => R.porIso[iso]).slice(0, MAX_SOCIOS);
}
export function filasCmpMundial(R, isos, { acuerdos = null, ied = null } = {}) {
  const fs = isos.map((iso) => R.porIso[iso]).filter(Boolean);
  const pct = (v, d = 1) => (v == null ? null : `${v > 0 ? "▲ +" : v < 0 ? "▼ −" : ""}${nf(d).format(Math.abs(v))} % anual`);
  const fila = (clave, nombre, valor, detalle, barra = true) => {
    const vals = fs.map(valor);
    const max = barra ? Math.max(0, ...vals.map((v) => Math.abs(v ?? 0))) : 0;
    return { clave, nombre, celdas: fs.map((f, i) => ({ iso: f.iso, valor: vals[i], texto: vals[i] == null ? "—" : `${mdd(vals[i], Math.abs(vals[i]) < 100_000 ? 1 : 0)} mdd`,
      detalle: detalle(f).filter(Boolean), barra: barra && max > 0 && vals[i] != null ? Math.max(0, vals[i]) / max : null })) };
  };
  const filas = [
    fila("T", "Comercio total", (f) => f.T, (f) => [pct(f.vT), f.part != null ? `${participacionComercial(f.part)} del comercio de México` : null, `${f.lugar}.º socio de ${R.filas.length}`]),
    fila("X", "Exportaciones de México", (f) => f.X, (f) => [pct(f.vX)]),
    fila("M", "Importaciones de México", (f) => f.M, (f) => [pct(f.vM)]),
    fila("B", "Saldo de México", (f) => f.B, (f) => [f.B > 0 ? "superávit" : f.B < 0 ? "déficit" : null], false),
  ];
  if (ied?.version === 1) {
    const ms = fs.map((f) => modeloIed(ied, f.iso));
    const t = (m) => m?.total ? valIed(m.total) : "—";
    const max = Math.max(0, ...ms.map((m) => m?.total?.mdd ?? 0));
    filas.push({ clave: "IED", nombre: `IED en México, ${ms.find(Boolean)?.tramo || tramoIed(ied.original.corte)}`, celdas: fs.map((f, i) => ({ iso: f.iso, valor: ms[i]?.total?.mdd ?? null, texto: t(ms[i]),
      detalle: [ms[i]?.variacion != null ? pct(ms[i].variacion).replace(" anual", ` vs. ${ms[i].tramoPrevio}`) : null, ms[i]?.lugar ? `${ms[i].lugar}.º origen de ${ms[i].positivos}` : null].filter(Boolean),
      barra: max > 0 && (ms[i]?.total?.mdd ?? null) != null ? Math.max(0, ms[i].total.mdd) / max : null })) });
  }
  if (acuerdos) {
    filas.push({ clave: "ACU", nombre: "Acuerdos vigentes", celdas: fs.map((f) => {
      const v = acuerdosDe(acuerdos, f.iso).filter((a) => a.estatus === "vigente");
      return { iso: f.iso, valor: v.length, texto: v.length ? v.map((a) => a.corto).join(" · ") : "Sin acuerdos vigentes catalogados", detalle: [], barra: null, lista: true };
    }) });
  }
  return filas;
}


export function renderMundial(root, data, geo, acuerdos, opts = {}) {
  const R = resumir(data);
  const identity = identities();
  const st = { capa: "T", abierta: null, todos: false, comparar: null };
  const periodo = `${mesLargo(R.inicio)}–${mesLargo(R.fin)}`;
  // "Banxico CE86" y "Banxico CE85" → "Banxico, cuadros CE86 y CE85"
  const fx = String(data.comercio.fuente.X).replace(/^Banxico\s*/, ""), fm = String(data.comercio.fuente.M).replace(/^Banxico\s*/, "");
  const fuenteTxt = `Banxico, cuadros ${fx} y ${fm}`;
  root.innerHTML = ""; root.classList.add("pm-root");
  const head = h("div", { class: "pm-head" },

    h("p", { class: "pm-caption" }, `México y sus socios comerciales · últimos 12 meses (${periodo}) · Banxico`));
  const body = h("div", { class: "pm-body" });
  const tip = h("div", { class: "pm-tip", role: "tooltip", hidden: true });
  root.append(head, body, tip);

  // Foto de fondo por país (Wikimedia Commons), como en Panorama Estatal. Si no carga, la ficha se ve sin foto.
  let fotos = null;
  const fotosListas = (opts.fotos === false ? Promise.resolve(null) : fetch(opts.fotosUrl || "assets/mundial/fotos/creditos.json").then((r) => (r.ok ? r.json() : null)))
    .then((j) => { fotos = j?.fotos || null; return fotos; }).catch(() => null);
  function quitarFoto() { body.classList.remove("pm-con-foto"); body.style.removeProperty("--pm-foto"); body.querySelector(".pm-foto-credito")?.remove(); }
  function ponerFoto(iso) {
    const f = fotos?.[iso];
    if (!f || st.abierta !== iso) return;
    const img = new Image();
    img.onload = () => {
      if (st.abierta !== iso) return;
      // URL absoluta: dentro de una variable CSS, una ruta relativa se resolvería contra la hoja de estilos.
      body.style.setProperty("--pm-foto", `url("${img.src}")`);
      body.classList.add("pm-con-foto");
      body.querySelector(".pm-foto-credito")?.remove();
      body.append(h("p", { class: "pm-foto-credito" }, `Foto de fondo: ${f.lugar}. `,
        h("a", { href: f.fuente, target: "_blank", rel: "noopener" }, f.autor || "Wikimedia Commons"),
        f.licencia_url ? [", ", h("a", { href: f.licencia_url, target: "_blank", rel: "noopener" }, f.licencia)] : `, ${f.licencia}`,
        ", vía Wikimedia Commons (versión WebP)."));
    };
    img.src = new URL("../../" + f.archivo, import.meta.url).href;
  }

  function abrir(iso, push = true) { if (!data.comercio.paises[iso]) return; st.abierta = iso; tip.hidden = true; if (push && opts.onRoute) opts.onRoute(iso); draw(); root.scrollIntoView({ behavior: "smooth", block: "start" }); }
  function cerrar() { st.abierta = null; if (opts.onRoute) opts.onRoute(null); draw(); }

  function tipDe(f, x, y) {
    tip.replaceChildren(h("div", { class: "pm-tip-name" }, f.nombre),
      ...[["Lugar como socio", `${f.lugar}.º de ${R.filas.length}`], ["Comercio total", `${mdd(f.T)} mdd`], ["Exportaciones de México", mdd(f.X)], ["Importaciones de México", mdd(f.M)], ["Saldo de México", mdd(f.B)]]
        .map(([k, v]) => h("div", { class: "pm-tip-row" }, h("span", {}, k), h("span", {}, v))),
      h("div", { class: "pm-tip-foot" }, "Clic para abrir la ficha"));
    tip.hidden = false;
    const r = tip.getBoundingClientRect();
    let l = x + 16, t = y + 16;
    if (l + r.width > innerWidth - 8) l = x - r.width - 16;
    if (t + r.height > innerHeight - 8) t = Math.max(8, innerHeight - r.height - 8);
    tip.style.left = `${l}px`; tip.style.top = `${t}px`;
  }

  function drawMapa() {
    const ctx = st.capa === "B"
      ? (() => { const a = R.filas.map((f) => Math.abs(f.B)).sort((x, y) => x - y); return { cero: a[Math.floor(a.length * 0.2)], alto: a[Math.floor(a.length * 0.6)] }; })()
      : { cuts: cortes(R.filas.map((f) => f[st.capa])) };
    const chips = h("div", { class: "pm-chips", role: "radiogroup", "aria-label": "Dato para colorear el mapa" },
      ...CAPAS.map(([k, t]) => h("button", { type: "button", role: "radio", class: "pm-chip", "aria-checked": String(k === st.capa), onclick: () => { st.capa = k; draw(); } }, t)));
    const input = h("input", { type: "search", class: "pm-search", placeholder: "Buscar país (p. ej. Japon, Corea)", "aria-label": "Buscar país", autocomplete: "off" });
    const sug = h("div", { class: "pm-sug", role: "listbox", hidden: true });
    const buscables = [...R.filas, ...Object.values(R.incompletos)];
    input.addEventListener("input", () => {
      const r = buscar(buscables, input.value);
      sug.replaceChildren(...(r.length ? r.map((f) => h("button", { type: "button", role: "option", onclick: () => abrir(f.iso) }, f.nombre)) : [h("p", { class: "pm-nada" }, "Sin coincidencias")]));
      sug.hidden = !input.value.trim();
    });
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { const r = buscar(buscables, input.value); if (r[0]) abrir(r[0].iso); } });

    const svg = s("svg", { viewBox: geo.viewBox, class: "pm-map", role: "group", "aria-label": `Mapa mundial coloreado por ${CAPAS.find(([k]) => k === st.capa)[1].toLowerCase()}` });
    const defs = s("defs"); const pat = s("pattern", { id: "pm-rayas", width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
    pat.append(s("rect", { width: 5, height: 5, fill: "#fff" }), s("rect", { width: 2.4, height: 5, fill: "#15382f" })); defs.append(pat); svg.append(defs);
    for (const [iso, d] of Object.entries(geo.paises)) {
      const f = R.porIso[iso], inc = R.incompletos[iso];
      const p = s("path", { d, class: iso === "MEX" ? "pm-pais pm-mex" : f || inc ? "pm-pais pm-dato" : "pm-pais", fill: iso === "MEX" ? "url(#pm-rayas)" : colorDe(st.capa, f || inc, ctx) });
      if (inc) {
        p.setAttribute("tabindex", "0"); p.setAttribute("role", "button"); p.setAttribute("aria-label", `${inc.nombre}: datos incompletos en los últimos 12 meses`);
        p.addEventListener("click", () => abrir(iso));
        p.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); abrir(iso); } });
      }
      if (f) {
        p.setAttribute("tabindex", "0"); p.setAttribute("role", "button"); p.setAttribute("aria-label", `${f.nombre}: comercio ${mdd(f.T)} millones de dólares`);
        p.addEventListener("mousemove", (e) => tipDe(f, e.clientX, e.clientY));
        p.addEventListener("mouseleave", () => { tip.hidden = true; });
        p.addEventListener("click", () => abrir(iso));
        p.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); abrir(iso); } });
      }
      svg.append(p);
    }
    const ley = h("div", { class: "pm-legend" },
      ...(st.capa === "B"
        ? [["neg2", "Déficit mayor"], ["neg1", "Déficit"], ["cero", "Cercano a cero"], ["pos1", "Superávit"], ["pos2", "Superávit mayor"]].map(([k, t]) => h("span", {}, h("i", { class: "pm-sw", style: `background:${PAL.div[k]}` }), t))
        : [h("span", {}, "Menor"), ...PAL.seq.map((c) => h("i", { class: "pm-sw", style: `background:${c}` })), h("span", {}, "Mayor (quintiles)")]),
      h("span", {}, h("i", { class: "pm-sw pm-sw-mex" }), "México"), h("span", {}, h("i", { class: "pm-sw", style: `background:${PAL.none}` }), "Sin dato publicado"));

    const orden = st.capa === "B" ? [...R.filas].sort((a, b) => a.B - b.B) : [...R.filas].sort((a, b) => b[st.capa] - a[st.capa]);
    const filas = st.todos ? orden : orden.slice(0, 20);
    const incs = st.todos ? Object.values(R.incompletos).sort((a, b) => a.nombre.localeCompare(b.nombre, "es")) : [];
    const tabla = h("table", { class: "pm-tabla" },
      h("caption", {}, { T: "Principales socios comerciales de México", X: "Principales destinos de las exportaciones de México",
        M: "Principales orígenes de las importaciones de México", B: "Saldo comercial de México por socio" }[st.capa],
        h("span", { class: "pm-cap-u" }, `Millones de dólares · ${periodo}${st.capa === "B" ? " · de mayor déficit a mayor superávit" : ""}`)),
      h("thead", {}, h("tr", {}, ...["#", "País", "Comercio", "Export.", "Import.", "Saldo"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, ...filas.map((f) => h("tr", { tabindex: "0", onclick: () => abrir(f.iso), onkeydown: (e) => { if (e.key === "Enter") abrir(f.iso); } },
        h("td", {}, String(f.lugar)), h("td", {}, f.nombre), h("td", {}, mdd(f.T)), h("td", {}, mdd(f.X)), h("td", {}, mdd(f.M)), h("td", { class: f.B < 0 ? "neg" : "pos" }, mdd(f.B)))),
        ...incs.map((f) => h("tr", { tabindex: "0", class: "pm-incompleto", onclick: () => abrir(f.iso), onkeydown: (e) => { if (e.key === "Enter") abrir(f.iso); } },
          h("td", {}, "—"), h("td", {}, f.nombre, h("small", { class: "pm-falta" }, `Datos incompletos: ${f.faltan.map(mesLargo).join(", ")}`)), h("td", {}, "—"), h("td", {}, mdd(f.X)), h("td", {}, mdd(f.M)), h("td", {}, "—")))));
    const nInc = Object.keys(R.incompletos).length;
    const mas = h("button", { type: "button", class: "pm-mas", onclick: () => { st.todos = !st.todos; draw(); } }, st.todos ? "Ver solo los 20 principales" : `Ver los ${R.filas.length + nInc} países`);
    body.replaceChildren(
      h("div", { class: "pm-ctrl" }, chips, h("div", { class: "pm-buscador" }, input, sug),
        h("button", { type: "button", class: "pm-btn ghost pm-cmp-open", onclick: () => abrirCmp([]) }, "Comparar socios")),
      h("div", { class: "pm-grid" },
        h("div", { class: "pm-box" }, svg, ley, h("p", { class: "pm-src" }, `Fuente: ${fuenteTxt}. Millones de dólares, ${periodo}. ${geo.fuente}. Gris: sin dato publicado.`)),
        h("div", { class: "pm-box pm-tabla-box" }, tabla, mas, h("p", { class: "pm-src" }, `# = lugar por comercio total entre ${R.filas.length} economías que Banxico desglosa con 12 meses completos.`))));
  }

  function silueta(iso) {
    const svg = s("svg", { viewBox: geo.viewBox, class: "pm-sil", "aria-hidden": "true" });
    if (geo.paises[iso]) svg.append(s("path", { d: geo.paises[iso], fill: "#10312b" }));
    requestAnimationFrame(() => { try { const b = svg.querySelector("path")?.getBBox(); if (b && b.width) { const m = Math.max(b.width, b.height) * 0.08; svg.setAttribute("viewBox", `${b.x - m} ${b.y - m} ${b.width + 2 * m} ${b.height + 2 * m}`); } } catch { /* sin silueta */ } });
    return svg;
  }

  // Tooltip de las gráficas: se coloca junto al cursor y nunca sale de la pantalla.
  function tipEn(nodos, x, y) {
    tip.replaceChildren(...nodos.filter(Boolean)); tip.hidden = false;
    const r = tip.getBoundingClientRect();
    let l = x + 14, t = y + 14;
    if (l + r.width > innerWidth - 8) l = x - r.width - 14;
    if (t + r.height > innerHeight - 8) t = Math.max(8, innerHeight - r.height - 8);
    tip.style.left = `${l}px`; tip.style.top = `${t}px`;
  }
  const filaTip = (k, v, cls) => h("div", { class: "pm-tip-row" }, h("span", {}, k), h("span", { class: cls || "" }, v));

  // Escala con cifras redondas (4 líneas) y etiquetas en mdd o miles de millones según el tamaño.
  function escala(maximo) {
    const bruto = Math.max(1, maximo), r = bruto / 4, e = 10 ** Math.floor(Math.log10(r));
    const paso = [1, 2, 2.5, 5, 10].map((k) => k * e).find((k) => k >= r);
    const enMiles = paso * 4 >= 10_000_000; // ≥ 10 mil millones de dólares
    const divisor = enMiles ? 1_000_000 : 1000;
    const decimales = Math.min(6, String(Number((paso / divisor).toFixed(6))).split(".")[1]?.length || 0);
    return { max: paso * 4, paso, enMiles,
      eje: (v) => nf(decimales).format(v / divisor),
      txt: (v) => (enMiles ? `${nf(1).format(v / 1_000_000)} mil millones` : `${nf(0).format(v / 1000)} millones`),
      unidad: enMiles ? "Miles de millones de dólares" : "Millones de dólares" };
  }

  function graficaAnual(iso, ancho) {
    const nombre = data.comercio.paises[iso].nombre;
    const filas = anuales(data.comercio.paises[iso].mensual, data.comercio.periodo_ultimo);
    const W = Math.max(300, Math.round(ancho || 760)), H = W < 520 ? 230 : 280, L = 52, B = 30, T = 26, Rr = 8;
    const sc = escala(Math.max(...filas.flatMap((f) => [f.X ?? 0, f.M ?? 0])));
    const y = (v) => T + (H - B - T) * (1 - v / sc.max);
    const bw = (W - L - Rr) / Math.max(1, filas.length);
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "pm-chart", role: "img", "aria-label": `Exportaciones e importaciones anuales de México con ${nombre}, ${filas[0]?.anio}–${filas.at(-1)?.anio}` });
    { const t = s("text", { x: 4, y: 12, class: "pm-ax" }); t.textContent = sc.unidad; svg.append(t); }
    for (let k = 0; k <= 4; k++) {
      const v = sc.paso * k, yy = y(v);
      svg.append(s("line", { x1: L, x2: W - Rr, y1: yy, y2: yy, stroke: k ? "#e8efeb" : "#adc4b8" }));
      const t = s("text", { x: L - 8, y: yy + 4, "text-anchor": "end", class: "pm-ax" }); t.textContent = sc.eje(v); svg.append(t);
    }
    const cada = Math.max(1, Math.ceil(filas.length / Math.max(4, Math.floor((W - L) / 46))));
    filas.forEach((f, i) => {
      const x0 = L + i * bw, w = Math.max(2, bw * 0.36), gap = bw * 0.1, ult = i === filas.length - 1;
      const g = s("g", { class: "pm-anio" });
      g.append(s("rect", { x: x0, y: T, width: bw, height: H - B - T, fill: "transparent", class: "pm-hit" }));
      [["X", PAL.x, x0 + gap], ["M", PAL.m, x0 + gap + w]].forEach(([k, c, xx]) => {
        if (f[k] == null) return;
        const hh = Math.max(1, (H - B) - y(f[k]));
        g.append(s("rect", { x: xx, y: y(f[k]), width: w - 1, height: hh, rx: Math.min(3, w / 3), fill: c, opacity: f.parcial ? 0.55 : 1 }));
      });
      if ((filas.length - 1 - i) % cada === 0) {
        const t = s("text", { x: x0 + bw / 2, y: H - 10, "text-anchor": "middle", class: ult ? "pm-ax pm-ax-b" : "pm-ax" });
        t.textContent = f.parcial ? `${f.anio}*` : String(f.anio); g.append(t);
      }
      const nodos = [h("div", { class: "pm-tip-name" }, f.parcial ? `${f.anio} (ene–${MESES[f.meses - 1]})` : String(f.anio)),
        filaTip("Exportaciones de México", f.X == null ? "sin dato" : `${mdd(f.X)} mdd`),
        filaTip("Importaciones de México", f.M == null ? "sin dato" : `${mdd(f.M)} mdd`),
        filaTip("Saldo", f.B == null ? "—" : `${mdd(f.B)} mdd`, f.B == null ? "" : f.B < 0 ? "neg" : "pos"),
        f.vT == null ? null : filaTip("Comercio vs. año previo", pct(f.vT))];
      g.addEventListener("mousemove", (e) => { g.classList.add("on"); tipEn(nodos, e.clientX, e.clientY); });
      g.addEventListener("mouseleave", () => { g.classList.remove("on"); tip.hidden = true; });
      svg.append(g);
    });
    // Etiqueta directa solo en el último año completo: el resto vive en el tooltip.
    const ref = [...filas].reverse().find((f) => !f.parcial && f.T != null);
    if (ref && W >= 520) {
      const i = filas.indexOf(ref), x0 = L + i * bw;
      const t = s("text", { x: Math.min(W - Rr, x0 + bw / 2), y: Math.max(12, Math.min(y(ref.X ?? 0), y(ref.M ?? 0)) - 8), "text-anchor": i > filas.length - 3 ? "end" : "middle", class: "pm-ax pm-ax-b" });
      t.textContent = `${ref.anio}: ${sc.txt(ref.T)} de dólares de comercio`; svg.append(t);
    }
    return { svg, nota: `Por año.${filas.at(-1)?.parcial ? ` *${filas.at(-1).anio}: enero a ${MESES_L[filas.at(-1).meses - 1]}.` : ""} Pase el cursor sobre un año para ver el detalle.` };
  }

  function graficaMensual(iso, rango, ancho) {
    const p = data.comercio.paises[iso].mensual, nombre = data.comercio.paises[iso].nombre;
    // Eje continuo por meses de calendario: un mes que no viene en la fuente queda como hueco en ambas series.
    const conDato = Object.keys(p).sort();
    const meses = [];
    { const ini = conDato[0], fin = data.comercio.periodo_ultimo > conDato.at(-1) ? data.comercio.periodo_ultimo : conDato.at(-1);
      if (ini) { let [yy, m] = ini.split("-").map(Number); const [yf, mf] = fin.split("-").map(Number);
        while (yy < yf || (yy === yf && m <= mf)) { meses.push(`${yy}-${String(m).padStart(2, "0")}`); m += 1; if (m > 12) { m = 1; yy += 1; } } } }
    const ver = rango === "todo" ? meses : meses.slice(-36);
    const W = Math.max(300, Math.round(ancho || 760)), H = W < 520 ? 230 : 280, L = 52, B = 30, T = 22, Rr = W < 520 ? 10 : 96;
    const sc = escala(Math.max(...ver.flatMap((m) => [p[m]?.X ?? 0, p[m]?.M ?? 0])));
    const x = (i) => L + (i * (W - L - Rr)) / Math.max(1, ver.length - 1);
    const y = (v) => T + (H - B - T) * (1 - v / sc.max);
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "pm-chart", role: "img", "aria-label": `Exportaciones e importaciones mensuales de México con ${nombre}, ${mesLargo(ver[0])} a ${mesLargo(ver.at(-1))}` });
    for (let k = 0; k <= 4; k++) {
      const v = sc.paso * k, yy = y(v);
      svg.append(s("line", { x1: L, x2: W - Rr, y1: yy, y2: yy, stroke: k ? "#e8efeb" : "#adc4b8" }));
      const t = s("text", { x: L - 8, y: yy + 4, "text-anchor": "end", class: "pm-ax" }); t.textContent = sc.eje(v); svg.append(t);
    }
    { const t = s("text", { x: 4, y: 12, class: "pm-ax" }); t.textContent = sc.unidad; svg.append(t); }
    const cabe = Math.max(3, Math.floor((W - L - Rr) / 74));
    const marcas = ver.length <= 36 ? ver.map((m, i) => i).filter((i) => (ver.length - 1 - i) % 6 === 0) : ver.map((m, i) => i).filter((i) => ver[i].endsWith("-01"));
    const salto = Math.max(1, Math.ceil(marcas.length / cabe));
    marcas.filter((_, k) => (marcas.length - 1 - k) % salto === 0).forEach((i) => {
      const t = s("text", { x: x(i), y: H - 10, "text-anchor": i === 0 ? "start" : x(i) >= W - 40 ? "end" : "middle", class: "pm-ax" });
      t.textContent = ver.length > 36 ? ver[i].slice(0, 4) : mesLargo(ver[i]); svg.append(t);
    });
    // Área suave bajo exportaciones y líneas de 2.5 px; un mes sin dato corta ambas.
    for (const [k, c, area] of [["M", PAL.m, false], ["X", PAL.x, true]]) {
      let tramo = [];
      const cerrar = () => {
        if (tramo.length > 1) {
          if (area) svg.append(s("polygon", { points: `${tramo[0][0]},${y(0)} ${tramo.map((q) => q.join(",")).join(" ")} ${tramo.at(-1)[0]},${y(0)}`, fill: c, opacity: 0.10 }));
          svg.append(s("polyline", { points: tramo.map((q) => q.join(",")).join(" "), fill: "none", stroke: c, "stroke-width": 2.5, "stroke-linejoin": "round", "stroke-linecap": "round" }));
        } else if (tramo.length === 1) svg.append(s("circle", { cx: tramo[0][0], cy: tramo[0][1], r: 2.5, fill: c }));
        tramo = [];
      };
      ver.forEach((m, i) => { const v = p[m]?.[k]; if (v == null) cerrar(); else tramo.push([x(i).toFixed(1), y(v).toFixed(1)]); });
      cerrar();
    }
    // Etiquetas directas en el último dato (en pantallas anchas) en lugar de leyenda flotante.
    const u = ver.at(-1), ux = x(ver.length - 1);
    if (W >= 520) {
      const ly = [["X", PAL.x, "Export."], ["M", PAL.m, "Import."]].filter(([k]) => p[u]?.[k] != null).map(([k, c, t]) => ({ k, c, t, yy: y(p[u][k]) }));
      if (ly.length === 2 && Math.abs(ly[0].yy - ly[1].yy) < 26) { const mid = (ly[0].yy + ly[1].yy) / 2, arr = ly[0].yy < ly[1].yy ? -1 : 1; ly[0].yy = mid + arr * 13; ly[1].yy = mid - arr * 13; }
      ly.forEach(({ k, c, t, yy }) => {
        svg.append(s("circle", { cx: ux, cy: y(p[u][k]), r: 3.5, fill: c, stroke: "#fff", "stroke-width": 1.5 }));
        const tx = s("text", { x: ux + 8, y: yy - 2, class: "pm-end", fill: c }); tx.textContent = t; svg.append(tx);
        const tv = s("text", { x: ux + 8, y: yy + 12, class: "pm-end-v" }); tv.textContent = sc.eje(p[u][k]); svg.append(tv);
      });
    }
    // Cruz y tooltip al pasar el cursor.
    const cruz = s("line", { y1: T, y2: H - B, stroke: "#2c7961", "stroke-dasharray": "3 3", visibility: "hidden" });
    const pX = s("circle", { r: 4, fill: PAL.x, stroke: "#fff", "stroke-width": 1.5, visibility: "hidden" });
    const pM = s("circle", { r: 4, fill: PAL.m, stroke: "#fff", "stroke-width": 1.5, visibility: "hidden" });
    const capa = s("rect", { x: L, y: T, width: W - L - Rr, height: H - B - T, fill: "transparent" });
    svg.append(cruz, pM, pX, capa);
    const ocultar = () => { [cruz, pX, pM].forEach((n) => n.setAttribute("visibility", "hidden")); tip.hidden = true; };
    capa.addEventListener("mousemove", (e) => {
      const r = svg.getBoundingClientRect(), vx = ((e.clientX - r.left) / r.width) * W;
      const i = Math.max(0, Math.min(ver.length - 1, Math.round(((vx - L) / (W - L - Rr)) * (ver.length - 1))));
      const m = ver[i], d = p[m] || {}, cx = x(i);
      cruz.setAttribute("x1", cx); cruz.setAttribute("x2", cx); cruz.setAttribute("visibility", "visible");
      for (const [n, k] of [[pX, "X"], [pM, "M"]]) { if (d[k] == null) n.setAttribute("visibility", "hidden"); else { n.setAttribute("cx", cx); n.setAttribute("cy", y(d[k])); n.setAttribute("visibility", "visible"); } }
      const ok = d.X != null && d.M != null;
      tipEn([h("div", { class: "pm-tip-name" }, mesLargo(m)),
        filaTip("Exportaciones de México", d.X == null ? "sin dato" : `${mdd(d.X)} mdd`),
        filaTip("Importaciones de México", d.M == null ? "sin dato" : `${mdd(d.M)} mdd`),
        filaTip("Saldo", ok ? `${mdd(d.X - d.M)} mdd` : "—", ok ? (d.X - d.M < 0 ? "neg" : "pos") : "")], e.clientX, e.clientY);
    });
    capa.addEventListener("mouseleave", ocultar);
    return { svg, meses: ver, nota: `Por mes. Pase el cursor sobre la gráfica para ver cada mes.` };
  }

  // Tira de lugar entre los socios: cada punto es una economía (escala logarítmica, porque Estados Unidos
  // concentra más de la mitad del comercio); el punto oscuro es el país de la ficha.
  function tira(k, iso) {
    const vals = R.filas.map((f) => ({ iso: f.iso, v: k === "B" ? f.B : f[k] })).filter((q) => q.v != null);
    const W = 200, Hh = 22;
    const tr = (v) => (k === "B" ? Math.sign(v) * Math.log10(1 + Math.abs(v)) : Math.log10(1 + Math.max(0, v)));
    const t = vals.map((q) => tr(q.v)), lo = Math.min(...t), hi = Math.max(...t), rg = hi - lo || 1;
    const svg = s("svg", { viewBox: `0 0 ${W} ${Hh}`, class: "pm-tira", "aria-hidden": "true" });
    svg.append(s("line", { x1: 6, x2: W - 6, y1: Hh / 2, y2: Hh / 2, stroke: "#d5dfda" }));
    let propio = null;
    vals.forEach((q, i) => { const cx = 6 + ((t[i] - lo) / rg) * (W - 12); if (q.iso === iso) propio = cx; else svg.append(s("circle", { cx, cy: Hh / 2, r: 2.4, fill: "#E2D6C8" })); });
    if (propio != null) svg.append(s("circle", { cx: propio, cy: Hh / 2, r: 5.5, fill: "#10312b", stroke: "#fff", "stroke-width": 2 }));
    return svg;
  }
  const lugarDe = (k, iso) => {
    if (k === "B") { const f = R.porIso[iso], mismos = R.filas.filter((q) => (f.B < 0 ? q.B < 0 : q.B >= 0)).sort((a, b) => Math.abs(b.B) - Math.abs(a.B)); return mismos.findIndex((q) => q.iso === iso) + 1; }
    return [...R.filas].sort((a, b) => b[k] - a[k]).findIndex((f) => f.iso === iso) + 1;
  };

  function chipVar(v, txt = "anual") {
    if (v == null) return h("span", { class: "pm-chip-v" }, "sin año previo completo");
    const r = Math.round(v * 10) / 10;
    return h("span", {}, h("span", { class: `pm-chip-v ${r > 0 ? "up" : r < 0 ? "down" : ""}` }, `${r > 0 ? "▲ " : r < 0 ? "▼ " : "= "}${pct(v)}`), ` ${txt}`);
  }
  function ic(titulo, periodo, valor, cambio, nota, pie) {
    return h("div", { class: "pm-ic" }, h("div", { class: "pm-ic-h" }, h("b", {}, titulo), h("span", {}, periodo)),
      h("div", { class: "pm-ic-v" }, valor), h("div", { class: "pm-ic-c" }, cambio), h("div", { class: "pm-ic-n" }, nota), pie || null);
  }
  const pieLugar = (k, iso, txt) => h("div", { class: "pm-ic-r" }, tira(k, iso), h("span", {}, `${lugarDe(k, iso)}.º ${txt}`));

  const partIed = (v) => (v < 0.01 ? "menos de 0.01 %" : `${nf(v < 0.1 ? 2 : 1).format(v)} %`);

  // Barras anuales de IED (años completos, serie revisada). Negativos bajo el eje; C y sin dato sin barra.
  function graficaIed(m, nombre, ancho) {
    const W = Math.max(300, Math.round(ancho || 760)), H = W < 520 ? 200 : 230, L = 52, B = 30, T = 24, Rr = 8;
    const vals = m.anual.map((a) => a.mdd).filter((v) => v != null);
    const top = Math.max(0, ...vals), bot = Math.min(0, ...vals);
    const paso = (() => { const r = Math.max(1, (top - bot) / 4), e = 10 ** Math.floor(Math.log10(r)); return [1, 2, 2.5, 5, 10].map((k) => k * e).find((k) => k >= r); })();
    const max = Math.ceil(top / paso) * paso || paso, min = Math.floor(bot / paso) * paso;
    const y = (v) => T + (H - B - T) * (max - v) / (max - min);
    const bw = (W - L - Rr) / m.anual.length;
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "pm-chart", role: "img", "aria-label": `Inversión extranjera directa de ${nombre} en México por año, ${m.anual[0].anio}–${m.anual.at(-1).anio}` });
    { const t = s("text", { x: 4, y: 12, class: "pm-ax" }); t.textContent = "Millones de dólares"; svg.append(t); }
    for (let v = min; v <= max + 1e-9; v += paso) {
      const yy = y(v);
      svg.append(s("line", { x1: L, x2: W - Rr, y1: yy, y2: yy, stroke: Math.abs(v) < 1e-9 ? "#CDBFB1" : "#F1EAE1" }));
      const t = s("text", { x: L - 8, y: yy + 4, "text-anchor": "end", class: "pm-ax" }); t.textContent = `${v < 0 ? "−" : ""}${nf(0).format(Math.abs(v))}`; svg.append(t);
    }
    m.anual.forEach((a, i) => {
      const x0 = L + i * bw, w = Math.max(4, bw * 0.56), g = s("g", { class: "pm-anio" });
      g.append(s("rect", { x: x0, y: T, width: bw, height: H - B - T, fill: "transparent", class: "pm-hit" }));
      if (a.mdd != null && a.mdd !== 0) g.append(s("rect", { x: x0 + (bw - w) / 2, y: Math.min(y(a.mdd), y(0)), width: w, height: Math.max(1, Math.abs(y(a.mdd) - y(0))), rx: Math.min(3, w / 3), fill: a.mdd < 0 ? PAL.div.neg1 : PAL.x }));
      else { const t = s("text", { x: x0 + bw / 2, y: y(0) - 4, "text-anchor": "middle", class: "pm-ax" }); t.textContent = a.estado === "confidencial" ? "C" : a.mdd === 0 ? "0" : "s/d"; g.append(t); }
      const t = s("text", { x: x0 + bw / 2, y: H - 10, "text-anchor": "middle", class: "pm-ax" }); t.textContent = bw < 34 ? `’${String(a.anio).slice(2)}` : String(a.anio); g.append(t);
      const nodos = [h("div", { class: "pm-tip-name" }, String(a.anio)), filaTip(`IED de ${nombre}`, valIed(a), a.mdd < 0 ? "neg" : "")];
      g.addEventListener("mousemove", (e) => { g.classList.add("on"); tipEn(nodos, e.clientX, e.clientY); });
      g.addEventListener("mouseleave", () => { g.classList.remove("on"); tip.hidden = true; });
      svg.append(g);
    });
    return svg;
  }

  function seccionIed(iso, nombre) {
    const m = modeloIed(data.ied, iso);
    if (!m) return [];
    const t = m.total;
    const tipos = h("div", { class: "pm-ied-tipos" }, ...m.tipos.map(([etq, c]) => h("div", { class: "pm-ied-tipo" }, h("span", {}, etq), h("b", { class: c?.mdd < 0 ? "neg" : "" }, valIed(c)))));
    const tarjetas = h("div", { class: "pm-ic-grid pm-ied-grid" },
      ic(`IED de ${nombre}`, m.tramo, h("span", { class: t.mdd < 0 ? "neg" : "" }, valIed(t)),
        m.variacion == null ? "" : chipVar(m.variacion, `vs. ${m.tramoPrevio}`),
        t.estado === "confidencial" ? "la SE no publica la cifra para proteger la confidencialidad" : t.mdd < 0 ? "desinversión neta en el periodo" : "acumulado del año, cifra originalmente publicada",
        m.lugar ? h("div", { class: "pm-ic-r" }, h("span", {}, `${m.lugar}.º origen de ${m.positivos} con inversión positiva${m.participacion != null ? ` · ${partIed(m.participacion)} del total` : ""}`)) : null),
      h("div", { class: "pm-ic" }, h("div", { class: "pm-ic-h" }, h("b", {}, "Por tipo de inversión"), h("span", {}, m.tramo)), tipos,
        h("div", { class: "pm-ic-n" }, "La reinversión y las cuentas entre compañías pueden ser negativas.")));
    // Sin ningún flujo anual distinto de cero, una gráfica vacía no informa: se dice en texto.
    const conBarras = m.anual.some((a) => a.mdd != null && a.mdd !== 0);
    const conf = m.anual.filter((a) => a.estado === "confidencial").map((a) => a.anio);
    const box = h("div", { class: "pm-chart-box" });
    if (conBarras) {
      const pintar = () => box.replaceChildren(graficaIed(m, nombre, box.clientWidth));
      requestAnimationFrame(pintar);
      let ancho = 0;
      if (typeof ResizeObserver === "function") {
        iedObserver = new ResizeObserver(() => {
          const w = box.clientWidth;
          if (w && Math.abs(w - ancho) > 8) { ancho = w; pintar(); }
        });
        iedObserver.observe(box);
      }
    } else {
      box.append(h("p", { class: "pm-src" }, `${m.anual.some(a => a.mdd === 0) ? "Los flujos anuales publicados son cero." : "El RNIE no ofrece montos anuales públicos para este origen en el periodo."}${conf.length ? ` El RNIE reserva la cifra de ${conf.join(", ")}.` : ""}`));
    }
    const tabla = h("details", {class:"pm-datos"}, h("summary", {}, "Ver cifras anuales de IED"),
      h("table", {class:"pm-tabla"}, h("thead", {}, h("tr", {}, h("th", {scope:"col"}, "Año"), h("th", {scope:"col"}, "IED en millones de dólares"))),
        h("tbody", {}, ...m.anual.map(a => h("tr", {}, h("th", {scope:"row"}, String(a.anio)), h("td", {}, valIed(a)))))));
    const [ry, rq] = m.revision.split("-T");
    return [
      h("h4", { class: "pm-f-h4" }, `Inversión extranjera directa de ${nombre} en México`), tarjetas,
      h("section", { class: "pm-box pm-sec" }, h("b", {}, `Por año, ${m.anual[0].anio}–${m.anual.at(-1).anio}`), box, tabla,
        h("p", { class: "pm-src" }, "Fuente: Secretaría de Economía, Registro Nacional de Inversiones Extranjeras (",
          h("a", { href: data.ied.pagina, target: "_blank", rel: "noopener" }, "RNIE"),
          `). ${m.tramo}: cifras originalmente publicadas (`, h("a", { href: data.ied.original.url, target: "_blank", rel: "noopener" }, "cuadro"),
          `); años completos: cifras actualizadas al ${rq}.º trimestre de ${ry} (`, h("a", { href: data.ied.revisada.url, target: "_blank", rel: "noopener" }, "cuadro"),
          "). El país corresponde al origen del inversionista directo. Montos en millones de dólares corrientes. La letra C identifica cifras confidenciales.")),
    ];
  }

  function drawFicha(iso) {
    const pais = data.comercio.paises[iso], acs = acuerdosDe(acuerdos, iso);
    const inc = R.incompletos[iso];
    const f = R.porIso[iso] || { iso, nombre: pais.nombre, X: null, M: null, T: null, B: null, vX: null, vM: null, vT: null, lugar: null, part: null };
    const vigentes = acs.filter((a) => a.estatus === "vigente" && a.tipo !== "APPRI" && a.tipo !== "Regional" && a.vigor);
    const per12 = `${MESES[+R.inicio.slice(5) - 1]} ${R.inicio.slice(2, 4)}–${MESES[+R.fin.slice(5) - 1]} ${R.fin.slice(2, 4)}`;

    // Navegación entre socios por lugar, como en Panorama Estatal (‹ anterior · siguiente ›).
    const i = R.filas.findIndex((q) => q.iso === iso);
    const prev = i > 0 ? R.filas[i - 1] : null, next = i >= 0 && i < R.filas.length - 1 ? R.filas[i + 1] : null;
    const top = h("div", { class: "pm-f-top" },
      h("button", { type: "button", class: "pm-volver", onclick: cerrar }, "← Mapa de socios"),
      h("div", { class: "pm-f-nav" },
        prev ? h("button", { type: "button", class: "pm-volver", onclick: () => abrir(prev.iso), title: `${prev.lugar}.º socio` }, `‹ ${prev.nombre}`) : null,
        next ? h("button", { type: "button", class: "pm-volver", onclick: () => abrir(next.iso), title: `${next.lugar}.º socio` }, `${next.nombre} ›`) : null));

    const prod = data.descargas?.[iso];
    const botones = prod ? [
      prod.pdf ? h("a", { class: "pm-btn", href: prod.pdf, download: `Ficha_Mexico_${iso}_${R.fin}.pdf` }, "Descargar PDF") : null,
      prod.xlsx ? h("a", { class: "pm-btn ghost", href: prod.xlsx, download: `Comercio_Mexico_${iso}_${R.fin}.xlsx` }, "Excel") : null,
      prod.png ? h("a", { class: "pm-btn ghost", href: prod.png, download: `Comercio_Mexico_${iso}_${R.fin}.png` }, "Tarjeta") : null,
      prod.png ? h("a", { class: "pm-btn ghost", href: `consulta/socio/${iso}/tarjeta.png`, download: `SE_${iso}_${R.fin}.png` }, "Tarjeta horizontal") : null,
    ].filter(Boolean) : [];

    if (R.porIso[iso]) botones.push(h("button", { type: "button", class: "pm-btn ghost", onclick: () => abrirCmp([iso]) }, "Comparar"));
    const hero = h("div", { class: "pm-hero" }, silueta(iso),
      h("div", {}, h("h3", { class: "pm-hero-t" }, f.nombre),
        h("p", { class: "pm-hero-s" }, f.lugar ? `${f.lugar}.º socio comercial de México${f.part != null ? ` · ${participacionComercial(f.part)} del comercio total` : ""} (${periodo})` : `Comercio con México · ${pais.region || ""}`),
        h("div", { class: "pm-tags" }, ...(vigentes.length ? vigentes.map((a) => h("span", { class: "pm-tag" }, `${a.corto} · ${a.vigor.slice(0, 4)}`)) : [h("span", { class: "pm-tag pm-tag-gris" }, !acuerdos ? "Catálogo de acuerdos no disponible" : (acuerdos.en_negociacion || []).some((x) => x.paises?.includes(iso)) ? "TLC en negociación" : "Sin acuerdo comercial catalogado")]))),
      h("div", { class: "pm-desc" }, ...(botones.length ? botones : [h("span", {class: "pm-src"}, "Consulta la serie de este socio en la base histórica completa.")])));

    const frases = inc
      ? [`La serie de Banxico tiene datos incompletos en ${inc.faltan.map(mesLargo).join(", ")} para ${f.nombre}. Por eso esta ficha no suma los últimos 12 meses ni calcula su lugar ni su participación; las gráficas muestran ese hueco.`]
      : lectura(f, R.filas.length, mesLargo(R.fin)).split(/(?<=\.)\s+(?=[A-ZÁÉÍÓÚÑ])/);
    const lec = h("ul", { class: "pm-lec" }, ...frases.map((t) => h("li", {}, t)));

    const um = R.fin, d = pais.mensual[um] || {}, dAnt = pais.mensual[`${+um.slice(0, 4) - 1}${um.slice(4)}`] || {};
    const tMes = d.X != null && d.M != null ? d.X + d.M : null, tAnt = dAnt.X != null && dAnt.M != null ? dAnt.X + dAnt.M : null;
    const cards = inc ? null : h("div", { class: "pm-ic-grid" },
      ic("Comercio total", per12, `${mdd(f.T, 0)} mdd`, chipVar(f.vT), "exportaciones más importaciones", pieLugar("T", iso, `de ${R.filas.length}`)),
      ic("Exportaciones de México", per12, `${mdd(f.X, 0)} mdd`, chipVar(f.vX), `lo que México le vende a ${f.nombre}`, pieLugar("X", iso, "destino")),
      ic("Importaciones de México", per12, `${mdd(f.M, 0)} mdd`, chipVar(f.vM), `lo que México le compra a ${f.nombre}`, pieLugar("M", iso, "origen")),
      ic("Saldo de México", per12, h("span", { class: f.B < 0 ? "neg" : f.B > 0 ? "pos" : "" }, `${f.B > 0 ? "+" : ""}${mdd(f.B, 0)} mdd`), "",
        f.B < 0 ? "déficit: México compra más de lo que vende" : f.B > 0 ? "superávit: México vende más de lo que compra" : "equilibrio", pieLugar("B", iso, f.B < 0 ? "mayor déficit" : "mayor superávit")),
      ic("Participación", per12, f.part == null ? "—" : `${participacionComercial(f.part)}`, "", f.part == null ? "falta un mes del total nacional" : "del comercio total de México",
        f.part == null ? null : h("div", { class: "pm-bar" }, h("i", { style: `width:${Math.max(1, Math.min(100, f.part)).toFixed(1)}%` }))),
      ic("Último mes", mesLargo(um), tMes == null ? "—" : `${mdd(tMes, 0)} mdd`, tMes != null && tAnt ? chipVar((tMes / tAnt - 1) * 100, `vs. ${mesLargo(`${+um.slice(0, 4) - 1}${um.slice(4)}`)}`) : "",
        d.X != null && d.M != null ? `exportaciones ${mdd(d.X, 0)} · importaciones ${mdd(d.M, 0)} mdd` : "sin dato completo del mes"));

    // Gráfica: anual por defecto (todo el histórico disponible); mensual a 3 años o completo.
    let modo = "anual";
    const chartBox = h("div", { class: "pm-chart-box" }), notaG = h("p", { class: "pm-nota-g" });
    const ley = h("div", { class: "pm-legend" }, h("span", {}, h("i", { class: "pm-sw", style: `background:${PAL.x}` }), "Exportaciones de México"), h("span", {}, h("i", { class: "pm-sw", style: `background:${PAL.m}` }), "Importaciones de México"));
    const pintar = () => { tip.hidden = true; const g = modo === "anual" ? graficaAnual(iso, chartBox.clientWidth) : graficaMensual(iso, modo === "todo" ? "todo" : "36", chartBox.clientWidth); chartBox.replaceChildren(g.svg); notaG.replaceChildren(g.nota);
      notaG.append(" " + criterioComercio(pais.mensual, g.meses) + " ",
          h("a", {href: "https://www.banxico.org.mx/SieInternet/consultarDirectorioInternetAction.do?accion=consultarCuadroAnalitico&idCuadro=CA7", target: "_blank", rel: "noopener"}, "Nota de Banxico"));
    };
    const modos = h("div", { class: "pm-chips", role: "radiogroup", "aria-label": "Vista de la gráfica" },
      ...[["anual", "Anual"], ["36", "Mensual · 3 años"], ["todo", `Mensual · desde ${Object.keys(pais.mensual).sort()[0]?.slice(0, 4) || ""}`]].map(([k, t]) => h("button", { type: "button", role: "radio", class: "pm-chip", "aria-checked": String(k === modo), onclick: (e) => { modo = k; modos.querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", String(b === e.currentTarget))); pintar(); } }, t)));
    pintar();
    let ultimoAncho = 0;
    ro = typeof ResizeObserver === "function" ? new ResizeObserver(() => { const w = chartBox.clientWidth; if (w && Math.abs(w - ultimoAncho) > 8) { ultimoAncho = w; pintar(); } }) : null;
    ro?.observe(chartBox);

    const ult = R.meses.slice().reverse();
    const tablaMes = h("details", { class: "pm-datos" }, h("summary", {}, "Ver datos de los últimos 12 meses"),
      h("table", { class: "pm-tabla pm-tabla-mes" },
        h("thead", {}, h("tr", {}, ...["Mes", "Export.", "Import.", "Comercio", "Saldo"].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", {}, ...ult.map((m) => {
          const r = pais.mensual[m] || {}, ok = r.X != null && r.M != null;
          return h("tr", {}, h("td", {}, mesLargo(m)), h("td", {}, mdd(r.X ?? null)), h("td", {}, mdd(r.M ?? null)), h("td", {}, ok ? mdd(r.X + r.M) : "—"), h("td", { class: ok ? (r.X - r.M < 0 ? "neg" : "pos") : "" }, ok ? mdd(r.X - r.M) : "—"));
        }))), h("p", { class: "pm-src" }, "Millones de dólares."));

    const fecha = (a) => (a.vigor ? `${+a.vigor.slice(8)} ${MESES[+a.vigor.slice(5, 7) - 1]} ${a.vigor.slice(0, 4)}` : "por confirmar");
    const marco = acs.length
      ? acs.map((a) => h("div", { class: "pm-acuerdo" }, h("span", {}, h("b", {}, a.fuente ? h("a", { href: a.fuente, target: "_blank", rel: "noopener" }, a.corto) : a.corto), ` · ${a.nombre}`, a.nota ? h("small", {}, a.nota) : null),
        h("span", { class: "pm-acuerdo-f" }, a.estatus !== "vigente" ? "Firmado, sin entrar en vigor" : a.vigor ? `En vigor desde ${fecha(a)}` : "Vigente (fecha por confirmar)")))
      : [h("p", { class: "pm-src" }, acuerdos ? "Sin acuerdos registrados para este socio en el catálogo consultado." : "El catálogo de acuerdos no está disponible.")];

    body.replaceChildren(top, hero, lec,
      ...(cards ? [h("h4", { class: "pm-f-h4" }, "Comercio con México · últimos 12 meses"), cards] : []),
      h("h4", { class: "pm-f-h4" }, "Comercio a lo largo del tiempo"),
      h("section", { class: "pm-box pm-sec" }, h("div", { class: "pm-g-top" }, modos, ley), chartBox, notaG, tablaMes),
      ...seccionIed(iso, f.nombre),
      h("h4", { class: "pm-f-h4" }, "Marco comercial"),
      h("section", { class: "pm-box pm-sec" }, ...marco,
        h("p", { class: "pm-src" }, "Fuentes: Secretaría de Economía (tratados y acuerdos), OMC (acuerdos regionales), ALADI y UNCTAD (acuerdos de inversión).")),
      h("p", { class: "pm-src pm-f-src" }, `Comercio: ${fuenteTxt}, dólares corrientes. Importaciones por país de origen. El acumulado requiere doce meses completos. Corte: ${mesLargo(R.fin)}. ${geo.fuente}.`));
  }

  let ro = null, iedObserver = null;
  function abrirCmp(isos, push = true, measure, period) {
    st.measure=measure; st.period=period;
    st.abierta = null; st.comparar = isos.slice(0, MAX_SOCIOS); tip.hidden = true;
    if (push && opts.onRoute) opts.onRoute(st.comparar.length ? `cmp-${st.comparar.join("-")}` : "cmp");
    draw(); root.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function cambiarCmp(isos, i) {
    st.comparar = isos;
    if (opts.onRoute) opts.onRoute(comparisonRoute(isos,st.measure,st.period));
    draw();
    body.querySelectorAll(".pm-cmp-pick select")[i]?.focus({preventScroll: true});
  }

  function drawCmp() {
    const sel = st.comparar;
    const opciones = [...R.filas].sort((a, b) => a.nombre.localeCompare(b.nombre, "es"));
    const picker = (actual, i) => h("label", { class: "pm-cmp-pick" },
      h("span", { class: "pm-sr" }, `Socio ${i + 1}`),
      h("select", { "aria-label": `Socio ${i + 1}`, onchange: (ev) => {
        const v = ev.target.value, nuevo = [...sel];
        if (!v) nuevo.splice(i, 1); else if (i < nuevo.length) nuevo[i] = v; else nuevo.push(v);
        cambiarCmp([...new Set(nuevo)], i);
      } },
        h("option", { value: "" }, i < sel.length ? "— Quitar —" : "Agregar socio…"),
        ...opciones.map((f) => h("option", { value: f.iso, selected: f.iso === actual ? true : null, disabled: sel.includes(f.iso) && f.iso !== actual ? true : null }, f.nombre))));
    const blocks = [
      h("div", { class: "pm-f-top" }, h("button", { type: "button", class: "pm-volver", onclick: () => { st.comparar = null; if (opts.onRoute) opts.onRoute(null); draw(); } }, "← Mapa de socios")),
      h("h3", { class: "pm-cmp-title" }, "Comparar socios comerciales"),
      h("p", { class: "pm-caption" }, `Elige de 2 a ${MAX_SOCIOS} economías. Últimos 12 meses (${periodo}); el enlace de esta página conserva la selección.`),
      h("div", { class: "pm-cmp-picks" }, ...sel.map((c, i) => picker(c, i)), sel.length < MAX_SOCIOS ? picker(null, sel.length) : null),
    ];
    if (sel.length < 2) {
      blocks.push(h("p", { class: "pm-src" }, sel.length ? "Agrega otro socio para comparar y descargar en Excel." : "Elige al menos dos socios para ver la comparación."));
      body.replaceChildren(...blocks); return;
    }
    const months = ventana(R.fin,24);
    const filas = filasCmpMundial(R, sel, { acuerdos, ied: data.ied });
    blocks.push(botonExcel(h, "pm-btn ghost", () => workbook(excelSocios(R, sel, filas, sel.map(k => modeloIed(data.ied, k)), periodo, fuenteTxt), data.comercio, data.ied, sel, months)));
    const measures = [["monto","Comercio total"],["saldo","Saldo de México"],
      ["peso","Participación en el comercio"],["anual","Cambio anual del comercio"]];
    if (data.ied?.revisada?.anios?.length) measures.push(["ied","IED anual por origen"]);
    blocks.push(plot(h,sel.map(k=>R.porIso[k].nombre),identity(sel),measures,key=>{
      if (key === "ied") {
        const periods = data.ied.revisada.anios.map(String);
        return {periods,unit:"Millones de dólares",note:"SE, RNIE · años completos revisados al corte "+data.ied.revisada.corte,
          rows:sel.map(k=>periods.map(y=>annualInvestment(data.ied,k,y))) };
      }
      return {periods:months,unit:["peso","anual"].includes(key) ? "%" : "Millones de dólares",
        note:key==="saldo" ? "Exportaciones menos importaciones" : key==="anual" ? "Frente al mismo mes del año anterior" :
          key==="peso" ? "Proporción del comercio total de México" : "Exportaciones más importaciones",
        rows:sel.map(k=>months.map(m=>monthly(data.comercio,k,m,key)))};
    },{measure:st.measure,period:st.period,change:(measure,period)=>{
      st.measure=measure;st.period=period;
      opts.onRoute?.(comparisonRoute(sel,measure,period),{replace:true});
    }}));
    const celda = (c, clave) => h("td", { class: c.lista ? "pm-cmp-lista" : "" },
      h("div", { class: `pm-cmp-v${clave === "B" && c.valor < 0 ? " neg" : ""}` }, c.texto),
      c.barra != null ? h("div", { class: "pm-cmp-bar", "aria-hidden": "true" }, h("i", { style: `width:${(c.barra * 100).toFixed(1)}%` })) : null,
      ...c.detalle.map((t) => h("div", { class: "pm-cmp-d" }, t)));
    blocks.push(h("div", { class: "pm-box pm-cmp-wrap", tabindex: "0", role: "region", "aria-label": "Comparación entre socios" },
      h("table", { class: "pm-cmp" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Medida"), ...sel.map((iso) => h("th", { scope: "col" },
          h("button", { type: "button", class: "pm-cmp-link", onclick: () => abrir(iso) }, R.porIso[iso].nombre))))),
        h("tbody", {}, ...filas.map((f) => h("tr", {}, h("th", { scope: "row" }, f.nombre), ...f.celdas.map((c) => celda(c, f.clave))))))),
      h("p", { class: "pm-src" }, `Comercio: ${fuenteTxt}, millones de dólares, ${periodo}; variación frente a los 12 meses previos. Lugar entre ${R.filas.length} economías con 12 meses completos. Las barras comparan solo a los socios elegidos.${data.ied ? " IED: Secretaría de Economía (RNIE), cifras originalmente publicadas, acumuladas desde enero; «Confidencial» no es cero." : ""} Acuerdos: Secretaría de Economía.`));
    body.replaceChildren(...blocks);
  }

  function draw() {
    ro?.disconnect();
    iedObserver?.disconnect();
    ro = iedObserver = null;
    quitarFoto();
    if (st.abierta && data.comercio.paises[st.abierta]) { st.comparar = null; const iso = st.abierta; if (data.comercio.origen) {
      body.replaceChildren(h("p",{role:"status"},"Consultando el histórico del socio…"));
      opts.history().then(full=>{
        data.comercio = full;
        if (st.abierta === iso) draw();
      }).catch(()=>{
        if (st.abierta === iso) body.replaceChildren(h("p",{role:"alert"},"Histórico no disponible para esta edición."),
          h("button",{type:"button",onclick:cerrar},"Volver al mapa"));
      });
      return;
    }
    drawFicha(iso); fotosListas.then(() => ponerFoto(iso)); }
    else if (st.comparar) drawCmp();
    else { st.abierta = null; drawMapa(); }
  }
  draw();
  return { compare: route => {
    const [base,measure,period]=route.split("~");
    abrirCmp(clavesCmpMundial(base,R)||[],false,measure,period);
  }, open: (iso) => abrir(iso, false), close: () => { st.comparar = null; st.abierta = null; draw(); }, resumen: R, destroy: () => { ro?.disconnect(); iedObserver?.disconnect(); tip.remove(); } };
}
