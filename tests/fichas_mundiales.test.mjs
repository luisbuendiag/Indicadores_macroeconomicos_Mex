import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { createHash } from "node:crypto";
import { anuales, buscar, mdd, resumir } from "../assets/js/fichas-mundiales.mjs";

const directory = new URL("../downloads/mundial/", import.meta.url);
const file = name => readFileSync(new URL(name, directory));
const edition = JSON.parse(file("edicion.json"));
const history = gunzipSync(file("historial.json.gz"));
const comercio = JSON.parse(history);

test("El histórico, el mapa y las descargas pertenecen a la misma edición", () => {
  const digest = createHash("sha256").update(file("historial.json.gz")).digest("hex");
  assert.equal(digest, edition.archivos["historial.json.gz"]);
  const map = JSON.parse(file("mapa.json"));
  const summary = resumir({ comercio });
  assert.equal(comercio.unidad, "miles de USD");
  assert.equal(summary.fin, edition.periodo);
  assert.deepEqual([summary.inicio, summary.fin], [map.inicio, map.fin]);
  assert.deepEqual(Object.keys(comercio.paises).sort(), map.socios.map(p => p.iso).sort());
  for (const partner of map.socios) {
    const row = summary.porIso[partner.iso] ?? summary.incompletos[partner.iso];
    for (const flow of ["X", "M"]) {
      assert.equal(row[flow] === null ? null : row[flow] / 1000, partner[flow]);
    }
    const eligible = row.T != null && row.T / 1000 >= 100;
    for (const ext of ["base.xlsx", "ficha.pdf", "tarjeta.png"]) {
      const available = ext === "base.xlsx" && edition.socios_con_excel != null
        ? /^[A-Z]{3}$/.test(partner.iso) : eligible;
      assert.equal(Object.hasOwn(edition.archivos, `${partner.iso}/${ext}`), available);
    }
  }
});

test("Un flujo incompleto conserva el otro flujo y queda fuera del ranking", () => {
  const sample = structuredClone(comercio.paises.JPN);
  const month = comercio.periodo_ultimo;
  sample.mensual[month].M = null;
  const result = resumir({ comercio: { ...comercio, paises: { JPN: sample } } });
  assert.equal(result.filas.length, 0);
  const incomplete = result.incompletos.JPN;
  assert.deepEqual(incomplete.faltan, [month]);
  assert.ok(incomplete.X > 0);
  assert.equal(incomplete.M, null);
  assert.equal(buscar([incomplete], "japon")[0].iso, "JPN");
  assert.equal(mdd(incomplete.M), "—");
  const last = anuales(sample.mensual, month).at(-1);
  assert.ok(last.X > 0);
  assert.equal(last.T, null);
  assert.equal(last.M, null);
  assert.equal(last.vT, null);
});

test("IED comparable por tramo, cobertura y confidencialidad del RNIE", async () => {
  const { modeloIed } = await import("../assets/js/fichas-mundiales.mjs");
  const p = {reciente: {total: {estado: "publicado", mdd: 50}}, previo: {estado: "publicado", mdd: 40},
    anual: {"2025": {estado: "confidencial", mdd: null}}, lugar: 1};
  const fuente = {version: 1, original: {corte: "2026-T3", previo: "2025-T3", total_mexico: {mdd: 200}, origenes_positivos: 1},
    revisada: {corte: "2026-T2", anios: [2024, 2025]}, paises: {JPN: p}};
  const m = modeloIed(fuente, "JPN");
  assert.equal(m.tramo, "ene–sep 2026");
  assert.equal(m.variacion, 25);
  assert.equal(m.participacion, 25);
  assert.deepEqual(m.anual.map(c => c.estado), ["sin_dato","confidencial"]);
  assert.equal(modeloIed(fuente, "XYZ"), null);
  p.reciente.total = {estado: "confidencial", mdd: null};
  assert.equal(modeloIed(fuente, "JPN").variacion, null);
  p.reciente.total = {estado: "publicado", mdd: 0};
  assert.equal(modeloIed(fuente, "JPN").variacion, -100);
  p.reciente.total.mdd = -10;
  assert.equal(modeloIed(fuente, "JPN").total.mdd, -10);
  assert.equal(modeloIed(fuente, "JPN").variacion, null);
});

test("El formato de IED distingue dólares, flujos negativos, cero y reserva", async () => {
  const { valIed } = await import("../assets/js/fichas-mundiales.mjs");
  assert.equal(valIed({mdd: 0.000468}), "0.000468 mdd");
  assert.equal(valIed({mdd: -0.000001}), "-0.000001 mdd");
  assert.equal(valIed({mdd: 0}), "0 mdd");
  assert.equal(valIed({mdd: null, estado: "confidencial"}), "Confidencial");
  assert.equal(valIed(null), "Sin dato");
});

test("Comercio menor a un millón y participaciones mínimas se distinguen de cero", async () => {
  const { participacionComercial } = await import("../assets/js/fichas-mundiales.mjs");
  assert.equal(mdd(-1, 0), "−0.001");
  assert.equal(mdd(9), "0.009");
  assert.equal(mdd(0, 0), "0");
  assert.equal(participacionComercial(0.00003), "menos de 0.01 %");
  assert.equal(participacionComercial(0), "0.00 %");
  assert.equal(participacionComercial(0.01), "0.01 %");
});
