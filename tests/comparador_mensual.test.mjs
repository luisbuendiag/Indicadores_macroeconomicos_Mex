import assert from "node:assert/strict";
import test from "node:test";
import { buildMonthlyComparison, comparisonChartOptions, renderMonthlyComparison } from "../assets/js/comparador-mensual.mjs";

const fixture = (pairs) => ({
  frecuencia: "Mensual",
  columns: [{ index: 0, fmt: "idx", label: "Índice" }, { index: 1, fmt: "pct-frac", label: "Var. mensual desest. (%)" }],
  observations: pairs.map(([period, count]) => ({ period, values: [100, count] })),
});
const example = () => ({
  IGAE: fixture([["2026-04", .005], ["Ene 26 P", 0], ["Feb 26", null], ["May 26", .012]]),
  IMAI: fixture([["Jun 26", .006], ["Abr 26", 0], ["ene. 2026", .02], ["Dic 25", .011], ["Feb 26", .01], ["May 26", -.007]]),
});

test("INST-045 · alinea por mes, conserva ceros y huecos y recorta a cobertura común", () => {
  const original = example();
  const copy = structuredClone(original);
  const { rows, series } = buildMonthlyComparison(original);
  assert.deepEqual(rows.map((r) => [r.month, ...r.values]), [
    ["Ene 2026", 0, .02], ["Feb 2026", null, .01], ["Mar 2026", null, null],
    ["Abr 2026", .005, 0], ["May 2026", .012, -.007],
  ]);
  assert.deepEqual(series.map((s) => s.key), ["IGAE", "IMAI"]);
  // Series ajustadas pueden venir de la serie oficial o de una edición del boletín.
  assert.equal(series[0].source, "INEGI · boletines y series oficiales del IGAE");
  assert.deepEqual(original, copy);
});

test("INST-045 · rechaza combinaciones no autorizadas y cambios de unidad, medida, frecuencia o ajuste", () => {
  assert.match(buildMonthlyComparison(example(), ["IGAE", "IOAE"]).error, /Solo se pueden comparar/);
  assert.match(buildMonthlyComparison(example(), ["IGAE", "IGAE"]).error, /Solo se pueden comparar/);
  assert.match(buildMonthlyComparison(example(), ["IGAE", "toString"]).error, /Solo se pueden comparar/);
  for (const incompatible of [
    { frecuencia: "Trimestral" }, { columns: [{ index: 1, fmt: "pct", label: "Var. mensual desest. (%)" }] },
    { columns: [{ index: 1, fmt: "pct-frac", label: "Var. mensual original (%)" }] },
    { columns: [{ index: 1, fmt: "pct-frac", label: "Var. anual desest. (%)" }] },
  ]) {
    const input = example();
    Object.assign(input.IMAI, incompatible);
    assert.match(buildMonthlyComparison(input).error, /Solo se pueden comparar/);
  }
});

test("INST-045 · faltantes, ventanas sin coincidencia y etiquetas de días no simulan meses", () => {
  assert.match(buildMonthlyComparison({}).error, /No hay meses/);
  assert.match(buildMonthlyComparison({
    IGAE: fixture([["Ene 26", .05]]), IMAI: fixture([["2026-01-05", .03], ["1T-26", .01], ["Ene 27", .023]]),
  }).error, /No hay meses/);
});

test("INST-045 · duplicados conflictivos se convierten en huecos sin depender del orden", () => {
  for (const values of [[.1, .2, .1], [.2, .1, .2]]) {
    const input = example();
    input.IGAE.observations.push(...values.map(v => ({period:"Abr 26", values:[100, v]})));
    assert.deepEqual(buildMonthlyComparison(input).rows.find((row) => row.month === "Abr 2026").values, [null, 0]);
  }
});

test("INST-045 · limita la ventana a sesenta meses y maneja fechas antiguas correctamente", () => {
  const d = [["Dic 93", .013], ["Ene 21", .01], ["Ene 26", .02], ["Feb 26", .01]];
  const result = buildMonthlyComparison({ IGAE: fixture(d), IMAI: fixture(d) });
  assert.equal(result.rows.length, 60);
  assert.equal(result.rows[0].month, "Mar 2021");
  const historic = [["Dic 99", .013], ["Ene 00", .01]];
  assert.deepEqual(buildMonthlyComparison({ IGAE: fixture(historic), IMAI: fixture(historic) }).rows.map(r=>r.month), ["Dic 1999", "Ene 2000"]);
});

test("INST-045 · gráfica convierte fracciones exactamente una vez, conserva nulos y se distinguen las líneas", () => {
  const opts = comparisonChartOptions(buildMonthlyComparison(example()));
  assert.deepEqual(opts.xAxis.data, ["Ene 26", "Feb 26", "Mar 26", "Abr 26", "May 26"]);
  assert.equal(opts.series[0].data[3], .5);
  assert.equal(opts.series[1].data[3], 0);
  assert.equal(opts.series[0].data[1], null);
  assert.ok(Math.abs(opts.series[1].data.at(-1) + .7) < 1e-12);
  assert.equal(opts.series[0].connectNulls, false);
  assert.equal(opts.series[1].lineStyle.type, "dashed");
  assert.deepEqual(opts.series.map(s=>[s.lineStyle.color,s.itemStyle.color]), [["#10312B","#10312B"],["#9B2247","#9B2247"]]);
  const formatted = (x) => x.replace(/[\s\u00a0\u202f]/g,"");
  assert.equal(formatted(opts.tooltip.valueFormatter(-1.41)), "-1.4%");
  assert.equal(formatted(opts.tooltip.valueFormatter(0)), "0.0%");
  assert.equal(formatted(opts.yAxis.axisLabel.formatter(2)), "2.0%");
  assert.equal(opts.tooltip.valueFormatter(null), "Sin dato");
});

test("INST-045 · monta la gráfica al abrir, libera recursos al cerrar y ofrece tabla sin ECharts", () => {
  const el = (tag, attrs, ...children) => ({
    tag, attrs, children, listeners: {}, append(...xs) { this.children.push(...xs); },
    addEventListener(name, handler) { this.listeners[name] = handler; },
  });
  const charts = { mounted: 0, disposed: 0, init(target) {
    assert.equal(target.attrs.id, "chart-comparador-indicadores");
    ++this.mounted;
    return { setOption: (option) => assert.equal(option.series.length, 2), dispose: () => ++this.disposed };
  } };
  const view = renderMonthlyComparison(el, example(), charts);
  assert.equal(charts.mounted, 0);
  view.open = true;
  view.listeners.toggle();
  assert.equal(charts.mounted, 1);
  view.open = false;
  view.listeners.toggle();
  assert.equal(charts.disposed, 1);
  view.open = true;
  view.listeners.toggle();
  assert.equal(charts.mounted, 2);
  for (const unavailable of [null, undefined]) {
    const fallback = renderMonthlyComparison(el, example(), unavailable);
    assert.deepEqual(fallback.children.map((child) => child?.tag), ["summary", "p", "ul", "details"]);
    assert.equal(fallback.children.at(-1).attrs.open, "");
    const table=fallback.children.at(-1).children[1].children[0];
    const tableCells=table.children.at(-1).children.flatMap(tr=>tr.children.slice(1).map(td=>td.children[0]));
    assert.ok(tableCells.some(v=>v.replace(/[\s\u00a0\u202f]/g,"")==="0.0%"));
    assert.ok(tableCells.includes("Sin dato"));
  }
  assert.match(renderMonthlyComparison(el, {}, null).children.at(-1).children[0], /No hay meses/);
});
