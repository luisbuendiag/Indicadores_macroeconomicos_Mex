import {test} from 'node:test';
import assert from 'node:assert/strict';
import {weekCDMX,sameNote} from '../assets/js/calendar.js';
import {comparisonRoute,ventana} from '../assets/js/fichas-mundiales.mjs';
import {monthly} from '../assets/js/series-se.mjs';

test("Semana civil de CDMX cruza diciembre sin adelantar el lunes",()=>{
 assert.deepEqual(weekCDMX(new Date("2027-01-04T05:59Z")),["2026-12-28","2027-01-03"]);
 assert.deepEqual(weekCDMX(new Date("2027-01-04T06:00Z")),["2027-01-04","2027-01-10"]);
});
test("Solo hay nota para la misma edición",()=>{
 const ev={fecha_publicacion:"hoy",periodo_referencia:"Octubre"};
 const ind={fecha_publicacion_oficial:"hoy",periodo_referencia_oficial:"Octubre",url_nota_individual:"x.docx",nota:{available:true,status:"vigente",path:"x.docx"}};
 assert.ok(sameNote(ev,ind));
 assert.ok(!sameNote({...ev,periodo_referencia:"Agosto"},ind));
 assert.ok(!sameNote({...ev,raw:{solo_agenda:true}},ind));
});
test("Enlaces de dos a cuatro socios y 24 tasas con 36 niveles",()=>{
 const months=ventana("2026-10",36);
 const mensual=Object.fromEntries(months.map((m,i)=>[m,{X:i+1,M:10}]));
 const data={paises:{USA:{mensual}}};
 assert.equal(months.slice(-24).filter(m=>Number.isFinite(monthly(data,"USA",m,"anual"))).length,24);
 assert.equal(comparisonRoute(["USA","CAN"],"anual","2026-01"),"cmp-USA-CAN~anual~2026-01");
 assert.equal(comparisonRoute(["USA","CAN","JPN","BRA"],"saldo","2026-00"),"cmp-USA-CAN-JPN-BRA");
 assert.equal(comparisonRoute(["CAN"],"saldo","2026-01"),"cmp-CAN");
 mensual[months[0]]={X:0,M:0};
 assert.equal(monthly(data,"USA",months[12],"anual"),null);
});
