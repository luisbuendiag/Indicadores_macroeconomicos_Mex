import { bloqueProgramas } from "./programas-estatales.mjs";
import { identities, plot } from "./series-se.mjs";
import { botonExcel, estados as excelEstados } from "./comparacion-excel.mjs";
// N-040 · Panorama Estatal: mapa de los 32 estados, tabla ordenable y ficha por estado.
// Lee data/estados.json (contrato de N-039) y assets/geo/mexico_estados.json.
// Módulo autónomo: no depende de app.js; recibe la raíz donde se dibuja.

const NS = "http://www.w3.org/2000/svg";
const PAL = {
  ink: "#161A1D", muted: "#545454", line: "#DCE4E0", cafe: "#10312B", none: "#F2F2F0",
  // Divergente (crecimiento): vino ← gris → verde. Punto medio neutro.
  div: ["#9B2247", "#C17A80", "#E8C9C8", "#E9E5E0", "#C9DDCF", "#7FA894", "#2F6B4F"],
  divCuts: [-4, -2, -0.5, 0.5, 2, 4],
  // Secuencial (montos): un solo tono café, claro → oscuro.
  seq: ["#E8F0EC", "#BFD3CA", "#7FA394", "#3F7A68", "#10312B"],
};

const h = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k.startsWith("on") && typeof v === "function") n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null) n.append(c.nodeType ? c : document.createTextNode(c));
  return n;
};
const s = (tag, attrs = {}) => { const n = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); return n; };

const nf = d => new Intl.NumberFormat("es-MX", { minimumFractionDigits: d, maximumFractionDigits: d, signDisplay: "negative" });
// Signo tipográfico y flecha: el color no basta para distinguir alzas y bajas (daltonismo, impresión).
const conSigno = (v, d = 1) => {
  const r = Math.round(Math.abs(v) * 10 ** d) === 0 ? 0 : v;
  const t = nf(d).format(Math.abs(r));
  return r > 0 ? `▲ +${t}` : r < 0 ? `▼ −${t}` : t;
};
// El PIB estatal llega en millones de pesos; se lee mejor en miles de millones.
const milesMdp = (v) => nf(0).format(Math.round(v / 1000));
const fmt = {
  pct: (v) => v == null ? "—" : `${conSigno(v)} %`,
  pctPlain: (v) => v == null ? "—" : `${nf(1).format(v)} %`,
  mdd: (v) => v == null ? "—" : `${nf(1).format(v)} mdd`,
  mdp: (v) => v == null ? "—" : `${milesMdp(v)} mil mdp`,
  num: (v) => v == null ? "—" : nf(0).format(v),
};
// Una participación positiva pequeña no debe leerse como cero.
const shareText = (k, v) => k === "ETEF" && v > 0 && v < 0.01 ? "<0.01"
  : nf(k === "ETEF" ? 2 : 1).format(v);
const fmtVal = (ind, v) => ind.clave === "INPC" && v != null ? `${nf(2).format(v)} %` : (ind.clave === "ENOE" ? fmt.pctPlain : fmt[ind.formato] || fmt.num)(v);
const fmtCelda = (ind, v) => v == null ? "—" : ind.formato === "mdp" ? milesMdp(v)
  : ind.formato === "mdd" ? nf(1).format(v) : fmtVal(ind, v);
const labelValue = (ind) => ({pct: ind.clave === "ENOE" ? "Tasa %" : "Var. %", mdp: "Miles de mdp",
  mdd: "mdd", num: "Puestos"})[ind.formato];
const months = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];
export function periodoLargo(period) {
  const match = /^(1T|1S|9M)-(\d{4})$/.exec(period);
  return match ? `ene–${({"1T":"mar", "1S":"jun", "9M":"sep"})[match[1]]} ${match[2]}` : period;
}
function displayPeriod(ind) {
  const period = ind.periodo || "";
  const match = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(period);
  return match ? `${months[Number(match[2]) - 1]} ${match[1]}` : periodoLargo(period);
}
const ord = (n) => n == null ? "—" : `${n}°`;

function colorFor(ind, v, cuts) {
  if (v == null) return PAL.none;
  if (ind.escala === "divergente") {
    const i = PAL.divCuts.findIndex((c) => v < c);
    return PAL.div[i === -1 ? PAL.div.length - 1 : i];
  }
  const i = cuts.findIndex((c) => v < c);
  return PAL.seq[i === -1 ? PAL.seq.length - 1 : i];
}
// Cortes secuenciales por quintiles, para que los estados chicos no queden todos en blanco.
function quintiles(vals) {
  const v = vals.filter((x) => x != null).sort((a, b) => a - b);
  if (!v.length) return [];
  return [0.2, 0.4, 0.6, 0.8].map((q) => v[Math.floor(q * (v.length - 1))]);
}

