import test from "node:test";
import assert from "node:assert/strict";
import { productName } from "../assets/js/nombres-se.mjs";

test("No usar nombres de otro origen, extensión equivocada o rutas no incluidas", async () => {
  const before = globalThis.fetch;
  globalThis.fetch = async () => ({ok:true,json:async()=>({
    "downloads/a.xlsx":"SE_INPC_2026-11_01234567.xlsx",
    "downloads/b.pdf":"SE_INPC_2026-11_01234567.xlsx",
    "downloads/c.pdf":"../SE_roto_01234567.pdf"
  })});
  try {
    assert.equal(await productName("downloads/a.xlsx?v=1","a.xlsx"),"SE_INPC_2026-11_01234567.xlsx");
    for (const url of ["downloads/b.pdf","downloads/c.pdf","downloads/d.pdf","https://example.org/downloads/a.xlsx"]) {
      assert.equal(await productName(url,"original"),"original");
    }
  } finally { globalThis.fetch = before; }
});

test("Se actualiza la versión en la misma pestaña y se recupera tras un error", async () => {
  const before = globalThis.fetch;
  const path = "downloads/indicadores/IOAE/IOAE_datos.xlsx";
  const names = ["SE_IOAE_2026-11_1fcca58f.xlsx", "SE_IOAE_2026-11_fecd41b1.xlsx"];
  let i = 0;
  globalThis.fetch = async () => {
    if (i++ === 1) throw Error("offline");
    return {ok:true,json:async()=>({[path]: names[i === 1 ? 0 : 1]})};
  };
  try {
    assert.equal(await productName(path, "IOAE.xlsx"), names[0]);
    assert.equal(await productName(path, "IOAE.xlsx"), "IOAE.xlsx");
    assert.equal(await productName(path, "IOAE.xlsx"), names[1]);
  } finally { globalThis.fetch = before; }
});
