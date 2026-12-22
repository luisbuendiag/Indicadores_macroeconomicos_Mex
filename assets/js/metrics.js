// Motor de métricas determinista: series primarias, KPIs y análisis textual.
// Portado del dashboard legado (DCLogic) al modelo de datos abierto.
import { KPICFG, COLORS } from "./config.js";
import { fmtVal, perLong, perShort, enFrase, respFrase, isTrim } from "./format.js?v=se2212";

function periods(ind) { return ind.observations.map((o) => o.period); }
function valAt(ind, i, col) {
  const o = ind.observations[i];
  return o ? (o.values[col] ?? null) : null;
}

export function primarySeriesForObs(obs, key) {
  const cfg = KPICFG[key];
  if (cfg.derived === "total") {
    return obs.map((o) => {
      const [a, b, c] = o.values;
      return (a == null && b == null && c == null) ? null : (a || 0) + (b || 0) + (c || 0);
    });
  }
  if (cfg.derived === "saldo") {
    return obs.map((o) => (o.values[0] != null && o.values[1] != null) ? o.values[0] - o.values[1] : null);
  }
  return obs.map((o) => o.values[cfg.valCol] ?? null);
}

export function primarySeries(ind) {
  return primarySeriesForObs(ind.observations, ind.key);
}

function proseVal(ind, v) {
  if (v == null) return "—";
  const k = ind.key;
  const money = (x, u) => (x < 0 ? "−$" : "$") + Math.abs(Math.round(x)).toLocaleString("es-MX") + " " + u;
  if (k === "PIB") return (Math.abs(v) < 1 ? (v * 100) : (v / 1e6)).toLocaleString("es-MX", { minimumFractionDigits: Math.abs(v) < 1 ? 1 : 2, maximumFractionDigits: Math.abs(v) < 1 ? 1 : 2 }) + (Math.abs(v) < 1 ? "%" : " billones de pesos de 2018");
  if (k === "PIBSEC") return (v / 1e6).toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " billones de pesos";
  if (k === "RESERVAS") return Math.abs(Math.round(v)).toLocaleString("es-MX") + " mdd";
  if (k === "IED" || k === "BALANZA" || k === "BCMM" || k === "REMESAS") return money(v, "millones de dólares");
  if (k === "IMOAM" || k === "IGAE" || k === "IMAI" || k === "CONSUMO" || k === "EMIM" || k === "EMOE" || k === "SIC") return v.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " puntos";
  if (k === "DESOCUP") return v.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%";
  if (k === "INPC") return fmtVal(v, "pct-rate");
  if (k === "INPP" || k === "TASA") return v.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%";
  if (k === "TIPOCAMBIO") return "$" + v.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return String(v);
}