// Línea "detalle" de un indicador para tarjeta y ficha.
function detalle(ind, d, nac) {
  if (!d) return "";
  if (ind.clave === "INPC") return `Mensual: ${nf(2).format(d.variacion_mensual)} % · Índice: ${nf(3).format(d.nivel_indice)}`;
  const parts = [];
  if (d.var != null && ind.clave !== "ITAEE") parts.push(`${fmt.pct(d.var)} anual`);
  if (ind.clave === "IED" && d.comparable != null) {
    const change = d.cambio == null ? "" : ` · ${conSigno(d.cambio)} mdd`;
    parts.push(`Base: ${fmt.mdd(d.comparable)} (${d.periodo_comparable})${change}`);
  }
  if (d.part != null) parts.push(`${shareText(ind.clave, d.part)} % del total nacional`);
  if (ind.clave === "ITAEE" && nac?.valor != null) parts.push(`México: ${fmt.pct(nac.valor)}`);
  if (ind.clave === "ENOE" && nac?.valor != null) parts.push(`México: ${fmt.pctPlain(nac.valor)}`);
  return parts.join(" · ");
}

// Fuentes del subtítulo: las de los indicadores con datos, sin el detalle entre paréntesis.
export function fuentesDe(indicadores) {
  const nombres = [...new Set(indicadores.map((i) => String(i.fuente || "").replace(/\s*\(.*\)\s*$/, "").trim()).filter(Boolean))];
  return nombres.length > 1 ? `${nombres.slice(0, -1).join(", ")} y ${nombres.at(-1)}` : (nombres[0] || "");
}

// Comparador (2 a 4 entidades): un renglón por indicador publicado, una columna por estado y México.
// Cada celda lleva el valor, el detalle que ya muestra la ficha (variación y participación) y el lugar
// entre 32. Las barras solo se dibujan en montos (la escala de una tasa no se compara por longitud).
export const MAX_COMPARAR = 4;
export function filasComparador(data, claves) {
  const ents = claves.map((c) => data.entidades.find((e) => e.clave === c)).filter(Boolean);
  const pct1 = (v) => (v == null ? null : `${nf(1).format(v)} %`);
  return data.indicadores.filter((ind) => ind.estatus !== "pendiente").map((ind) => {
    const k = ind.clave, nac = data.nacional?.[k];
    const detalle = (d) => {
      if (!d) return [];
      const out = [];
      if (["PIB", "ETEF", "IED", "IMSS", "REMESAS"].includes(k) && d.var != null) out.push(`${conSigno(d.var)} % anual`);
      if (k === "IED" && d.var == null && d.cambio != null) out.push(`${conSigno(d.cambio)} mdd vs. un año antes`);
      if (["PIB", "ETEF", "IED", "IMSS", "REMESAS"].includes(k) && d.part != null && d.part !== 100) out.push(`${shareText(k, d.part)} % del país`);
      if (k === "INPC" && Number.isFinite(d.variacion_mensual)) out.push(`${fmtVal(ind, d.variacion_mensual)} mensual`);
      if (k === "ENOE" && d.tasas?.["Informalidad laboral (TIL1)"]) out.push(`informalidad ${pct1(d.tasas["Informalidad laboral (TIL1)"][0])}`);
      return out;
    };
    const monto = ["mdd", "mdp", "num"].includes(ind.formato);
    const celdas = ents.map((e) => { const d = e.ind?.[k]; return { clave: e.clave, valor: d?.valor ?? null, texto: fmtVal(ind, d?.valor ?? null), detalle: detalle(d), lugar: d?.lugar ?? null }; });
    const max = monto ? Math.max(0, ...celdas.map((c) => Math.abs(c.valor ?? 0))) : 0;
    celdas.forEach((c) => { c.barra = monto && max > 0 && c.valor != null ? Math.max(0, c.valor) / max : null; });
    return {
      clave: k, nombre: ind.nombre, periodo: displayPeriod(ind), medida: ind.medida, fuente: ind.fuente,
      lugarPor: ind.lugar_por === "no_aplica" ? null : k === "ENOE" ? "1.º = desocupación más alta" : null,
      celdas, nacional: { texto: fmtVal(ind, nac?.valor ?? null), detalle: detalle(nac) },
    };
  });
}
export const rutaComparar = (claves) => `cmp-${claves.join("-")}`;
export function clavesComparar(route, entidades) {
  const m = /^cmp((?:-\d{2}){0,4})$/.exec(route || "");
  if (!m) return null;
  const validas = new Set(entidades.map((e) => e.clave));
  return [...new Set(m[1].slice(1).split("-"))].filter((c) => validas.has(c)).slice(0, MAX_COMPARAR);
}


