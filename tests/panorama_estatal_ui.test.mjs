import assert from "node:assert/strict";
import test from "node:test";
import { renderEstatal } from "../assets/js/estatal.mjs";

// append/replaceChildren convierten en texto todo argumento que no sea un nodo.
class Element {
  nodeType = 1;
  children = [];
  attributes = {};
  classList = { add() {} };
  append(...items) { this.children.push(...items.map(item => item instanceof Element ? item : String(item))); }
  prepend(...items) { this.children.unshift(...items.map(item => item instanceof Element ? item : String(item))); }
  getBBox() { return { x: 0, y: 0, width: 100, height: 80 }; }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener() {}
  scrollIntoView() {}
  get text() { return this.children.map(item => item instanceof Element ? item.text : item).join(""); }
  elements() { return [this, ...this.children.flatMap(item => item instanceof Element ? item.elements() : [])]; }
}

function mount(t, values, options = {}) {
  const root = new Element();
  globalThis.document = {
    body: new Element(), createElement: () => new Element(),
    createElementNS: () => new Element(), createTextNode: String,
  };
  globalThis.window = { matchMedia: () => ({ matches: false }) };
  t.after(() => { delete globalThis.document; delete globalThis.window; });
  const entities = values.map((valor, index) => ({
    clave: String(index + 1).padStart(2, "0"), nombre: "Entidad " + index,
    nombre_oficial: "Entidad " + index, svg: "estado" + index, ind: { ENOE: { valor } },
  }));
  const data = {
    indicadores: [{ clave: "ENOE", nombre: "Desocupación", formato: "pct", escala: "secuencial" }],
    entidades: entities, descargas: options.downloads,
  };
  renderEstatal(root, data, { estados: {} }, { clave: options.clave });
  return root;
}

test("La leyenda de ENOE respeta décimas, límites y los colores del mapa", t => {
  const values = [1.1, 2.1, 2.4, 3.0, 3.5, 4.3];
  const nodes = mount(t, values).elements();
  const swatches = nodes.filter(n => n.className === "pe-leg-i");
  assert.deepEqual(swatches.map(n => n.text), [
    "< 2.1 %", "2.1 a < 2.4 %", "2.4 a < 3.0 %", "3.0 a < 3.5 %", "≥ 3.5 %",
  ]);
  const colors = swatches.map(n => n.children[0].attributes.style.replace("background:", ""));
  assert.deepEqual(nodes.filter(n => n.attributes.class === "pe-state").map(n => n.attributes.fill),
    [colors[0], colors[1], colors[2], colors[3], colors[4], colors[4]]);
});

test("Con tasas idénticas solo se muestra el color que utiliza el mapa", t => {
  const nodes = mount(t, [2.1, 2.1, 2.1]).elements();
  const swatches = nodes.filter(n => n.className === "pe-leg-i");
  assert.deepEqual(swatches.map(n => n.text), ["≥ 2.1 %"]);
  assert.equal(swatches[0].children[0].attributes.style,
    "background:" + nodes.find(n => n.attributes.class === "pe-state").attributes.fill);
});

for (const [name, products, links] of [
  ["sin productos", undefined, []],
  ["con PDF", { pdf: "ficha.pdf" }, ["ficha.pdf"]],
  ["con Excel", { xlsx: "ficha.xlsx" }, ["ficha.xlsx"]],
  ["con ambos", { pdf: "ficha.pdf", xlsx: "ficha.xlsx" }, ["ficha.pdf", "ficha.xlsx"]],
]) {
  test("Ficha " + name, t => {
    const root = mount(t, Array(32).fill(2.1), {
      clave: "01", downloads: products && { "01": products },
    });
    const body = root.elements().find(n => n.className === "pe-body");
    assert.ok(body.children.every(node => node instanceof Element));
    assert.deepEqual(body.elements().filter(n => "download" in n.attributes).map(n => n.attributes.href), links);
  });
}
