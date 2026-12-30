import test from "node:test";
import assert from "node:assert/strict";
import { filasComparador } from "../assets/js/estatal.mjs";

test("ETEF conserva participaciones pequeñas sin presentar ceros falsos", () => {
  const entidades = [0.0041, 0.0446, 0].map((part, i) => ({
    clave: String(i + 1), ind: { ETEF: { valor: part * 1000, part } },
  }));
  const [row] = filasComparador({
    entidades, indicadores: [{ clave: "ETEF", formato: "mdd", periodo: "3T-2026" }],
    nacional: { ETEF: { valor: 100000, part: 100 } },
  }, ["1", "2", "3"]);
  assert.deepEqual(row.celdas.map(c => c.detalle[0]), [
    "<0.01 % del país", "0.04 % del país", "0.00 % del país",
  ]);
  assert.equal(entidades[0].ind.ETEF.part, 0.0041);
});
