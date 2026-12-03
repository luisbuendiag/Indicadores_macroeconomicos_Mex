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
      assert.equal(Object.hasOwn(edition.archivos, `${partner.iso}/${ext}`), eligible);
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
