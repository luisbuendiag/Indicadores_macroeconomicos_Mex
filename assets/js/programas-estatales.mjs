// INST-094. El ejercicio de programas es independiente del corte de contratación.
import { ejercicio, fuente, registros } from "./cnge-2025.mjs";

const formato = new Intl.NumberFormat("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const conceptos = ["Reglas o lineamientos", "Padrón de beneficiarios", "Contraloría social"];
const porcentaje = (n, total) => formato.format(100 * n / total) + "\u00a0%";
const millones = n => formato.format(n / 1e6);

export function programasEstatales(clave) {
  if (typeof clave !== "string" || clave === "00" || !Object.hasOwn(registros, clave)) return null;
  const [total, gasto, propios, ...conteos] = registros[clave];
  const resumen = gasto == null
    ? "La entidad no informó el presupuesto ejercido ni los recursos propios."
    : "El gasto en estos programas fue de " + millones(gasto) + " millones de pesos. Los recursos propios sumaron " +
      millones(propios) + " millones (" + porcentaje(propios, gasto) + " del total).";
  const [base, , , ...estatales] = registros["00"];
  return {
    resumen: "Ejercicio " + ejercicio + " · " + total + " programas o acciones de desarrollo social. " + resumen,
    filas: conceptos.map((nombre, i) => [
      nombre, String(conteos[i]), porcentaje(conteos[i], total), porcentaje(estatales[i], base),
    ]),
  };
}

export function bloqueProgramas(h, clave) {
  const info = programasEstatales(clave);
  if (!info) return [];
  const titulo = "Programas sociales del gobierno estatal";
  return [
    h("h4", { class: "pe-f-h4" }, titulo),
    h("p", { class: "pe-programas" }, info.resumen + " Solo se incluyen programas y acciones que usaron recursos públicos propios de la entidad para financiarse total o parcialmente."),
    h("details", { class: "pe-programas-detalle" },
      h("summary", {}, "Ver reglas de operación, padrones y contraloría"),
      h("div", { class: "pe-tablewrap", tabindex: "0", role: "region", "aria-label": titulo },
        h("table", { class: "pe-table" },
          h("caption", {}, "Programas o acciones que cuentan con cada mecanismo"),
          h("thead", {}, h("tr", {}, ...["Mecanismo", "Cantidad", "Entidad", "Nacional"].map(
            (nombre, i) => h("th", { scope: "col", class: i ? "num" : "" }, nombre)))),
          h("tbody", {}, ...info.filas.map(([nombre, ...datos]) => h("tr", {},
            h("th", { scope: "row" }, nombre), ...datos.map(v => h("td", { class: "num" }, v))))))),
      h("p", { class: "pe-src" }, "Entidad y Nacional indican el porcentaje de programas que cuentan con el mecanismo en el estado y en el conjunto de las 32 entidades. Un programa puede tener varios mecanismos.")),
    h("p", { class: "pe-src" }, h("a", { href: fuente }, "INEGI · CNGE 2026 · Programas sociales (Excel)"), " · Pesos corrientes."),
  ];
}
