import { test } from "node:test";
import assert from "node:assert/strict";
import { unzipSync, strFromU8 } from "../assets/vendor/fflate/fflate.mjs";
import { estados, socios, libro } from "../assets/js/comparacion-excel.mjs";

test("Excel estatal conserva orden, cero, porcentajes, faltantes y texto literal", async () => {
  const data = { actualizado:"2026-12-01", nacional:{ITAEE:{valor:-2}},
    entidades:[{clave:"01",nombre:"=A&B",ind:{ITAEE:{valor:0}}},{clave:"02",nombre:"B"}] };
  const m = estados(data,["02","01"],[{clave:"ITAEE",nombre:"Actividad",periodo:"2T",fuente:"INEGI",medida:"Anual"}]);
  assert.deepEqual(m.cols,["B","=A&B","Nacional"]);
  const xml = strFromU8(unzipSync(await libro(m))["xl/worksheets/sheet1.xml"]);
  assert.match(xml,/=A&amp;B/);
  assert.match(xml,/Sin dato/);
  assert.match(xml,/<v>0<\/v>/);
  assert.match(xml,/<v>-0.02<\/v>/);
  assert.doesNotMatch(xml,/<f>/);
});

test("Comercio en miles pasa a millones, IED conserva millones y reserva", () => {
  const R = {filas:[{},{}],porIso:{AAA:{nombre:"A"},BBB:{nombre:"B"}},fin:"2026-09"};
  const m = socios(R,["AAA","BBB"],[
    {clave:"B",nombre:"Saldo",celdas:[{valor:-1200},{valor:0}]},
    {clave:"IED",nombre:"IED",celdas:[{valor:1.2},{valor:null,texto:"Confidencial"}]}
  ],[{tramo:"ene–sep"},null],"12 meses","Banxico");
  assert.deepEqual(m.rows[0].slice(3),[-1.2,0]);
  assert.deepEqual(m.rows[1].slice(1),["ene–sep","mdd",1.2,"Confidencial"]);
});

test("IED identifica el periodo comparable y exporta porcentajes numéricos sin ruido", async () => {
  const R = {filas:[{},{}],porIso:{AAA:{nombre:"A"},BBB:{nombre:"B"}},fin:"2026-09"};
  const m = socios(R,["AAA","BBB"],[
    {clave:"IED",nombre:"IED",celdas:[{valor:12.345678},{valor:null,texto:"Confidencial"}]}
  ],[{tramo:"ene–sep 2026",variacion:-0.7},null],"12 meses","Banxico");
  const row = m.rows.find(r => r[0] === "IED · variación vs. mismo periodo del año anterior");
  assert.equal(row[1],"ene–sep 2026");
  const xml = strFromU8(unzipSync(await libro(m))["xl/worksheets/sheet1.xml"]);
  assert.match(xml,/<v>-0.007<\/v>/);
  assert.match(xml,/<v>12.345678<\/v>/);
  assert.match(xml,/Confidencial/);
});
