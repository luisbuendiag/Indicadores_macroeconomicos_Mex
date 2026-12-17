// INST-045 · comparar únicamente cambios mensuales ajustados de la misma edición.
const SCHEMA = Object.freeze({
  IGAE: { column: 1, name: "Indicador Global de la Actividad Económica", source: "INEGI · boletines y series oficiales del IGAE", url: "https://www.inegi.org.mx/temas/igae/", color: "#10312B" },
  IMAI: { column: 1, name: "Indicador Mensual de la Actividad Industrial", source: "INEGI · series y boletines del IMAI", url: "https://www.inegi.org.mx/temas/imai/", color: "#9B2247" },
});
const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const incompatibility = "Solo se pueden comparar las variaciones mensuales desestacionalizadas de IGAE e IMAI (en %).";
const unavailable = "No hay meses con datos comparables de ambos indicadores en esta edición.";
const label = /^var\.\s+mensual\s+desest\.\s+\(%\)$/i;

function monthIndex(period) {
  const s = String(period ?? "").trim();
  const iso = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(s);
  if (iso) return +iso[1] * 12 + +iso[2] - 1;
  const m = /^([a-z]{3})\.?\s+(\d{2}|\d{4})(?:\s+[PR])?$/i.exec(s);
  if (!m) return null;
  const month = MONTHS.indexOf(m[1].toLowerCase());
  if (month === -1) return null;
  const year = m[2].length === 4 ? +m[2] : +m[2] + (+m[2] > 70 ? 1900 : 2000);
  return year * 12 + month;
}

function periodLabel(index) {
  const abbr = MONTHS[index % 12];
  return `${abbr[0].toUpperCase()}${abbr.slice(1)} ${Math.floor(index / 12)}`;
}

function seriesByMonth(ind, k) {
  const { column } = SCHEMA[k];
  const spec = ind?.columns?.find((item) => item?.index === column);
  if (!ind || ind.frecuencia !== "Mensual" || spec?.fmt !== "pct-frac" || !label.test(spec.label ?? "")) return null;
  const out = new Map();
  for (const row of ind.observations ?? []) {
    const key = monthIndex(row?.period);
    const value = row?.values?.[column];
    if (key == null || !Number.isFinite(value)) continue;
    // Conflicting observations cannot be selected by insertion/order.
    out.set(key, out.has(key) && out.get(key) !== value ? null : value);
  }
  return out;
}

export function buildMonthlyComparison(indicators, pair = ["IGAE", "IMAI"]) {
  if (!Array.isArray(pair) || pair.length !== 2 || new Set(pair).size !== 2 ||
      !pair.every((key) => Object.hasOwn(SCHEMA, key))) return { error: incompatibility };
  if (!pair.every((key) => indicators?.[key])) return { error: unavailable };
  const maps = pair.map((key) => seriesByMonth(indicators[key], key));
  if (maps.includes(null)) return { error: incompatibility };
  const covers = maps.map((m) => Array.from(m).filter(([, v]) => v !== null).map(([k]) => k));
  if (covers.some((xs) => !xs.length)) return { error: unavailable };
  const end = Math.min(...covers.map((xs) => Math.max(...xs)));
  const start = Math.max(end - 59, ...covers.map((xs) => Math.min(...xs)));
  if (start > end) return { error: unavailable };
  const rows = Array.from({ length: end - start + 1 }, (_, idx) => {
    const i = start + idx;
    return { month: periodLabel(i), values: maps.map((m) => m.get(i) ?? null) };
  });
  if (!rows.some((row) => row.values.every((v) => v !== null))) return { error: unavailable };
  return { rows, series: pair.map((key) => ({ key, ...SCHEMA[key] })) };
}