export function renderEstatal(root, data, geo, opts = {}) {
  const st = { ind: (data.indicadores.find((i) => i.estatus !== "pendiente") || data.indicadores[0]).clave, abierta: opts.clave || null, descending: false, comparar: opts.comparar ? clavesComparar(opts.comparar, data.entidades) : null };
  const identity = identities();
  const byClave = Object.fromEntries(data.entidades.map((e) => [e.clave, e]));
  const indOf = (k) => data.indicadores.find((i) => i.clave === k);
  const activos = data.indicadores.filter((i) => i.estatus !== "pendiente");
  const pendientes = data.indicadores.filter((i) => i.estatus === "pendiente");

  root.innerHTML = "";
  root.classList.add("pe-root");
  const head = h("div", { class: "pe-head" },
    h("h2", { class: "pe-title" }, "Panorama Estatal"),
    h("p", { class: "pe-caption" }, `32 entidades federativas · ${fuentesDe(activos)}`));
  const aviso = data.estado === "prueba" ? h("p", { class: "pe-aviso", role: "note" }, h("strong", {}, "Vista de prueba. "), data.nota || "") : null;
  const body = h("div", { class: "pe-body" });
  root.append(head, aviso || "", body);

  const tip = h("div", { class: "pe-tip", role: "tooltip", hidden: true });
  document.body.append(tip);

  function openFicha(clave, push = true) {
    st.comparar = null; st.abierta = clave; hideTip();
    if (push && opts.onRoute) opts.onRoute(clave);
    draw();
    root.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function closeFicha() { st.abierta = null; if (opts.onRoute) opts.onRoute(null); draw(); }

  // ---- Tarjeta flotante ----
  function tipContent(e) {
    const rows = data.indicadores.map((ind) => {
      const d = e.ind[ind.clave];
      if (ind.estatus === "pendiente" || !d) return h("div", { class: "pe-tip-row pend" }, h("span", { class: "k" }, ind.nombre), h("span", { class: "v" }, "Por conectar"));
      const lugar = d.lugar ? ` · ${ord(d.lugar)}` : "";
      return h("div", { class: `pe-tip-row${ind.clave === st.ind ? " sel" : ""}` },
        h("span", { class: "k" }, `${ind.nombre} `, h("span", { class: "per" }, displayPeriod(ind))),
        h("span", { class: "v" }, `${fmtVal(ind, d.valor)}${lugar}`));
    });
    return [h("div", { class: "pe-tip-name" }, e.nombre), ...rows,
      h("div", { class: "pe-tip-foot" }, "Clic para abrir la ficha del estado")];
  }
  function showTip(e, x, y) {
    tip.replaceChildren(...tipContent(e)); tip.hidden = false;
    const r = tip.getBoundingClientRect();
    let left = x + 16, top = y + 16;
    if (left + r.width > window.innerWidth - 8) left = x - r.width - 16;
    if (top + r.height > window.innerHeight - 8) top = Math.max(8, window.innerHeight - r.height - 8);
    tip.style.left = `${left + window.scrollX}px`; tip.style.top = `${top + window.scrollY}px`;
  }
  function hideTip() { tip.hidden = true; }

  // ---- Vista del mapa ----
  function drawMapa() {
    const ind = indOf(st.ind);
    const vals = data.entidades.map((e) => e.ind[ind.clave]?.valor ?? null);
    const cuts = quintiles(vals);

    const selector = h("div", { class: "pe-selector", role: "radiogroup", "aria-label": "Indicador para colorear el mapa" },
      ...activos.map((i) => h("button", { type: "button", role: "radio", class: "pe-chip", "aria-checked": String(i.clave === st.ind), onclick: () => { st.ind = i.clave; draw(); } }, i.nombre)),
      pendientes.length ? h("span", { class: "pe-pend" }, `Por conectar: ${pendientes.map((i) => i.nombre).join(" · ")}`) : null);

    const svg = s("svg", { viewBox: geo.viewBox, class: "pe-map", role: "group", "aria-label": `Mapa de México coloreado por ${ind.nombre.toLowerCase()}` });
    const touch = window.matchMedia("(hover: none)").matches;
    data.entidades.forEach((e) => {
      const d = e.ind[ind.clave];
      const p = s("path", { d: geo.estados[e.svg], fill: colorFor(ind, d?.valor, cuts), class: "pe-state", tabindex: "0", role: "button",
        "aria-label": `${e.nombre}: ${ind.nombre} ${fmtVal(ind, d?.valor)}${d?.lugar ? `, lugar ${d.lugar}` : ""}. Abrir ficha.` });
      p.addEventListener("mousemove", (ev) => { if (!touch) showTip(e, ev.clientX, ev.clientY); });
      p.addEventListener("mouseleave", hideTip);
      p.addEventListener("focus", () => { const b = p.getBoundingClientRect(); showTip(e, b.right, b.top); });
      p.addEventListener("blur", hideTip);
      p.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); openFicha(e.clave); } });
      p.addEventListener("click", () => { if (touch) { sheet(e); } else openFicha(e.clave); });
      svg.append(p);
    });

    // Leyenda
    let legend;
    if (ind.escala === "divergente") {
      const labels = ["< −4", "−4 a −2", "−2 a −0.5", "±0.5", "0.5 a 2", "2 a 4", "> 4"];
      legend = h("div", { class: "pe-legend" }, h("span", { class: "pe-leg-t" }, `${ind.medida} (%)`),
        h("div", { class: "pe-leg-row" }, ...PAL.div.map((c, i) => h("span", { class: "pe-leg-i" }, h("i", { style: `background:${c}` }), labels[i]))));
    } else {
      const f = (v) => ind.formato === "mdp" ? milesMdp(v) + " mil" : nf(0).format(v);
      const precision = ind.clave === "INPC" ? 2 : 1;
      const pctEdge = v => nf(precision).format(v) + " %";
      const edges = [Math.min(...vals.filter((v) => v != null)), ...cuts];
      const swatches = cuts.length ? PAL.seq.map((color, i) => {
        const lower = i > 0 ? cuts[i - 1] : null;
        const upper = cuts[i];
        let label;
        if (ind.formato === "pct") {
          if (lower === upper || (i === 0 && edges[0] === upper)) return null;
          if (lower == null) label = `< ${pctEdge(upper)}`;
          else if (upper == null) label = `≥ ${pctEdge(lower)}`;
          else label = `${nf(precision).format(lower)} a < ${pctEdge(upper)}`;
        } else {
          label = upper == null ? `≥ ${f(lower)}` : `${f(edges[i])}–${f(upper)}`;
        }
        return h("span", { class: "pe-leg-i" }, h("i", { style: `background:${color}` }), label);
      }) : [];
      legend = h("div", { class: "pe-legend" }, h("span", { class: "pe-leg-t" }, `${ind.medida} · quintiles`),
        h("div", { class: "pe-leg-row" }, ...swatches));
    }

    // Tabla de 32
    const ranked = ind.lugar_por !== "no_aplica";
    const rows = data.entidades.map((e) => ({ e, d: e.ind[ind.clave] || {} }));
    if (ranked) rows.sort((a,b) => {
      const x=a.d.lugar, y=b.d.lugar;
      if (x == null || y == null) return Number(x == null) - Number(y == null);
      return st.descending ? y-x : x-y;
    });
    const nac = data.nacional?.[ind.clave];
    const hasShare = rows.some(({ d }) => d.part != null);
    const table = h("table", { class: "pe-table" },
      h("caption", {}, `${ind.nombre} · ${displayPeriod(ind)}`),
      h("thead", {}, h("tr", {},
        ranked ? h("th", { scope: "col", "aria-sort": st.descending ? "descending" : "ascending" },
          h("button", { type: "button", class: "pe-sort", onclick: () => {
            st.descending = !st.descending;
            draw();
            root.querySelector(".pe-sort")?.focus({preventScroll:true});
          }, "aria-label": st.descending ? "Lugar descendente, ordenar de menor a mayor" : "Lugar ascendente, ordenar de mayor a menor" },
          st.descending ? "Lugar ↓" : "Lugar ↑")) : null,
        h("th", { scope: "col" }, "Entidad"),
        h("th", { scope: "col", class: "num" }, labelValue(ind)),
        hasShare ? h("th", { scope: "col", class: "num" }, "% nal.") : null)),
      h("tbody", {}, ...rows.map(({ e, d }) => h("tr", { tabindex: "0", onclick: () => openFicha(e.clave), onkeydown: (ev) => { if (ev.key === "Enter") openFicha(e.clave); } },
        ranked ? h("td", { class: "num" }, ord(d.lugar)) : null, h("td", {}, e.nombre),
        h("td", { class: "num" }, fmtCelda(ind, d.valor)),
        hasShare ? h("td", { class: "num" }, d.part == null ? "—" : shareText(ind.clave, d.part)) : null))),
      nac ? h("tfoot", {}, h("tr", {}, ranked ? h("td", {}) : null, h("td", {}, "Nacional"), h("td", { class: "num" }, fmtCelda(ind, nac.valor)), hasShare ? h("td", { class: "num" }, "100.0") : null)) : null);

    const ranking = !ranked ? ind.aviso : ind.clave === "ENOE"
      ? "La primera posición corresponde a la mayor desocupación."
      : `Lugar por ${ind.lugar_por}.`;
    const src = h("p", { class: "pe-src" }, `Fuente: ${ind.fuente}. ${ind.medida}, ${displayPeriod(ind)}. ${ranking} ${geo.fuente}.`);
    const imssNote = ind.clave === "IMSS"
      ? h("p", { class: "pe-src" }, `Último cuadro disponible del IMSS: ${displayPeriod(ind)}.`)
      : null;
    body.replaceChildren(selector, h("button", { type: "button", class: "pe-btn ghost pe-cmp-open", onclick: () => abrirComparador([]) }, "Comparar estados"), h("div", { class: "pe-grid" },
      h("div", { class: "pe-mapwrap" }, svg, legend, src),
      h("div", { class: "pe-tablewrap" }, table, imssNote)));
  }

  // Hoja inferior para pantallas táctiles.
  function sheet(e) {
    const close = () => sh.remove();
    const sh = h("div", { class: "pe-sheet", role: "dialog", "aria-label": e.nombre },
      ...tipContent(e).slice(0, -1),
      h("div", { class: "pe-sheet-btns" }, h("button", { type: "button", class: "pe-btn", onclick: () => { close(); openFicha(e.clave); } }, "Ver ficha"), h("button", { type: "button", class: "pe-btn ghost", onclick: close }, "Cerrar")));
    document.querySelectorAll(".pe-sheet").forEach((n) => n.remove());
    document.body.append(sh);
  }

  // ---- Ficha del estado ----
  function drawFicha(clave) {
    const e = byClave[clave];
    if (!e) { st.abierta = null; return drawMapa(); }
    const pib = e.ind.PIB, idx = data.entidades.findIndex((x) => x.clave === clave);
    const pibInd = indOf("PIB");
    const nav = (k) => data.entidades[(idx + k + 32) % 32];
    const top = h("div", { class: "pe-f-top" },
      h("button", { type: "button", class: "pe-back", onclick: closeFicha }, "← Mapa de los 32 estados"),
      h("button", { type: "button", class: "pe-btn ghost", onclick: () => abrirComparador([clave]) }, "Comparar con otros estados"),
      h("div", { class: "pe-f-nav" },
        h("button", { type: "button", class: "pe-back", onclick: () => openFicha(nav(-1).clave), "aria-label": `Anterior: ${nav(-1).nombre}` }, `‹ ${nav(-1).nombre}`),
        h("button", { type: "button", class: "pe-back", onclick: () => openFicha(nav(1).clave), "aria-label": `Siguiente: ${nav(1).nombre}` }, `${nav(1).nombre} ›`)));
    const title = h("div", { class: "pe-f-head" },
      h("h3", { class: "pe-f-name" }, e.nombre),
      h("p", { class: "pe-f-sub" }, pib ? `${ord(pib.lugar)} economía del país · ${fmt.pctPlain(pib.part)} del PIB nacional (${pibInd?.periodo || "2024"})` : "",
        e.nombre_oficial !== e.nombre ? ` · ${e.nombre_oficial}` : ""));

    const trs = data.indicadores.map((ind) => {
      const d = e.ind[ind.clave];
      if (ind.estatus === "pendiente" || !d) return h("tr", { class: "pend" }, h("th", { scope: "row" }, ind.nombre, h("span", { class: "per" }, ind.fuente)), h("td", { colspan: "3" }, "Por conectar (N-039)"));
      return h("tr", {},
        h("th", { scope: "row" }, ind.nombre, h("span", { class: "per" }, `${displayPeriod(ind)} · ${ind.medida}`)),
        h("td", { class: "num strong" }, fmtVal(ind, d.valor)),
        h("td", {}, detalle(ind, d, data.nacional?.[ind.clave])),
        h("td", { class: "num" }, ord(d.lugar)));
    });
    const main = h("table", { class: "pe-ftable" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Indicador y periodo"), h("th", { scope: "col", class: "num" }, "Último dato"), h("th", { scope: "col" }, "Variación o participación"), h("th", { scope: "col", class: "num" }, "Lugar"))),
      h("tbody", {}, ...trs));

    const shape = s("svg",{class:"se-shape","aria-hidden":"true"});
    const path = s("path",{d:geo.estados[e.svg],fill:"#1e5b4f"});
    shape.append(path);
    title.prepend(shape);
    const jobs = e.ind.IMSS, sales = e.ind.ETEF;
    if (Number.isFinite(jobs?.valor)) title.append(h("p", {class:"pe-f-sub"},
      `${displayPeriod(indOf("IMSS"))} · ${nf(0).format(jobs.valor)} puestos registrados en el IMSS` +
      (Number.isFinite(jobs.var) ? ` (${conSigno(jobs.var)} % anual)` : "")));
    if (Number.isFinite(sales?.part)) title.append(h("p",{class:"pe-f-sub"},
      `${displayPeriod(indOf("ETEF"))} · ${shareText("ETEF", sales.part)} % de las exportaciones estatales del país`));
    const blocks = [top, title];
    const products = data.descargas?.[clave];
    if (products?.pdf || products?.xlsx || products?.png) {
      blocks.push(h("div", { class: "pe-f-nav pe-downloads" },
        products.pdf ? h("a", { class: "pe-btn", href: products.pdf, download: true }, "Descargar PDF") : null,
        products.xlsx ? h("a", { class: "pe-btn ghost", href: products.xlsx, download: true }, "Descargar Excel") : null,
        products.png ? h("a", { class: "pe-btn ghost", href: products.png, download: true }, "Tarjeta estatal (PNG)") : null));
    }
    blocks.push(main, h("p", { class: "pe-src" },
      "Lugar entre 32 entidades, de mayor a menor. En desocupación, el primer lugar corresponde a la tasa más alta."));
    const informal = e.ind.MEITEF;
    if (informal) {
      const meta = indOf("MEITEF"), mx = data.nacional.MEITEF;
      const cuota = (v, indice = 3) => v[indice] == null ? "—" : v[0] ? nf(1).format(100 * v[indice] / v[0]) + " %" : "sin base";
      const { contratos, pesos } = informal.contratos;
      const tabla = (titulos, filas) => h("div", { class:"pe-tablewrap", tabindex:"0", role:"region", "aria-label":titulos.join(", ") }, h("table", { class:"pe-table" },
        h("thead", {}, h("tr", {}, ...titulos.map(t => h("th", { scope:"col" }, t)))),
        h("tbody", {}, ...filas.map(celdas => h("tr", {}, ...celdas.map(c => h("td", {}, c)))))));
      const comparacion = new Map(mx.serie);
      blocks.push(h("h4", {class:"pe-f-h4"}, "Economía informal"),
        h("p", {}, `${meta.periodo} · La variación real anual del VAB informal fue de ${fmt.pctPlain(informal.valor)} en ${e.nombre} y de ${fmt.pctPlain(mx.valor)} en México. La entidad tuvo ${nf(0).format(informal.puestos)} puestos remunerados informales. La TIL1 de la ENOE mide la proporción de personas ocupadas en la informalidad.`),
        h("details", {}, h("summary", {}, "Comparar los últimos 20 trimestres"),
          tabla(["Periodo", e.nombre + " · variación anual", "México · variación anual"],
            informal.serie.map(([p,v]) => [p,fmt.pctPlain(v),fmt.pctPlain(comparacion.get(p))]))),
        h("details", {}, h("summary", {}, "Ver los 18 sectores SCIAN"),
          tabla(["Sector SCIAN", "VAB informal · mdp anualizados de 2018", "Puestos remunerados informales"],
            informal.sectores.map(([k,n,v,pt]) => [k+" · "+n, v == null ? "—" : nf(1).format(v),fmt.num(pt)]))),
        h("p", {class:"pe-src"}, h("a", {href:meta.url_fuente}, "INEGI · MEITEF"), meta.preliminar ? " · Cifras preliminares." : ""),
        h("h4", {class:"pe-f-h4"}, "Contrataciones del gobierno estatal"),
        h("p", {}, `Ejercicio ${meta.ejercicio_contratos} · ${fmt.num(contratos[0])} contratos por ${pesos[0] == null ? "monto no disponible" : nf(1).format(pesos[0]/1e6) + " millones de pesos"}.`),
        h("details", {}, h("summary", {}, "Ver contratos por procedimiento"),
          tabla(["Procedimiento", "Contratos", "% de contratos", "Monto · millones de pesos", "% del monto"],
            ["Total", "Adjudicación directa", "Invitación", "Licitación pública", "Otro"].map((nombre,j) =>
              [nombre,fmt.num(contratos[j]),cuota(contratos,j),pesos[j] == null ? "—" : nf(1).format(pesos[j]/1e6),cuota(pesos,j)]))),
        h("p", {class:"pe-src"}, h("a", {href:meta.url_contratos}, "INEGI · Censo Nacional de Gobiernos Estatales"), " · Pesos corrientes. Cada porcentaje se calcula con el total de su columna. El guion indica que el dato no está disponible."));
    }

    blocks.push(...bloqueProgramas(h, clave));

    const rates = e.ind.ENOE?.tasas;
    if (rates) blocks.push(h("h4", { class: "pe-f-h4" }, `Mercado laboral · ${indOf("ENOE").periodo}`),
      h("table", { class: "pe-ftable" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Tasa ENOE"),
          h("th", { scope: "col", class: "num" }, e.nombre), h("th", { scope: "col", class: "num" }, "México"))),
        h("tbody", {}, ...Object.entries(rates).filter(([name]) => name !== "Desocupación")
          .map(([name, values]) => h("tr", {}, h("th", { scope: "row" }, name),
            ...values.map((value) => h("td", { class: "num" }, fmt.pctPlain(value))))))));
    const serie = e.ind.ETEF?.serie;
    if (serie?.length) blocks.push(h("h4", { class: "pe-f-h4" }, "Exportaciones trimestrales · millones de dólares"), barChart(serie),
      h("p", { class: "pe-src" }, ["Fuente: INEGI, Exportaciones Trimestrales por Entidad Federativa (ETEF).",
        indOf("ETEF")?.aviso].filter(Boolean).join(" ")));
    body.replaceChildren(...blocks);
    const b = path.getBBox();
    shape.setAttribute("viewBox", [b.x-2,b.y-2,b.width+4,b.height+4].join(" "));
  }

  // Barras de exportaciones con su tarjeta al pasar el cursor.
  function barChart(serie) {
    const W = 640, H = 214, pad = { l: 8, r: 8, t: 30, b: 32 };
    const max = Math.max(...serie.map((x) => x[1])) || 1;
    const bw = (W - pad.l - pad.r) / serie.length;
    const labels = serie.map(([per, v]) => `${per}: ${nf(1).format(v)} mdd`);
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "pe-bars", role: "img",
      "aria-label": "Exportaciones trimestrales. " + labels.join(". ") });
    svg.append(s("line", { x1: pad.l, x2: W - pad.r, y1: H - pad.b, y2: H - pad.b, stroke: PAL.line }));
    serie.forEach(([per, v], i) => {
      const bh = (v / max) * (H - pad.t - pad.b), x = pad.l + i * bw + 3, y = H - pad.b - bh, last = i === serie.length - 1;
      const r = s("rect", { x, y, width: bw - 6, height: bh, rx: 3, fill: last ? PAL.cafe : "#7FA394" });
      const t = s("title", {}); t.textContent = labels[i]; r.append(t);
      svg.append(r);
      const lab = s("text", { x: x + (bw - 6) / 2, y: H - 8, "text-anchor": "middle", class: "pe-bar-x" }); lab.textContent = per.replace("-20", "-"); svg.append(lab);
      if (last || i === 0) { const vl = s("text", { x: x + (bw - 6) / 2, y: y - 6, "text-anchor": "middle", class: "pe-bar-v" }); vl.textContent = nf(1).format(v); svg.append(vl); }
    });
    return svg;
  }

  function abrirComparador(claves, push = true) {
    st.abierta = null;
    st.comparar = claves.slice(0, MAX_COMPARAR);
    if (push && opts.onRoute) opts.onRoute(st.comparar.length ? rutaComparar(st.comparar) : "cmp");
    draw();
    window.scrollTo?.({ top: root.offsetTop - 12, behavior: "smooth" });
  }
  function cambiarComparar(claves, i) {
    st.comparar = claves;
    if (opts.onRoute) opts.onRoute(claves.length ? rutaComparar(claves) : "cmp");
    draw();
    body.querySelectorAll(".pe-cmp-pick select")[i]?.focus({preventScroll:true});
  }

  function drawComparador() {
    const sel = st.comparar;
    const ordenadas = [...data.entidades].sort((a, b) => a.nombre.localeCompare(b.nombre, "es"));
    const picker = (actual, i) => h("label", { class: "pe-cmp-pick" },
      h("span", { class: "pe-sr" }, `Estado ${i + 1}`),
      h("select", { "aria-label": `Estado ${i + 1}`, onchange: (ev) => {
        const v = ev.target.value, nuevo = [...sel];
        if (!v) nuevo.splice(i, 1); else if (i < nuevo.length) nuevo[i] = v; else nuevo.push(v);
        cambiarComparar([...new Set(nuevo)], i);
      } },
        h("option", { value: "" }, i < sel.length ? "— Quitar —" : "Agregar estado…"),
        ...ordenadas.map((e) => h("option", { value: e.clave, selected: e.clave === actual ? true : null, disabled: sel.includes(e.clave) && e.clave !== actual ? true : null }, e.nombre))));
    const pickers = h("div", { class: "pe-cmp-picks" }, ...sel.map((c, i) => picker(c, i)), sel.length < MAX_COMPARAR ? picker(null, sel.length) : null);
    const head = h("div", { class: "pe-f-top" },
      h("button", { type: "button", class: "pe-back", onclick: () => { st.comparar = null; if (opts.onRoute) opts.onRoute(null); draw(); } }, "← Mapa de los 32 estados"));
    const blocks = [head, h("h3", { class: "pe-cmp-title" }, "Comparar estados"),
      h("p", { class: "pe-caption" }, `Elige de 2 a ${MAX_COMPARAR} entidades. Último dato publicado de cada fuente; el enlace de esta página conserva la selección.`), pickers];
    if (sel.length < 2) {
      blocks.push(h("p", { class: "pe-src" }, sel.length ? "Agrega otra entidad para comparar y descargar en Excel." : "Elige al menos dos estados para ver la comparación."));
      body.replaceChildren(...blocks);
      return;
    }
    const ents = sel.map((c) => byClave[c]);
    const filas = filasComparador(data, sel);
    const celda = (c) => h("td", {},
      h("div", { class: "pe-cmp-v" }, String(c.texto).replace(/^-/, "−")),
      c.barra != null ? h("div", { class: "pe-cmp-bar", "aria-hidden": "true" }, h("i", { style: `width:${(c.barra * 100).toFixed(1)}%` })) : null,
      ...c.detalle.map((t) => h("div", { class: "pe-cmp-d" }, t)),
      c.lugar ? h("div", { class: "pe-cmp-l" }, `${c.lugar}.º de 32`) : null);
    const tabla = h("div", { class: "pe-tablewrap pe-cmp-wrap", tabindex: "0", role: "region", "aria-label": "Comparación entre estados" },
      h("table", { class: "pe-table pe-cmp" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Indicador"),
          ...ents.map((e) => h("th", { scope: "col" }, h("button", { type: "button", class: "pe-cmp-link", onclick: () => openFicha(e.clave) }, e.nombre))),
          h("th", { scope: "col", class: "pe-cmp-mx" }, "México"))),
        h("tbody", {}, ...filas.map((f) => h("tr", {},
          h("th", { scope: "row" }, h("b", {}, f.nombre), h("div", { class: "pe-cmp-d" }, f.periodo), f.lugarPor ? h("div", { class: "pe-cmp-d" }, f.lugarPor) : null),
          ...f.celdas.map(celda),
          h("td", { class: "pe-cmp-mx" }, h("div", { class: "pe-cmp-v" }, String(f.nacional.texto).replace(/^-/, "−")), ...f.nacional.detalle.map((t) => h("div", { class: "pe-cmp-d" }, t))))))));
    blocks.push(botonExcel(h, "pe-btn ghost", () => excelEstados(data, sel, filas)));
    const measures = filas.flatMap(f => {
      const options = [];
      if (ents.some(e=>Number.isFinite(e.ind[f.clave]?.part)))
        options.push([f.clave+":part", f.nombre+" · participación"]);
      if (f.celdas.some(c=>c.lugar)) options.push([f.clave+":lugar", f.nombre+" · lugar"]);
      return options;
    });
    if (measures.length) blocks.push(plot(h,ents.map(e=>e.nombre),identity(sel),measures,key=>{
      const [k,field] = key.split(":");
      return {bar:true, periods:[displayPeriod(indOf(k))],
        formatValue:k === "ETEF" && field === "part" ? v => shareText(k, v) : undefined,
        unit:field === "part" ? "% del total nacional" : "Lugar entre 32 entidades",
        note:field === "part" ? indOf(k).nombre : k === "ENOE" ? "1.º = mayor desocupación" : "1.º = valor más alto",
        rows:ents.map(e=>[e.ind[k]?.[field]])};
    }));
    blocks.push(tabla,
      h("p", { class: "pe-src" }, "Lugar entre 32 entidades, de mayor a menor (en desocupación, el 1.º es la tasa más alta). Las barras comparan solo los montos de los estados elegidos. Variaciones anuales del último periodo de cada fuente. IED: cifras originalmente publicadas, acumuladas desde enero."),
      h("p", { class: "pe-src" }, `Fuentes: ${fuentesDe(activos)}.`));

    body.replaceChildren(...blocks);
  }

  function draw() { hideTip(); if (st.abierta) drawFicha(st.abierta); else if (st.comparar) drawComparador(); else drawMapa(); }
  draw();
  return { open: (c) => { st.comparar = null; openFicha(c, false); }, close: () => { st.abierta = null; st.comparar = null; draw(); },
    compare: (route) => abrirComparador(clavesComparar(route, data.entidades) || [], false) };
}