// Devuelve {mag, text, pos, label, mode} para el último dato.
function computeVar(ind, cfg, vals, lastI, prevI) {
  if (cfg.varCol != null) {
    const raw = valAt(ind, lastI, cfg.varCol);
    if (raw == null) return { mag: null, text: "—", pos: true };
    const mag = cfg.varFmt === "pct-frac" ? raw * 100 : raw;
    const signedFmt = cfg.varFmt === "mdd-signed";
    let text = signedFmt ? fmtVal(raw, cfg.varFmt) : ((raw > 0 ? "+" : "") + fmtVal(raw, cfg.varFmt));
    if (cfg.unit) text += " " + cfg.unit;
    return { mag, text, pos: raw >= 0 };
  }
  const cur = vals[lastI];
  const lag = ind.frecuencia === "Trimestral" ? 4 : 12;
  if (cfg.varMode === "pct-yoy") {
    const b = vals[lastI - lag];
    if (cur != null && b != null && b !== 0) {
      const d = (cur - b) / Math.abs(b) * 100;
      return { mag: d, text: (d >= 0 ? "+" : "") + d.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%", pos: d >= 0 };
    }
    // fallback a variación contra periodo previo si no hay historia anual
    if (prevI != null && vals[prevI] != null && vals[prevI] !== 0) {
      const d = (cur - vals[prevI]) / Math.abs(vals[prevI]) * 100;
      return { mag: d, text: (d >= 0 ? "+" : "") + d.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%", pos: d >= 0, label: "Variación vs. periodo previo" };
    }
    return { mag: null, text: "—", pos: true };
  }
  if (cfg.varMode === "pct-prev" && prevI != null && vals[prevI] != null && vals[prevI] !== 0) {
    const d = (cur - vals[prevI]) / Math.abs(vals[prevI]) * 100;
    return { mag: d, text: (d >= 0 ? "+" : "") + d.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%", pos: d >= 0 };
  }
  if (cfg.varMode === "pp-prev" && prevI != null && vals[prevI] != null) {
    let d = cur - vals[prevI];
    if (cfg.valFmt === "pct-frac") d *= 100;
    const mag = d;
    if (Math.abs(mag) < 0.0001) return { mag: 0, text: "Sin cambio", pos: true, label: cfg.varLabel };
    const unit = cfg.ppLong ? " puntos porcentuales" : " pp";
    return { mag, text: (d >= 0 ? "+" : "") + d.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + unit, pos: d >= 0 };
  }
  if (cfg.varMode === "abs-prev" && prevI != null && vals[prevI] != null) {
    const d = cur - vals[prevI];
    return { mag: d, text: (d >= 0 ? "+" : "") + Math.round(d).toLocaleString("es-MX") + " mdd", pos: d >= 0 };
  }
  return { mag: null, text: "—", pos: true };
}

function toFixed1(v) { return v.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }); }

function ppText(d) {
  if (d == null) return "—";
  if (Math.abs(d) < 0.0001) return "Sin cambio";
  return (d >= 0 ? "+" : "") + toFixed1(d) + " p.p.";
}

function computeDesocupKPI(ind) {
  const obs = ind.observations;
  if (!obs || !obs.length) return null;

  function lastNotNull(col) {
    for (let i = obs.length - 1; i >= 0; i--) {
      if (obs[i].values[col] != null) return i;
    }
    return null;
  }
  function valAt(col, i) { return obs[i]?.values[col] ?? null; }

  const official = ind.enoe_mensual;
  const byPeriod = new Map(obs.map(row => [row.period, row.values]));
  const cards = [
    [0, "Desocupación", "unemployment"],
    [1, "Participación", "participation"],
    [2, "Informalidad", "informality"],
    [3, "Subocupación", "underemployment"],
  ].map(([col, name, id]) => {
    const lastI = lastNotNull(col);
    if (lastI == null) return null;
    const period = obs[lastI].period;
    const cur = valAt(col, lastI);
    const match = /^(.* )(\d{2})$/.exec(period);
    const previousPeriod = match && match[1] + String((Number(match[2]) + 99) % 100).padStart(2, "0");
    const previous = byPeriod.get(previousPeriod)?.[col];
    const source = official?.periodo === period ? official.tasas?.[id] : null;
    const mom = source?.mensual_desest_pp ?? null;
    const yoyPP = source?.anual_original_pp ?? (previous == null ? null : round6(cur - previous));
    return {
      name, col, nivelRaw: cur, nivelText: fmtVal(cur, "pct-raw"),
      momRaw: mom, momText: ppText(mom), nivelDesest: source?.nivel_desest ?? null,
      yoyRaw: yoyPP, yoyText: ppText(yoyPP), ultimoP: period,
    };
  }).filter(Boolean);

  if (!cards.length) return null;

  const main = cards[0];
  const lastI = lastNotNull(0) || 0;
  const series = obs.map((o) => o.values[0] ?? null);
  const periods = obs.map((o) => o.period);
  const valid = series.filter((v) => v != null);
  let maxI = 0, minI = 0;
  for (let i = 0; i < series.length; i++) {
    if (series[i] != null) {
      if (maxI == null || series[i] > series[maxI]) maxI = i;
      if (minI == null || series[i] < series[minI]) minI = i;
    }
  }

  // La gráfica trimestral se conserva separada de la cabecera mensual.
  let poblacion = null;
  if (official?.periodo === main.ultimoP && Number.isInteger(official.ocupados)) {
    const millones = official.ocupados / 1e6;
    poblacion = {periodo: official.periodo, personas: official.ocupados, millones,
      frecuencia: "mensual", textMillones: toFixed1(millones) + " millones de personas"};
  }

  const movement = main.yoyRaw;
  const yoyPP = main.yoyRaw;
  let assessment = "neutral";
  let dir = "flat";
  if (movement != null) {
    dir = movement > 0.05 ? "up" : (movement < -0.05 ? "down" : "flat");
    if (movement < -0.05) assessment = "favorable";
    else if (movement > 0.05) assessment = "adverso";
  }
  const semaforo = assessment === "favorable" ? "bueno" : (assessment === "adverso" ? "malo" : (movement == null ? "neutral" : "estable"));

  const kpi = {
    assessment, dir, semaforo,
    ultimoP: main.ultimoP,
    ultimoRaw: main.nivelRaw,
    ultimoFmt: main.nivelText,
    varText: main.yoyText,
    varRaw: movement,
    varMag: movement,
    pos: movement != null && movement >= 0,
    varColor: (movement != null && movement >= 0) ? COLORS.GREEN : COLORS.CRIMSON,
    varLabel: "Cambio anual original",
    yoyText: main.yoyText,
    yoyRaw: yoyPP,
    yoyMag: yoyPP,
    yoyPos: yoyPP != null && yoyPP >= 0,
    yoyColor: (yoyPP != null && yoyPP >= 0) ? COLORS.GREEN : COLORS.CRIMSON,
    yoyLabel: "Cambio anual",
    maxRaw: valAt(0, maxI),
    maxP: periods[maxI],
    minRaw: valAt(0, minI),
    minP: periods[minI],
    maxFmt: fmtVal(valAt(0, maxI), "pct-raw"),
    minFmt: fmtVal(valAt(0, minI), "pct-raw"),
    lastI,
    series,
    periods,
    cards,
    poblacion,
    yoy: { mag: yoyPP, pos: yoyPP != null && yoyPP >= 0, text: ppText(yoyPP), label: "Cambio anual" },
  };

  // Bullets
  const bullets = [];
  const p = main.ultimoP;

  bullets.push(`En ${enFrase(p)}, la tasa de desocupación fue ${main.nivelText} en cifras originales`
    + (main.yoyRaw == null ? "." : ` (${main.yoyText} anual).`));
  if (main.momRaw != null) {
    bullets.push(`En cifras desestacionalizadas, la desocupación se ubicó en ${fmtVal(main.nivelDesest, "pct-raw")} (${main.momText} mensual).`);
  }
  const other = cards.slice(1).map(c => `${c.name.toLowerCase()} ${c.nivelText}`).join(", ");
  if (other) bullets.push(`Las demás tasas laborales originales se ubicaron en ${other}.`);
  if (poblacion) {
    bullets.push(`La población ocupada se ubicó en ${poblacion.textMillones} en ${enFrase(p)} (dato mensual original).`);
  }

  kpi.analysis = bullets.slice(0, 4);
  kpi.resumen = bullets.slice(0, 4);
  return kpi;
}

function round6(v) { return Math.round(v * 1_000_000) / 1_000_000; }

function computeIedKPI(ind) {
  if (ind.data_variant === "originalmente_publicadas") return ind.metrics?.kpi || null;
  const cfg = KPICFG.IED;
  const obs = ind.observations || [];
  const obsAc = ind.observations_acumulado || [];
  const P = obs.map((o) => o.period);
  const vals = obs.map((o) => o.values[0]);
  const idxs = vals.map((v, i) => (v != null ? i : -1)).filter((i) => i >= 0);
  if (!idxs.length) return null;
  const lastI = idxs[idxs.length - 1];
  const prevI = idxs.length >= 2 ? idxs[idxs.length - 2] : null;
  const maxI = idxs.reduce((m, i) => (vals[i] > vals[m] ? i : m), idxs[0]);
  const minI = idxs.reduce((m, i) => (vals[i] < vals[m] ? i : m), idxs[0]);

  // Principal: acumulado. Si metrics no tiene, lee del último observations_acumulado.
  const lastAc = obsAc[idxs.length - 1] || obsAc[obsAc.length - 1] || {};
  const lastFl = obs[idxs.length - 1] || obs[obs.length - 1] || {};
  const acFallback = lastAc.values ? {
    valor: lastAc.values[0],
    variacion_anual_pct: lastAc.values[4],
    periodo: lastAc.period_acumulado,
  } : {};
  const flFallback = lastFl.values ? {
    valor: lastFl.values[0],
    variacion_anual_pct: lastFl.values[4],
    periodo: lastFl.period,
  } : {};

  const ac = { ...acFallback, ...(ind.metrics?.acumulado || {}) };
  const fl = { ...flFallback, ...(ind.metrics?.flujo_trimestral || {}) };
  const ultimo = ac.valor;
  const ultimoP = ac.periodo || "—";

  // Variación anual del acumulado.
  const varAcum = ac.variacion_anual_pct;
  const varInfo = varAcum != null
    ? { mag: varAcum * 100, text: (varAcum >= 0 ? "+" : "−") + Math.abs(varAcum * 100).toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%", pos: varAcum >= 0, label: "Var. anual del acumulado" }
    : { mag: null, text: "—", pos: true, label: "Var. anual del acumulado" };

  // Variación anual del flujo (para tarjeta secundaria).
  const varFlujo = fl.variacion_anual_pct;
  const yoy = varFlujo != null
    ? { mag: varFlujo * 100, text: (varFlujo >= 0 ? "+" : "−") + Math.abs(varFlujo * 100).toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%", pos: varFlujo >= 0, label: "Var. anual del flujo" }
    : null;

  const dir = varInfo.mag == null ? "flat" : (varInfo.mag > 0.05 ? "up" : (varInfo.mag < -0.05 ? "down" : "flat"));
  const assessment = dir === "up" ? "favorable" : (dir === "down" ? "adverso" : "neutral");

  return {
    assessment, dir,
    ultimoFmt: fmtVal(ultimo, "usd"), ultimoRaw: ultimo, ultimoP,
    varText: varInfo.text, varMag: varInfo.mag, pos: varInfo.pos,
    varColor: varInfo.pos ? COLORS.GREEN : COLORS.CRIMSON,
    varLabel: "Var. anual del acumulado",
    maxFmt: fmtVal(vals[maxI], "usd"), maxRaw: vals[maxI], maxP: P[maxI],
    minFmt: fmtVal(vals[minI], "usd"), minRaw: vals[minI], minP: P[minI],
    lastI, series: vals, periods: P, semaforo: assessment === "favorable" ? "bueno" : (assessment === "adverso" ? "malo" : "estable"),
    flujoRaw: fl.valor, flujoText: fmtVal(fl.valor, "usd"), flujoP: fl.periodo,
    yoy: yoy,
  };
}

function computeTasaKPI(ind) {
  const k = ind.metrics?.kpi || {};
  const d = ind.policy_decisions || (k.policy_decisions || []);
  const lastD = d[d.length - 1] || {};
  const lastAdj = d.length
    ? [...d].reverse().find((x) => x.decision === "alza" || x.decision === "recorte")
    : null;

  const currentRate = k.ultimoRaw ?? ind.tasa_vigente ?? lastD.new_rate ?? null;
  const vigenteP = k.vigenteDesdeP ?? ind.vigente_desde ?? lastD.effective_date ?? null;
  const decisionP = k.decisionP ?? lastD.announcement_date ?? null;
  const adjP = lastAdj ? lastAdj.announcement_date : null;
  const adjBP = lastAdj ? lastAdj.change_bp : null;
  const adjRate = lastAdj ? lastAdj.new_rate : null;

  const ultimoP = vigenteP ? `VIGENTE DESDE ${perShort(vigenteP)}` : "VIGENTE";

  const kpi = {
    assessment: "neutral",
    dir: "flat",
    ultimoFmt: fmtVal(currentRate, "pct-raw"),
    ultimoRaw: currentRate,
    ultimoP,
    varText: fmtVal(adjBP, "bp"),
    varMag: adjBP,
    pos: (adjBP || 0) >= 0,
    varColor: (adjBP || 0) >= 0 ? COLORS.GREEN : COLORS.CRIMSON,
    varLabel: "Último ajuste",
    yoyText: perShort(adjP) || "—",
    yoyLabel: "Fecha del último ajuste",
    yoyRaw: adjRate,
    yoyMag: adjRate,
    yoyPos: null,
    yoyColor: COLORS.INK,
    decisionP,
    decisionText: perShort(decisionP) || "—",
    decisionLabel: "Última decisión",
    decisionDisplay: (lastD.decision === "sin cambio" ? "SIN CAMBIO" : (lastD.decision || "—").toUpperCase()),
    decisionRaw: lastD.decision,
    vigenteDesdeP: vigenteP,
    vigenteDesdeText: perShort(vigenteP) || "—",
    vigenteDesdeLabel: "Vigente desde",
    nextDecisionP: k.nextDecisionP || null,
    nextDecisionText: k.nextDecisionText || "—",
    nextDecisionLabel: "Próxima decisión",
    comunicado_url: k.comunicado_url || lastD.comunicado_url || "",
    lastI: d.length - 1,
    series: d.map((x) => x.new_rate),
    periods: d.map((x) => x.effective_date),
    semaforo: "estable",
    decisions: d,
  };
  return kpi;
}

export function sicPoints(x) {
  if (x == null) return "—";
  if (Math.abs(x) < 0.005) return "0.00 puntos";
  return (x > 0 ? "+" : "−") + fmtVal(Math.abs(x), "pts");
}

export function computeKPI(ind) {
  if (ind.key === "IED") return computeIedKPI(ind);
  if (ind.key === "TASA") return computeTasaKPI(ind);
  if (ind.key === "DESOCUP") return computeDesocupKPI(ind);
  const cfg = KPICFG[ind.key];
  const P = periods(ind);
  const vals = primarySeries(ind);
  const idxs = vals.map((v, i) => (v == null ? -1 : i)).filter((i) => i >= 0);
  if (!idxs.length) return null;
  const lastI = idxs[idxs.length - 1];
  const prevI = idxs.length >= 2 ? idxs[idxs.length - 2] : null;
  const ultimo = vals[lastI];
  const varInfo = computeVar(ind, cfg, vals, lastI, prevI);
  let maxI = idxs[0], minI = idxs[0];
  idxs.forEach((i) => { if (vals[i] > vals[maxI]) maxI = i; if (vals[i] < vals[minI]) minI = i; });
  // Variación acumulada (col 5 para IMAI, si existe; col 2 para RESERVAS YTD en mdd).
  let acumInfo = null;
  if (cfg.acumCol != null) {
    const raw = valAt(ind, lastI, cfg.acumCol);
    if (raw != null) {
      const mag = cfg.acumFmt === "pct-frac" ? raw * 100 : raw;
      const signedFmt = cfg.acumFmt === "mdd-signed";
      acumInfo = {
        acumMag: mag,
        acumText: signedFmt ? fmtVal(raw, cfg.acumFmt) : ((raw > 0 ? "+" : "") + fmtVal(raw, cfg.acumFmt)),
        acumPos: raw >= 0,
        acumLabel: cfg.acumLabel || "Acumulado",
      };
    }
  }

  // Evaluación del movimiento SOLO cuando es económicamente claro.
  // assess: "growth" (subir favorable) | "unemployment" (bajar favorable) | "neutral".
  const assess = cfg.assess || (cfg.goodSign > 0 ? "growth" : cfg.goodSign < 0 ? "unemployment" : "neutral");
  const dir = varInfo.mag == null ? "flat" : (varInfo.mag > 0.05 ? "up" : (varInfo.mag < -0.05 ? "down" : "flat"));
  let assessment = "neutral"; // favorable | adverso | neutral
  if (varInfo.mag != null && assess === "growth") assessment = dir === "up" ? "favorable" : (dir === "down" ? "adverso" : "neutral");
  else if (varInfo.mag != null && assess === "unemployment") assessment = dir === "down" ? "favorable" : (dir === "up" ? "adverso" : "neutral");
  // semáforo derivado (para el punto de color): favorable=bueno, adverso=malo, resto=neutral/estable.
  let semaforo = assessment === "favorable" ? "bueno" : (assessment === "adverso" ? "malo" : (varInfo.mag == null ? "neutral" : "estable"));
  const unit = cfg.unit || "";
  const withUnit = (s) => unit ? `${s} ${unit}` : s;
  const out = {
    assessment, dir,
    ultimoFmt: withUnit(fmtVal(ultimo, cfg.valFmt)), ultimoRaw: ultimo, ultimoP: P[lastI],
    varText: varInfo.text, varMag: varInfo.mag, pos: varInfo.pos,
    varColor: varInfo.pos ? COLORS.GREEN : COLORS.CRIMSON,
    varLabel: varInfo.label || cfg.varLabel,
    maxFmt: withUnit(fmtVal(vals[maxI], cfg.valFmt)), maxRaw: vals[maxI], maxP: P[maxI],
    minFmt: withUnit(fmtVal(vals[minI], cfg.valFmt)), minRaw: vals[minI], minP: P[minI],
    lastI, series: vals, periods: P, semaforo,
  };
  if (acumInfo) Object.assign(out, acumInfo);

  // Métricas adicionales del IOAE: intervalo de confianza, observado y error.
  if (ind.key === "IOAE") {
    const comparable = ind.observed_basis === "annual_seasonally_adjusted";
    const lastObs = ind.observations[lastI];
    if (lastObs) {
      const v = lastObs.values;
      const lower = v[1] ?? null, upper = v[2] ?? null, observed = comparable ? (v[12] ?? null) : null, monthly = v[3] ?? null;
      if (lower != null && upper != null) {
        const w = (upper - lower) * 100;
        out.icWidth = w;
        out.icWidthText = (w > 0 ? "±" : "") + w.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " pp";
      }
      if (monthly != null) {
        out.monthlyText = (monthly > 0 ? "+" : "") + fmtVal(monthly, "pct-frac");
      }
      if (observed != null) {
        out.observedRaw = observed;
        out.observedText = (observed > 0 ? "+" : "") + fmtVal(observed, "pct-frac");
        const err = observed - ultimo;
        out.errorRaw = err;
        out.errorText = (err > 0 ? "+" : "-") + fmtVal(Math.abs(err) * 100, "pp");
        out.errorPP = err * 100;
      }
    }
    // IGAE observado más reciente (puede ser dos meses atrás).
    for (let i = lastI; i >= 0; i--) {
      const v = ind.observations[i].values;
      if (comparable && v[12] != null) {
        const observed = v[12];
        const now = v[0];
        out.latestObservedP = ind.observations[i].period;
        out.latestObservedText = (observed > 0 ? "+" : "") + fmtVal(observed, "pct-frac");
        if (now != null) {
          const err = observed - now;
          out.latestErrorPP = err * 100;
          out.latestErrorText = (err > 0 ? "+" : "-") + fmtVal(Math.abs(err) * 100, "pp");
        }
        break;
      }
    }
    let n = 0, sse = 0;
    ind.observations.forEach((o) => {
      const v = o.values;
      if (comparable && v[0] != null && v[12] != null) {
        const e = v[12] - v[0];
        sse += e * e;
        n += 1;
      }
    });
    if (n > 0) {
      const rmse = Math.sqrt(sse / n) * 100;
      out.rmseN = n;
      out.rmseText = rmse.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " pp";
    }
  }

  // SIC: adjunta los dos indicadores compuestos con sus diferencias en puntos.
  if (ind.key === "SIC") {
    const obs = ind.observations || [];
    const ptsText = sicPoints;
    const lastOf = (col) => {
      for (let i = obs.length - 1; i >= 0; i--) {
        const v = obs[i].values;
        if (v && v[col] != null) return { i, val: v[col], period: obs[i].period };
      }
      return null;
    };
    const block = (lv, difCol, anualCol) => {
      if (!lv) return null;
      const dm = valAt(ind, lv.i, difCol);
      const da = valAt(ind, lv.i, anualCol);
      return {
        valor: lv.val, valorFmt: fmtVal(lv.val, "emoe") + " puntos", periodo: lv.period,
        difMensual: dm, difMensualText: ptsText(dm),
        difAnual: da, difAnualText: ptsText(da),
      };
    };
    out.coincidente = block(lastOf(0), 2, 3);
    out.adelantado = block(lastOf(1), 4, 5);
    const dm = out.coincidente?.difMensual;
    out.ultimoFmt = out.coincidente?.valorFmt ?? "—";
    out.varText = sicPoints(dm);
    out.varMag = dm;
    out.dir = dm >= 0.005 ? "up" : dm <= -0.005 ? "down" : "flat";
    out.assessment = {up:"favorable", down:"adverso", flat:"neutral"}[out.dir];
    out.varColor = {up:COLORS.GREEN, down:COLORS.CRIMSON, flat:COLORS.INK}[out.dir];
  }

  return out;
}

function varValFmt(mag, cfg) {
  if (mag == null) return "—";
  const s = mag > 0 ? "+" : "";
  if (cfg.varMode === "abs-prev") return s + Math.round(mag).toLocaleString("es-MX") + " mdd";
  if (cfg.varMode === "pp-prev") { const d = cfg.ppLong ? 1 : 2; return s + mag.toLocaleString("es-MX", { minimumFractionDigits: d, maximumFractionDigits: d }) + (cfg.ppLong ? " puntos porcentuales" : " pp"); }
  if (cfg.varFmt === "emoe" || cfg.varFmt === "pts" || cfg.unit === "puntos") return s + mag.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " puntos";
  return s + mag.toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%";
}

function varAt(ind, cfg, vals, idx) {
  if (idx < 0) return null;
  if (cfg.varCol != null) { const raw = valAt(ind, idx, cfg.varCol); if (raw == null) return null; return cfg.varFmt === "pct-frac" ? raw * 100 : raw; }
  const a = vals[idx];
  const lag = ind.frecuencia === "Trimestral" ? 4 : 12;
  if (cfg.varMode === "pct-yoy") { const b = vals[idx - lag]; if (a == null || b == null || b === 0) { const p = vals[idx - 1]; return (a == null || p == null || p === 0) ? null : (a - p) / Math.abs(p) * 100; } return (a - b) / Math.abs(b) * 100; }
  if (cfg.varMode === "pct-prev") { const b = vals[idx - 1]; if (a == null || b == null || b === 0) return null; return (a - b) / Math.abs(b) * 100; }
  if (cfg.varMode === "pp-prev") { const b = vals[idx - 1]; if (a == null || b == null) return null; let d = a - b; if (cfg.valFmt === "pct-frac") d *= 100; return d; }
  if (cfg.varMode === "abs-prev") { const b = vals[idx - 1]; if (a == null || b == null) return null; return a - b; }
  return null;
}

// Variación anual (u otra secundaria, p. ej. trimestral para PIB) para la matriz.
// Devuelve {text,pos,mag,label} o null si no es aplicable/insuficiente historia.
export function annualVar(ind, k) {
  // El saldo puede cambiar de signo: no se expresa como crecimiento porcentual.
  if (ind.key === "BCMM") return null;
  if (ind.key === "DESOCUP") return null;
  const cfg = KPICFG[ind.key];
  // Si hay una columna oficial (yoyCol), se usa directamente.
  if (cfg.yoyCol != null) {
    const raw = valAt(ind, k.lastI, cfg.yoyCol);
    if (raw == null) return null;
    const mag = cfg.yoyFmt === "pct-frac" ? raw * 100 : raw;
    let text = (raw > 0 ? "+" : "") + fmtVal(raw, cfg.yoyFmt);
    if (cfg.unit) text += " " + cfg.unit;
    if (ind.key === "SIC") text = sicPoints(raw);
    return {
      mag,
      pos: raw >= 0,
      text,
      label: cfg.yoyLabel || "Var. anual",
    };
  }
  // No se calcula variación anual del nivel cuando: (a) el valor ya es una tasa,
  // (b) la variación primaria ya es interanual (evita duplicar), o
  // (c) la interanual del saldo no tiene lectura económica clara.
  if (["INPC", "INPP", "TASA", "DESOCUP", "IED", "BALANZA", "IOAE", "IMOAM"].includes(ind.key)) return null;
  const vals = k.series;
  const lag = ind.frecuencia === "Trimestral" ? 4 : 12;
  const cur = vals[k.lastI];
  const base = vals[k.lastI - lag];
  if (cur == null || base == null || base === 0) return null;
  const d = (cur - base) / Math.abs(base) * 100;
  return { mag: d, pos: d >= 0, text: (d >= 0 ? "+" : "") + d.toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%", label: "Var. anual" };
}

// Genera 2-3 bullets de análisis determinista, auditables.
export function analysis(ind, k) {
  if (ind.key === "REMESAS") {
    const [monthly, annual, total, growth] = ind.observations[k.lastI].values;
    const change = (value, base) => value == null ? "." : ", con una variación de " + fmtVal(value,"pct-frac") + " frente " + base + ".";
    const money = v => proseVal(ind, v);
    const result = [`En ${perLong(k.ultimoP)}, México recibió ${money(monthly)} en remesas` + change(annual,"al mismo mes del año anterior")];
    if (total != null) result.push("El acumulado del año hasta ese mes fue de " + money(total) + change(growth,"a igual periodo del año anterior"));
    result.push(`En la serie mensual, el máximo fue de ${money(k.maxRaw)} (${perLong(k.maxP)}) y el mínimo de ${money(k.minRaw)} (${perLong(k.minP)}).`);
    return result;
  }
  if (ind.key === "IED" && ind.data_variant === "originalmente_publicadas") return ind.metrics?.resumen || [];
  if (ind.key === "IMOAM") {
    const v = ind.observations[k.lastI].values;
    return [`En ${enFrase(k.periods[k.lastI])}, el IMOAM estima un índice de ${fmtVal(v[0], "idx")} puntos y una variación anual de ${fmtVal(v[3], "pct-frac")}.`, `El intervalo de confianza al 95% de la variación anual va de ${fmtVal(v[4], "pct-frac")} a ${fmtVal(v[5], "pct-frac")}.`, "Estimación experimental con cifras originales; anticipa el IMAI manufacturero y está sujeta a incertidumbre. No representa crecimiento mensual desestacionalizado."];
  }
  if (ind.key === "DESOCUP") {
    if (k && k.analysis) return k.analysis;
    const kk = computeDesocupKPI(ind);
    return kk ? kk.analysis : [];
  }
  if (ind.key === "SIC") {
    const bullets = [];
    for (const [name, item] of [["Coincidente", k?.coincidente], ["Adelantado", k?.adelantado]]) {
      if (item?.valor == null) continue;
      const d = item.difMensual;
      const movement = d == null ? "La diferencia mensual no está disponible."
        : d === 0 ? "Se mantuvo sin cambio respecto al mes anterior."
        : Math.abs(d) < 0.005 ? "La diferencia mensual fue inferior a 0.005 puntos en valor absoluto."
        : (d > 0 ? "Aumentó " : "Disminuyó ") + fmtVal(Math.abs(d), "pts") + " respecto al mes anterior.";
      const level = fmtVal(item.valor, "emoe");
      const pos = level === "100.00" ? "en" : item.valor > 100 ? "por encima de" : "por debajo de";
      bullets.push(`En ${enFrase(item.periodo)}, el Indicador ${name} se ubicó en ${level} puntos, ${pos} su tendencia de largo plazo (100 puntos). ${movement}`);
    }
    return bullets;
  }
  const cfg = KPICFG[ind.key];
  const valid = k.series.filter((v) => v != null);
  const promedio = valid.reduce((a, b) => a + b, 0) / valid.length;
  const curVar = k.varMag;
  const prevVar = varAt(ind, cfg, k.series, k.lastI - 1);
  const prevP = k.periods[k.lastI - 1];
  const aMag = Math.abs(curVar || 0);
  const g = cfg.vg;
  const magAdj = (cfg.grupo === "balanza" || cfg.grupo === "inpc" || cfg.grupo === "desoc" || cfg.grupo === "fx" || cfg.grupo === "tasa") ? ""
    : (aMag < 0.5 ? "marginal" : (aMag < 1.5 ? (g === "m" ? "moderado" : "moderada") : (aMag < 4 ? (g === "m" ? "sólido" : "sólida") : (g === "m" ? "elevado" : "elevada"))));
  const ORIG = ["PIB", "PIBSEC", "IGAE", "EMIM"].includes(ind.key);
  const big = prevVar != null ? Math.abs(curVar - prevVar) : aMag;
  let trend = "";
  if (cfg.grupo === "growth") {
    if (curVar < 0) trend = (aMag >= 1 ? "una marcada" : "una") + " contracción";
    else if (prevVar != null && curVar < prevVar - 0.05) trend = (big >= 1 ? "una marcada" : "una ligera") + " desaceleración";
    else if (prevVar != null && curVar > prevVar + 0.05) trend = (big >= 1 ? "una marcada" : "una ligera") + " aceleración";
    else trend = "un ritmo de expansión estable";
  } else if (cfg.grupo === "desoc") {
    if (curVar > 0.001) trend = (aMag >= 0.3 ? "un marcado" : "un ligero") + " repunte del desempleo";
    else if (curVar < -0.001) trend = (aMag >= 0.3 ? "un marcado" : "un ligero") + " descenso del desempleo";
    else trend = "estabilidad en el mercado laboral";
  } else if (cfg.grupo === "inpc") {
    if (curVar > 0.001) trend = (aMag >= 0.3 ? "un marcado" : "un ligero") + " repunte inflacionario";
    else if (curVar < -0.001) trend = (aMag >= 0.3 ? "una marcada" : "una ligera") + " moderación de la inflación";
    else trend = "estabilidad en los precios";
  } else if (cfg.grupo === "balanza") {
    if (curVar > 0) trend = "una mejora del saldo comercial";
    else if (curVar < 0) trend = "un deterioro del saldo comercial";
    else trend = "un saldo prácticamente estable";
  } else if (cfg.grupo === "fx") {
    if (curVar > 0.05) trend = "una depreciación del peso";
    else if (curVar < -0.05) trend = "una apreciación del peso";
    else trend = "estabilidad cambiaria";
  } else if (cfg.grupo === "tasa") {
    if (curVar > 0.001) trend = "un alza en la tasa de referencia";
    else if (curVar < -0.001) trend = "un recorte en la tasa de referencia";
    else trend = "una tasa de referencia sin cambios";
  }
  const sameRound = proseVal(ind, k.ultimoRaw) === proseVal(ind, promedio);
  const avgPhrase = sameRound ? "en línea con el promedio del periodo mostrado" : ((k.ultimoRaw > promedio ? "por encima" : "por debajo") + " del promedio del periodo mostrado");
  const art = cfg.vg === "m" ? "un" : "una";
  const prevClause = (prevVar != null && cfg.grupo !== "balanza") ? ` respecto ${respFrase(prevP)} (${varValFmt(prevVar, cfg)})` : (prevVar != null ? ` respecto ${respFrase(prevP)}` : "");

  // La serie original con lectura por grupo aporta el matiz en la 2ª frase;
  // se omite el adjetivo aquí para no duplicarlo.
  const skelMagAdj = (cfg.grupo === "growth" && ORIG) ? "" : magAdj;
  let b1 = `En ${enFrase(k.ultimoP)}, ${cfg.art} ${cfg.noun} se ubicó en ${proseVal(ind, k.ultimoRaw)}${cfg.ctx}, con ${art} ${cfg.vw}${skelMagAdj ? " " + skelMagAdj : ""} de ${varValFmt(curVar, cfg)} ${cfg.comp}.`;
  // Segunda frase de b1: lectura prudente por grupo (sin adjetivos de tendencia
  // automatizados; advierte sobre la serie original cuando corresponde).
  let read;
  if (cfg.grupo === "growth" && ORIG) {
    if (ind.frecuencia === "Trimestral") {
      const label = cfg.varLabel.toLowerCase().includes("anual") ? "crecimiento anual" : "variación trimestral";
      read = `El ${label} fue ${magAdj || "marginal"}. La comparación entre trimestres debe considerar el comportamiento estacional de la serie original.`;
    } else {
      const verb = curVar == null ? "se mantuvo sin cambio" : (curVar > 0.05 ? "aumentó" : (curVar < -0.05 ? "disminuyó" : "se mantuvo prácticamente sin cambio"));
      read = `La variación mensual publicada por el INEGI muestra que el indicador ${verb} respecto del mes previo. El nivel mostrado es la serie original; la variación mensual se calcula sobre cifras desestacionalizadas.`;
    }
  } else if (cfg.grupo === "inpc") {
    const verb = curVar == null ? "se mantuvo" : (curVar > 0.001 ? "aumentó" : (curVar < -0.001 ? "disminuyó" : "no cambió"));
    const noun = ind.key === "INPP" ? "La variación anual de precios productor" : "La inflación anual";
    read = `${noun} ${verb} respecto del mes previo. Se ubicó ${avgPhrase} (${proseVal(ind, promedio)}).`;
  } else {
    read = `Este resultado refleja ${trend}${prevClause}, y deja al indicador ${avgPhrase} de ${proseVal(ind, promedio)}.`;
  }
  b1 += " " + read;

  const tail = valid.slice(-4);
  let dir = "lateral";
  if (tail.length >= 2) { const ch = tail[tail.length - 1] - tail[0], rel = Math.abs(ch) / (Math.abs(tail[0]) || 1); if (rel >= 0.01) dir = ch > 0 ? "ascendente" : "descendente"; }
  const posAvg = k.ultimoRaw > promedio ? "por encima del promedio del periodo mostrado" : (k.ultimoRaw < promedio ? "por debajo del promedio del periodo mostrado" : "en línea con el promedio del periodo mostrado");
  const extremo = k.ultimoRaw === k.maxRaw ? " y fue el registro más alto de la serie mostrada" : (k.ultimoRaw === k.minRaw ? " y fue el registro más bajo de la serie mostrada" : "");
  let cmp = "";
  if (tail.length >= 2) {
    cmp = dir === "lateral" ? " El último dato se mantuvo cercano al del inicio del periodo mostrado."
      : (dir === "ascendente" ? " El último dato fue superior al del inicio del periodo mostrado."
        : " El último dato fue inferior al del inicio del periodo mostrado.");
  }
  let b2 = `A lo largo de la serie mostrada, el indicador osciló entre un máximo de ${proseVal(ind, k.maxRaw)} (${perLong(k.maxP)}) y un mínimo de ${proseVal(ind, k.minRaw)} (${perLong(k.minP)}). El resultado más reciente se ubicó ${posAvg}${extremo}.${cmp}`;
  if (ORIG && dir !== "lateral") b2 += " Esta comparación se realiza sobre la serie original, que incorpora efectos estacionales.";

  let extra = "";
  if (ind.key === "INPC") {
    const lvl = k.ultimoRaw;
    extra = lvl > 4 ? " En este nivel, la inflación se mantiene por encima del límite superior del objetivo del Banco de México (3 % ±1 punto), lo que limita el margen para relajar la política monetaria."
      : (lvl >= 2 ? " Con ello, la inflación se mantiene dentro del intervalo de variabilidad del Banco de México (3 % ±1 punto), aunque todavía por encima de la meta puntual de 3 %."
        : " Este nivel se sitúa por debajo de la meta de 3 % del Banco de México.");
  } else if (ind.key === "IED") {
    const ac = ind.metrics?.acumulado || {};
    const fl = ind.metrics?.flujo_trimestral || {};
    const corte = ac.periodo || "—";
    const acVal = ac.valor;
    const flVal = fl.valor;
    const acVar = ac.variacion_anual_pct;
    const flVar = fl.variacion_anual_pct;
    const lastAc = (ind.observations_acumulado || []).slice(-1)[0] || {};
    const anio = lastAc.period || ac.periodo?.split(" ")?.pop() || "2026";
    extra = ` Entre ${corte.toLowerCase()} de ${anio}, la IED acumulada fue de ${fmtVal(acVal, "usd")} mdd${acVar != null ? ", " + (acVar >= 0 ? "+" : "") + (acVar * 100).toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "% mayor que" : ", comparable a"} el mismo periodo del año anterior.`;
    if (flVal != null) {
      extra += ` Durante el ${fl.periodo || "trimestre más reciente"}, el flujo trimestral fue de ${fmtVal(flVal, "usd")} mdd${flVar != null ? " (" + (flVar >= 0 ? "+" : "") + (flVar * 100).toLocaleString("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "% anual)" : ""}.`;
    }
    const compAcum = ind.metrics?.componentes_acumulado || {};
    const comps = [["nuevas inversiones", compAcum["Nuevas inversiones"]], ["reinversión de utilidades", compAcum["Reinversión de utilidades"]], ["cuentas entre compañías", compAcum["Cuentas entre compañías"]]].filter((c) => c[1] != null);
    if (comps.length) {
      comps.sort((a, b) => b[1] - a[1]);
      const dom = comps[0], share = acVal ? Math.round(dom[1] / acVal * 100) : 0;
      extra += ` En su composición, el rubro predominante fue ${dom[0]} (≈${share}% del total), lo que ${dom[0] === "reinversión de utilidades" ? "refleja sobre todo la permanencia de capital ya instalado más que la llegada de proyectos nuevos" : "apunta a la captación de capital fresco"}.`;
    }
  } else if (ind.key === "BALANZA") {
    const sup = k.ultimoRaw >= 0;
    extra = ` El saldo del último mes corresponde a un ${sup ? "superávit comercial, con exportaciones por encima de las importaciones" : "déficit comercial, con importaciones por encima de las exportaciones"}.`;
  } else if (ind.key === "DESOCUP") {
    extra = " La tasa se mantiene en niveles históricamente bajos para la economía mexicana. Su lectura debe acompañarse de la población ocupada y de las condiciones de informalidad, que la tasa de desocupación por sí sola no captura.";
  }
  return [b1, b2 + extra];
}