const fmtPercent = new Intl.NumberFormat("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1, style: "percent" });
const pct = (v) => v === null ? "Sin dato" : fmtPercent.format(v);

export function comparisonChartOptions(model) {
  return {
    animation: false, textStyle: { fontFamily: "Noto Sans, sans-serif" },
    aria: { enabled: true },
    grid: { left: 8, right: 18, top: 32, bottom: 36, containLabel: true },
    legend: { data: model.series.map((s) => s.key) },
    tooltip: { trigger: "axis", valueFormatter: (v) => Number.isFinite(v) ? pct(v / 100) : "Sin dato" },
    // F-014 reconoce meses «Nov 24» en ejes categóricos. Tabla y rango conservan cuatro dígitos.
    xAxis: { type: "category", boundaryGap: false, data: model.rows.map((row) => row.month.replace(/ (\d{2})(\d{2})$/, " $2")) },
    yAxis: { type: "value", axisLabel: { formatter: (v) => Number.isFinite(v) ? pct(v / 100) : "" } },
    series: model.series.map((s, index) => ({
      name: s.key, type: "line", smooth: false, showSymbol: true, symbolSize: 5, connectNulls: false,
      itemStyle: { color: s.color }, lineStyle: { color: s.color, type: index ? "dashed" : "solid" },
      data: model.rows.map((r) => r.values[index] === null ? null : r.values[index] * 100),
    })),
  };
}

const comparisonCleanup = new WeakMap();

export function disposeMonthlyComparison(panel) {
  comparisonCleanup.get(panel)?.();
  comparisonCleanup.delete(panel);
}

export function renderMonthlyComparison(el, indicators, charts = globalThis.echarts) {
  const root = el("details", { class: "rg-panel", id: "comparador-indicadores" },
    el("summary", {}, el("strong", {}, "Comparar IGAE e IMAI")));
  const model = buildMonthlyComparison(indicators);
  if (model.error) {
    root.append(el("p", { class: "rg-caption", role: "status" }, model.error));
    return root;
  }
  const { rows, series } = model;
  const description = el("p", { class: "rg-caption", id: "comparador-descripcion" },
    `Variación mensual (%), cifras desestacionalizadas · ${rows[0].month} a ${rows.at(-1).month}. Los meses sin cifra no se interpolan.`);
  const graph = el("div", { id: "chart-comparador-indicadores", role: "img", "aria-label": "Gráfica de variaciones mensuales de IGAE e IMAI", "aria-describedby": "comparador-descripcion", style: "width:100%;height:300px" });
  const table = el("table", { class: "rg-heat", style: "min-width:0" },
    el("caption", {}, "Variación frente al mes previo, cifras desestacionalizadas"),
    el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Mes"), ...series.map((s) => el("th", { scope: "col" }, s.key)))),
    el("tbody", {}, ...rows.map((row) => el("tr", {}, el("th", { scope: "row" }, row.month), ...row.values.map((v) => el("td", {}, pct(v)))))));
  root.append(description);
  const lazy = !charts && globalThis.loadInstitutionalCharts;
  if (charts || lazy) root.append(graph);
  root.append(el("ul", { class: "rg-caption" }, ...series.map((s) => el("li", {}, `${s.key}: ${s.name}. `, el("a", { href: s.url }, s.source)))),
    el("details", { id: "comparador-indicadores-valores", open: charts ? null : "" }, el("summary", {}, "Ver valores por mes"),
      el("div", { class: "rg-heat-wrap", style:"max-height:340px;overflow:auto", tabindex: 0, role: "region", "aria-label": "Tabla comparativa desplazable" }, table)));
  if (charts || lazy) {
    let chart;
    let resize;
    let retirado = false;
    const limpiar = () => {
      resize?.disconnect();
      resize = undefined;
      chart?.dispose();
      chart = undefined;
    };
    comparisonCleanup.set(root, () => {
      retirado = true;
      limpiar();
    });
    const dibujar = () => {
      if (retirado || !root.open || (graph.isConnected === true && !graph.clientWidth)) return;
      if (chart) { chart.resize(); return; }
      if (!charts) {
        lazy().then(api => {
          if (!api) { graph.hidden = true; return; }
          charts = api;
          dibujar();
        });
        return;
      }
      chart = charts.init(graph, null, { renderer: "canvas" });
      chart.setOption(comparisonChartOptions(model));
    };
    root.addEventListener("toggle", () => {
      if (retirado) return;
      if (!root.open) { limpiar(); return; }
      if (!resize && typeof ResizeObserver === "function") {
        resize = new ResizeObserver(dibujar);
        resize.observe(graph);
      }
      dibujar();
    });
  }
  return root;
}

