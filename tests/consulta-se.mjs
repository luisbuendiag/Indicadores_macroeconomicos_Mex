// Ejecutar tras python scripts/vistas_ligeras.py
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { monthly, annualInvestment, identities, workbook } from "../assets/js/series-se.mjs";
import { resumir } from "../assets/js/fichas-mundiales.mjs";
import { filasComparador } from "../assets/js/estatal.mjs";
import { buildResumen } from "../assets/js/resumen-general.mjs";
import { buildMonthlyComparison } from "../assets/js/comparador-mensual.mjs";
import { computeKPI, annualVar, analysis } from "../assets/js/metrics.js";

const read = path => JSON.parse(readFileSync(path));
const lite = read("data/portada.json").indicators, full = read("data/indicadores.json").indicators;
assert.deepEqual(Object.keys(lite),Object.keys(full));
for (const k in full) {
  const a=computeKPI(lite[k]), b=computeKPI(full[k]);
  for (const key of ["ultimoRaw","ultimoFmt","ultimoP","varMag","varText","assessment"])
    assert.deepEqual(a?.[key],b?.[key],k+" "+key);
}
const summary = data => JSON.stringify(buildResumen(data),(k,v)=>
  /^(lastI|series|periods|(min|max)(Raw|Fmt|P))$/.test(k) ? undefined : v instanceof Map ? [...v] : v);
assert.equal(summary(lite)===summary(full),true);
assert.deepEqual(buildMonthlyComparison(lite),buildMonthlyComparison(full));
const base=read("data/estados.json"), geo=read("assets/geo/mexico_estados.json");
assert.equal(base.entidades.length,32);
for (const e of base.entidades) {
  assert.ok(geo.estados[e.svg]);
  for (const f of filasComparador(base,[e.clave])) {
    assert.equal(f.celdas[0].lugar,e.ind[f.clave]?.lugar??null);
    assert.equal(f.celdas[0].valor,e.ind[f.clave]?.valor??null);
  }
}
const id=identities();
assert.deepEqual(id(["a","b","c"]),[0,1,2]);
assert.deepEqual(id(["b","c","d"]),[1,2,0]);
const trade=JSON.parse(gunzipSync(readFileSync("downloads/mundial/historial.json.gz")));
const small=read("data/socios.json"), R=resumir({comercio:small});
assert.deepEqual(R,resumir({comercio:trade}));
for (const iso in trade.paises) for(const m of R.meses) {
  for (const mode of ["saldo","monto","peso","anual"])
    assert.equal(monthly(trade,iso,m,mode),monthly(small,iso,m,mode));
  const d=trade.paises[iso].mensual[m];
  if(Number.isFinite(d?.X)&&Number.isFinite(d?.M))
    assert.equal(monthly(small,iso,m,"saldo"),(d.X-d.M)/1000);
}
const mock={paises:{A:{mensual:{"2025-01":{X:0,M:0},"2026-01":{X:3,M:1},"2026-02":{X:1}}}}};
assert.equal(monthly(mock,"A","2026-01","anual"),null);
assert.equal(monthly(mock,"A","2026-02","saldo"),null);
const ied={paises:{A:{anual:{1:{estado:"publicado",mdd:0},2:{estado:"confidencial"}}}}};
assert.deepEqual([1,2,3].map(y=>annualInvestment(ied,"A",y)),[0,"Confidencial",null]);
const x=workbook({rows:[],notes:[]},small,null,["USA","CAN"],R.meses);
assert.equal(x.rows.length,48);
console.log(Object.keys(full).length,"indicadores, 32 entidades,",Object.keys(trade.paises).length,"socios.");

for (const [delta, expected, dir] of [[0,"0.00","flat"],[-0.001409,"0.00","flat"],
    [0.00499,"0.00","flat"],[-0.005,"−0.01","down"],[0.005,"+0.01","up"],[null,null,"flat"]]) {
  const sic = {key:"SIC",observations:[
    {period:"Sep 26",values:[100.013461,100.66,delta,delta,-0.028,0.63]},
    {period:"Oct 26",values:[null,100.62058,null,null,-0.044286,0.46]}
  ]};
  const k = computeKPI(sic);
  assert.equal(k.varMag,delta);
  assert.equal(k.dir,dir);
  assert.equal(k.varText,expected == null ? "—" : expected+" puntos");
  assert.equal(k.coincidente.difMensualText,k.varText);
  assert.equal(k.adelantado.difMensualText,"−0.04 puntos");
  assert.equal(annualVar(sic,k)?.text ?? "—",k.varText);
  assert.doesNotMatch(analysis(sic,k)[0],/(Aumentó|Disminuyó) 0\.00/);
}

{
  const { fmtVal, perLong, periodToDate } = await import("../assets/js/format.js");
  assert.equal(perLong("Ene 80"),"enero de 1980");
  assert.equal(perLong("4T-99"),"cuarto trimestre de 1999");
  assert.equal(periodToDate("Feb 95").getFullYear(),1995);
  assert.equal(periodToDate("Ene 00").getFullYear(),2000);
  assert.equal(fmtVal(-.0001,"pct-frac"),"0.0%");
  assert.equal(fmtVal(-.001,"pct-frac"),"-0.1%");
  const rem = {key:"REMESAS", observations:[
    {period:"Feb 95",values:[248.0605,null,null,null]},
    {period:"Oct 26",values:[6068.6605,.06277,53255.2866,.02623]}
  ]};
  const lines = analysis(rem,computeKPI(rem));
  assert.ok(lines[0].includes("$6,069 millones de dólares") && lines[0].includes("6.3%"));
  assert.ok(lines[1].includes("$53,255 millones de dólares") && lines[1].includes("2.6%"));
}

{
  const { registros, ejercicio, mecanismos } = await import("../assets/js/cnge-2025.mjs");
  const { programasEstatales } = await import("../assets/js/programas-estatales.mjs");
  assert.equal(ejercicio,2025);
  const keys=Object.keys(registros).filter(k=>k!=="00");
  assert.equal(keys.length,32);
  assert.deepEqual(registros["00"],[1419,174916424374,99777526769,1028,1098,500]);
  assert.deepEqual(registros["00"].map((_,i)=>keys.reduce((s,k)=>s+(registros[k][i]??0),0)),registros["00"]);
  for(const k of [...keys,"00"]) {
    assert.equal(mecanismos[k].length,3);
    for(const [i,counts] of mecanismos[k].entries()){
      assert.equal(counts.length,5);
      assert.ok(counts.every(v=>Number.isInteger(v)&&v>=0));
      assert.equal(counts.reduce((a,b)=>a+b,0),registros[k][0]);
      assert.equal(counts[0],registros[k][i+3]);
      for(let j=0;j<5;j++)assert.equal(mecanismos["00"][i][j],keys.reduce((s,c)=>s+mecanismos[c][i][j],0));
    }
  }
  assert.deepEqual(programasEstatales("20").desglose[2].entidad,[0,0,0,0,86]);
  assert.deepEqual(programasEstatales("17").desglose[2].entidad,[18,0,0,0,48]);
  assert.equal(programasEstatales("00"),null);
  assert.match(programasEstatales("17").resumen,/66 programas.*no informó/);
  assert.equal(programasEstatales("17").filas[0][2],"100.0\u00a0%");
  assert.equal(programasEstatales("17").filas[0][3],"72.4\u00a0%");
}
