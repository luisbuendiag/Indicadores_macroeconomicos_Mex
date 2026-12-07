import { gunzipSync } from "node:zlib";
const comercio = JSON.parse(gunzipSync(readFileSync(new URL("../downloads/mundial/historial.json.gz", import.meta.url))));
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { filasComparador, clavesComparar, rutaComparar, MAX_COMPARAR } from "../assets/js/estatal.mjs";

const data = JSON.parse(readFileSync(new URL("../data/estados.json", import.meta.url)));

test("ruta del comparador: hasta 4 claves válidas, sin repetir", () => {
  assert.deepEqual(clavesComparar("cmp-14-19-14-99", data.entidades), ["14", "19"]);
  assert.deepEqual(clavesComparar("cmp", data.entidades), []);
  assert.equal(clavesComparar("14", data.entidades), null);
  assert.equal(rutaComparar(["14", "19"]), "cmp-14-19");
  assert.equal(MAX_COMPARAR, 4);
});

test("filas: un renglón por indicador publicado, columnas en el orden elegido y México aparte", () => {
  const filas = filasComparador(data, ["19", "14"]);
  const activos = data.indicadores.filter((i) => i.estatus !== "pendiente").map((i) => i.clave);
  assert.deepEqual(filas.map((f) => f.clave), activos);
  for (const f of filas) {
    assert.deepEqual(f.celdas.map((c) => c.clave), ["19", "14"]);
    assert.ok(f.nacional.texto);
  }
  const imss = filas.find((f) => f.clave === "IMSS");
  const nl = data.entidades.find((e) => e.clave === "19").ind.IMSS;
  assert.equal(imss.celdas[0].valor, nl.valor);
  assert.equal(imss.celdas[0].lugar, nl.lugar);
  // Barras solo en montos, relativas al mayor de los elegidos.
  assert.equal(Math.max(...imss.celdas.map((c) => c.barra)), 1);
  assert.ok(filas.find((f) => f.clave === "ITAEE").celdas.every((c) => c.barra === null));
  // Participación de México (100 %) no se repite en la columna nacional.
  assert.ok(!imss.nacional.detalle.some((t) => t.includes("del país")));
  assert.equal(filas.find((f) => f.clave === "ENOE").lugarPor, "1.º = desocupación más alta");
});

test("IED negativa: sin barra negativa y con su valor", () => {
  const d = structuredClone(data);
  d.entidades.find((e) => e.clave === "01").ind.IED.valor = -50;
  const ied = filasComparador(d, ["01", "14"]).find((f) => f.clave === "IED");
  assert.equal(ied.celdas[0].barra, 0);
  assert.match(ied.celdas[0].texto, /50/);
});

test("periodo acumulado de nueve meses en palabras", async () => {
  const { periodoLargo } = await import("../assets/js/estatal.mjs");
  assert.equal(periodoLargo("9M-2026"), "ene–sep 2026");
  assert.equal(periodoLargo("1S-2026"), "ene–jun 2026");
});
test("Comparador de socios: ruta, filas, barras solo en montos y acuerdos", async () => {
  const { resumir, clavesCmpMundial, filasCmpMundial, MAX_SOCIOS } = await import("../assets/js/fichas-mundiales.mjs");
  const data = { comercio };
  const acuerdos = JSON.parse(readFileSync(new URL("../assets/mundial/acuerdos.json", import.meta.url)));
  const R = resumir(data);
  assert.equal(MAX_SOCIOS, 4);
  assert.deepEqual(clavesCmpMundial("cmp-JPN-KOR-JPN-XXX", R), ["JPN", "KOR"]);
  assert.deepEqual(clavesCmpMundial("cmp", R), []);
  assert.equal(clavesCmpMundial("JPN", R), null);
  const filas = filasCmpMundial(R, ["JPN", "KOR"], { acuerdos });
  assert.deepEqual(filas.map((f) => f.clave), ["T", "X", "M", "B", "ACU"]);
  const t = filas[0];
  assert.equal(t.celdas[0].valor, R.porIso.JPN.T);
  assert.equal(Math.max(...t.celdas.map((c) => c.barra)), 1);
  assert.ok(filas.find((f) => f.clave === "B").celdas.every((c) => c.barra === null));
  assert.match(filas.find((f) => f.clave === "ACU").celdas[0].texto, /\S/);
  assert.ok(t.celdas[0].detalle.some((d) => /socio de/.test(d)));
});

test("El enlace conserva claves Banxico y la IED pequeña conserva precisión y signo", async () => {
  const { resumir, clavesCmpMundial, filasCmpMundial } = await import("../assets/js/fichas-mundiales.mjs");
  const R = resumir({ comercio });
  const claveSIE = R.filas.find((f) => /^SIE-SE[0-9]+$/.test(f.iso)).iso;
  assert.deepEqual(clavesCmpMundial(`cmp-JPN-${claveSIE}-KOR`, R), ["JPN", claveSIE, "KOR"]);
  assert.equal(clavesCmpMundial("cmp-DEU-ESP-KOR-JPN-USA", R), null);
  const ied = {
    version: 1, original: {corte: "2026-T3", previo: "2025-T3"}, revisada: {anios: []}, paises: {
      CRI: {reciente: {total: {mdd: -0.008775, estado: "publicado"}}},
      DOM: {reciente: {total: {mdd: 0.038625, estado: "publicado"}}},
      AND: {reciente: {total: {mdd: null, estado: "confidencial"}}},
    },
  };
  const resort = { ...R, porIso: Object.fromEntries(["CRI","DOM","AND"].map((iso) => [iso, {iso, T: 200, X: 100, M: 100, B: 0, lugar: 1}])) };
  const filas = filasCmpMundial(resort, ["CRI", "DOM", "AND"], {ied, acuerdos: {acuerdos: []}});
  const montos = filas.find((f) => f.clave === "IED").celdas;
  assert.deepEqual(montos.map((c) => c.texto), ["-0.008775 mdd", "0.039 mdd", "Confidencial"]);
  assert.equal(montos[2].valor, null);
  assert.equal(filas.find((f) => f.clave === "ACU").celdas[0].texto, "Sin acuerdos vigentes catalogados");
});

test("PIB y precios se comparan con el signo y la precisión de la ficha", () => {
  const sample = structuredClone(data);
  const state = sample.entidades.find(e => e.clave === "04");
  state.ind.PIB.var = -15.1;
  state.ind.INPC.variacion_mensual = -0.03;
  const rows = filasComparador(sample, ["04","07"]);
  assert.match(rows.find(r => r.clave === "PIB").celdas[0].detalle[0], /−15.1 % anual/);
  assert.match(rows.find(r => r.clave === "INPC").celdas[0].detalle[0], /-0.03 % mensual/);
});
