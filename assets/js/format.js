// Utilidades de formato compartidas (es-MX). Módulo ES.
export const MESES = {
  ene: "enero", feb: "febrero", mar: "marzo", abr: "abril", may: "mayo",
  jun: "junio", jul: "julio", ago: "agosto", sep: "septiembre",
  oct: "octubre", nov: "noviembre", dic: "diciembre",
};
const ORD = { "1": "primer", "2": "segundo", "3": "tercer", "4": "cuarto" };

// Las series con años abreviados de SIC y BCMM comienzan en 1980.
const fullYear = y => y.length === 4 ? Number(y) : Number(y) + (Number(y) >= 80 ? 1900 : 2000);
export function fmtVal(v, fmt) {
  const text = formattedValue(v, fmt);
  return typeof text === "string" && fmt !== "text" ? text.replace(/^([$]?)[+−-](?=0(?:\.0+)?(?:$|[% ]))/, "$1") : text;
}

function formattedValue(v, fmt) {
  if (v === null || v === undefined || (typeof v === "number" && isNaN(v))) return "—";
  switch (fmt) {
    case "num":
    case "usd":
      return Math.round(v).toLocaleString("es-MX");
    case "mdd":
      return Math.round(v).toLocaleString("es-MX") + " mdd";
    case "mdd-signed":
      return (v >= 0 ? "+" : "−") + Math.abs(Math.round(v)).toLocaleString("es-MX") + " mdd";
    case "bill":
      return (v / 1e6).toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " billones de pesos de 2018";
    case "idx":
      return v.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    case "emoe":
      return v.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    case "pts":
      return v.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " puntos";
    case "pts-signed":
      return (v > 0 ? "+" : "−") + Math.abs(v).toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " puntos";
    case "fx":
      return "$" + v.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    case "pct-frac":
      return (v * 100).toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%";
    case "pct-rate":
      return v.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%";
    case "pct-raw":
      return v.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%";
    case "pp":
      return v.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 3 }) + " p.p.";
    case "bp":
      return (v > 0 ? "+" : "") + Math.round(v).toLocaleString("es-MX") + " pb";
    case "text":
      return v == null ? "—" : String(v);
    default:
      return String(v);
  }
}

export function tick(v, kind) {
  if (kind === "pct") return (Math.round(v * 10) / 10).toLocaleString("es-MX") + "%";
  if (kind === "idx") return (Math.round(v * 10) / 10).toLocaleString("es-MX");
  if (kind === "compact") return v.toLocaleString("es-MX", { notation: "compact", maximumFractionDigits: 1 });
  return Math.round(v).toLocaleString("es-MX");
}

export function isTrim(p) { return /^[1-4]T-/.test(p || ""); }

const MESES_CORTO = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];

export function perShort(p) {
  if (!p) return "";
  const month = p.match(/^(\d{4})-(0[1-9]|1[0-2])$/);
  if (month) return `${MESES_CORTO[Number(month[2]) - 1]} ${month[1]}`;
  const iso = p.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (iso) {
    const d = new Date(p+"T00:00:00Z");
    const day = d.getUTCDate();
    const month = MESES_CORTO[d.getUTCMonth()];
    const year = String(d.getUTCFullYear()).slice(-2);
    return `${day} ${month} ${year}`;
  }
  const q = p.match(/^([1-4])T-(\d{4}|\d{2})/);
  if (q) return `${q[1]}T-${q[2]}`;
  const mo = p.match(/^([A-Za-zÁÉÍÓÚáéíóú]{3})\s*(\d{4}|\d{2})/);
  if (mo) return `${mo[1][0].toUpperCase() + mo[1].slice(1).toLowerCase()} ${mo[2]}`;
  return p;
}

export function perLong(p) {
  if (!p) return "";
  const month = p.match(/^(\d{4})-(0[1-9]|1[0-2])$/);
  if (month) return `${Object.values(MESES)[Number(month[2]) - 1]} de ${month[1]}`;
  // Fechas ISO: 2026-08-07 -> 7 de agosto de 2026
  const iso = p.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (iso) {
    const d = new Date(p + "T00:00:00Z");
    return d.toLocaleDateString("es-MX", { timeZone: "UTC", day: "numeric", month: "long", year: "numeric" });
  }
  const q = p.match(/^([1-4])T-(\d{4}|\d{2})/);
  if (q) return `${ORD[q[1]]} trimestre de ${fullYear(q[2])}`;
  const mo = p.match(/^([A-Za-zÁÉÍÓÚáéíóú]{3})\s*(\d{4}|\d{2})/);
  if (mo) { const m = MESES[mo[1].toLowerCase()]; if (m) return `${m} de ${fullYear(mo[2])}`; }
  return p;
}

export function enFrase(p) { return (isTrim(p) ? "el " : "") + perLong(p); }
export function respFrase(p) { return (isTrim(p) ? "al " : "a ") + perLong(p); }

// Convierte un periodo a una fecha aproximada (para filtrar ventanas temporales).
export function periodToDate(p) {
  if (!p) return null;
  const month = p.match(/^(\d{4})-(0[1-9]|1[0-2])$/);
  if (month) return new Date(Number(month[1]), Number(month[2]) - 1, 1);
  // Fechas ISO (diarias/semanales) de series originales de Banxico.
  const iso = p.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (iso) return new Date(parseInt(iso[1], 10), parseInt(iso[2], 10) - 1, parseInt(iso[3], 10));
  const q = p.match(/^([1-4])T-(\d{4}|\d{2})/);
  if (q) { const month = (parseInt(q[1], 10) - 1) * 3; return new Date(fullYear(q[2]), month, 1); }
  const mo = p.match(/^([A-Za-zÁÉÍÓÚáéíóú]{3})\s*(\d{4}|\d{2})/);
  if (mo) {
    const idx = Object.keys(MESES).indexOf(mo[1].toLowerCase());
    if (idx >= 0) return new Date(fullYear(mo[2]), idx, 1);
  }
  return null;
}
