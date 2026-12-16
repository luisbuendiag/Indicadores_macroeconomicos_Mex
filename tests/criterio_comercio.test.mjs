import {test} from "node:test";
import assert from "node:assert/strict";
import {criterioComercio} from "../assets/js/fichas-mundiales.mjs";

test("La nota sigue los meses visibles y conserva los ceros",()=>{
  const s={"2001-11":{X:null},"2001-12":{X:0},"2002-01":{X:100}};
  assert.match(criterioComercio(s),/comprador hasta 2001 y país de destino desde 2002/);
  assert.doesNotMatch(criterioComercio(s,["2001-12"]),/destino/);
  assert.doesNotMatch(criterioComercio(s,["2001-11","2002-01"]),/comprador/);
  assert.match(criterioComercio(s,["2001-11"]),/país de origen/);
});
