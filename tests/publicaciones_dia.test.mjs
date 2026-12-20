import test from "node:test";
import assert from "node:assert/strict";
import { dailyRows } from "../assets/js/publicaciones-dia.mjs";
const now = new Date("2026-12-12T05:59:00Z");
function fixture() {
  const event = {indicator:"IMAI",publication_confirmed:true,publication_date:"2026-12-11",reference_period:"Octubre de 2026"};
  const path = "downloads/indicadores/IMAI/nota/IMAI_nota.docx";
  const ind = {estado:"ACTUALIZADO",fecha_publicacion_oficial:"11 de diciembre de 2026",periodo_referencia_oficial:event.reference_period,
    metrics:{kpi:{ultimoRaw:0,ultimoFmt:"0.0",ultimoP:"Oct 26"}},
    url_nota_individual:path,nota:{path,periodo:"Oct 26",available:true,status:"vigente"}};
  return {data:{indicators:{IMAI:ind}},calendario:{events:[event,{...event}]}};
}
test("Medianoche en México y día sin publicaciones",()=>{
  const s=fixture();
  assert.equal(dailyRows(s,now).published.length,1);
  assert.deepEqual(dailyRows(s,new Date("2026-12-12T06:00Z")),{day:"2026-12-12",published:[],revisions:[],pending:false});
});
test("La agenda sola no prueba una publicación y se preservan revisiones",()=>{
  const s=fixture();
  s.calendario.events.forEach(e=>e.publication_confirmed=false);
  s.revisiones={ultimas:{IMAI:{n:2,edicion:now.toISOString()}}};
  assert.deepEqual(dailyRows(s,now),{day:"2026-12-11",published:[],revisions:["IMAI"],pending:true});
  s.calendario.events.forEach(e=>e.solo_agenda=true);
  assert.equal(dailyRows(s,now).pending,false);
});
test("Cero válido, nota anterior oculta y actualización parcial",()=>{
  const s=fixture();
  const ind=s.data.indicators.IMAI;
  ind.nota.periodo="Sep 26";
  const [row]=dailyRows(s,now).published;
  assert.equal(row.value,"0.0");
  assert.equal(row.note,null);
  ind.periodo_referencia_oficial="Septiembre de 2026";
  assert.equal(dailyRows(s,now).published.length,0);
});

test("El respaldo mensual admite el mismo mes sin de y exige fecha y confirmación",()=>{
  const s=fixture();
  const ind=s.data.indicators.IMAI;
  ind.periodo_referencia_oficial="Octubre 2026";
  assert.equal(dailyRows(s,now).published.length,1);
  for (const period of ["Octubre 2025","Octubre a diciembre 2026","Noviembre 2026"]) {
    ind.periodo_referencia_oficial=period;
    assert.equal(dailyRows(s,now).published.length,0);
  }
  ind.periodo_referencia_oficial="Octubre 2026";
  ind.fecha_publicacion_oficial=null;
  assert.equal(dailyRows(s,now).published.length,0);
  ind.fecha_publicacion_oficial="11 de diciembre de 2026";
  s.calendario.events.forEach(e=>e.publication_confirmed=false);
  assert.equal(dailyRows(s,now).published.length,0);
});

test("Una edición distinta no acredita la cifra aunque el periodo coincida",()=>{
  for(const field of ["folio","publication_bulletin","publication_sha256","source_sha256","note_sha256","publication_evidence_url"]){
    const state=fixture(), ind=state.data.indicators.IMAI;
    ind.numero_boletin="123/26";
    ind.url_boletin_oficial="https://www.inegi.org.mx/actual.pdf";
    ind.nota.sha256="a".repeat(64);
    ind.nota.source_sha256="b".repeat(64);
    state.calendario.events.forEach(e=>e[field]="otro");
    const model=dailyRows(state,now);
    assert.equal(model.published.length,0);
    assert.equal(model.pending,true);
  }
});
