import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const url = "http://127.0.0.1:8117/";
const browser = await chromium.launch({channel:"chrome",headless:true});
const entities = JSON.parse(readFileSync("data/estados.json")).entidades;
const issues = new Set();
try {
  for (const width of [390,1440]) {
    const page = await browser.newPage({viewport:{width,height:900}});
    page.setDefaultTimeout(12000);
    let history = 0, fail = false;
    page.on("pageerror", e => issues.add(e.message));
    await page.route("**/*", r => {
      const u = r.request().url();
      if(u.endsWith("historial.json.gz")) history++;
      if(u.endsWith("echarts.min.js")) return fail ? r.abort() : r.fulfill({path:"node_modules/echarts/dist/echarts.min.js"});
      return u.startsWith(url) ? r.continue() : r.abort();
    });
    const audit = async scope => {
      const problems = await page.evaluate(async selector => {
        const result = await axe.run(document.querySelector(selector), {runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}});
        return result.violations.map(v=>[v.id,v.nodes.length,v.nodes[0].target,v.nodes[0].failureSummary]);
      },scope);
      console.log(width,scope,JSON.stringify(problems));
      for (const problem of problems) issues.add(problem[0]+" "+scope);
    };
    const check = async k => {
      if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1)) issues.add("Ancho "+width+" "+k);
    };
    const go = async k => {await page.evaluate(k=>location.hash=k,k);};
    await page.goto(url);
    await page.waitForSelector(".rg-hero");
    await page.addScriptTag({path:"node_modules/axe-core/axe.min.js"});
    const search = page.locator("#indicator-search input");
    await search.fill("inflacion");
    for (const [key, label] of [["ArrowDown","INPC · Índice Nacional de Precios al Consumidor"],
                                 ["ArrowDown","INPP · Índice Nacional de Precios Productor"],
                                 ["ArrowUp","INPC · Índice Nacional de Precios al Consumidor"]]) {
      await search.press(key);
      const option = page.locator('#search-options [aria-selected="true"]');
      assert.equal(await option.locator("span").textContent(),label);
      assert.equal(await option.getAttribute("id"),await search.getAttribute("aria-activedescendant"));
      assert.ok(await search.evaluate(n => n === document.activeElement));
      await check(label);
    }
    await search.press("Escape");
    assert.equal(await search.getAttribute("aria-expanded"),"false");
    await search.fill("");
    await go("TASA");
    await page.waitForSelector(".tasa-decisiones tbody td");
    if (width===390) assert.equal(await page.locator(".tasa-decisiones td").first().evaluate(n=>getComputedStyle(n).whiteSpace),"nowrap");
    await check("TASA");
    await go("estatal");
    const sort = page.locator(".pe-sort");
    await sort.waitFor();
    for (const direction of ["descending","ascending"]) {
      await sort.press("Enter");
      assert.equal(await sort.evaluate(n=>n.parentElement.getAttribute("aria-sort")),direction);
      assert.ok(await sort.evaluate(n=>n===document.activeElement));
      const places=await page.locator(".pe-table tbody tr td:first-child").allTextContents();
      const ranks=places.map(v=>parseInt(v)).filter(Number.isFinite);
      assert.deepEqual(ranks,[...ranks].sort((a,b)=>direction==="ascending"?a-b:b-a));
    }
    for (const e of entities) {
      await go("estatal-"+e.clave);
      await page.waitForFunction(name=>document.querySelector(".pe-f-name")?.textContent===name,e.nombre);
      await page.waitForSelector(".se-shape[viewBox]");
      const detalle = page.locator(".pe-programas-detalle");
      await detalle.locator("summary").press("Enter");
      assert.equal(await detalle.locator("tbody tr").count(),3);
      assert.ok(await detalle.locator("table").isVisible());
      assert.match(await page.locator(".pe-programas").innerText(),/2025/);
      await check(e.clave);
    }
    console.log(width,"32 fichas",Array.from(issues));
    await audit(".pe-root");
    for (const [route,scope] of [["estatal-cmp-01-02-03-04",".pe-root"],["mundial-cmp-USA-CAN-CHN-JPN",".pm-root"]]) {
      await go(route);
      const select = page.locator(scope+" .se-series select").first();
      await select.waitFor();
      await select.focus();
      await page.keyboard.press("ArrowDown");
      assert.equal(await select.evaluate(n=>n.selectedIndex),1);
      await page.keyboard.press("Tab");
      for(let i=0;i<await select.locator("option").count();i++) await select.selectOption({index:i});
      await check(route);
      await audit(scope);
      const download = page.waitForEvent("download");
      await page.locator(scope+" button").filter({hasText:/Excel/}).first().click();
      console.log(width,(await download).suggestedFilename());
    }
    assert.equal(history,0);
    await go("mundial-USA");
    await page.waitForSelector(".pm-root .pm-chip");
    await go("mundial-CAN");
    await page.waitForFunction(()=>document.querySelector(".pm-root")?.textContent.includes("Canadá"));
    assert.equal(history,1);
    await audit(".pm-root");
    await go("PIB");
    await page.waitForSelector("#chart-PIB canvas");
    await go("panorama");
    await page.waitForSelector(".rg-hero");
    await go("PIB");
    await page.waitForSelector("#chart-PIB canvas");
    assert.equal(await page.locator("#chart-PIB canvas").count(),1);
    fail=true;
    await page.goto(url+"?directa=1#PIB");
    await page.waitForSelector(".chart-warning");
    await go("panorama");
    await page.waitForSelector(".rg-hero");
    console.log(width,"Navegación completa",Array.from(issues));
    await page.close();
  }
  // Misma red, caché desactivada y DOM idéntico. La referencia fuerza la base completa.
  for (const variant of ["ligera","completa","desfasada"]) {
    const page=await browser.newPage({viewport:{width:390,height:844}});
    const session=await page.context().newCDPSession(page);
    await session.send("Network.enable");
    await session.send("Network.setCacheDisabled",{cacheDisabled:true});
    await session.send("Network.emulateNetworkConditions",{offline:false,latency:80,
      downloadThroughput:1000000,uploadThroughput:250000,connectionType:"cellular4g"});
    let requests=0;
    await page.route("**/*", r=>{
      const u=r.request().url();
      if(!u.startsWith(url)) return r.abort();
      if(u.endsWith("/indicadores.json")) requests++;
      if(u.endsWith("/portada.json") && variant!=="ligera")
        return r.fulfill({status:variant==="completa"?404:200,json:{manifest_date:"otra edición"}});
      return r.continue();
    });
    await page.goto(url,{waitUntil:"domcontentloaded"});
    await page.waitForSelector(".rg-hero");
    const ms=await page.evaluate(()=>Math.round(performance.now()));
    assert.equal(requests,variant==="ligera"?0:1);
    const signature = await page.locator("#view-panorama").innerText();
    if (variant==="ligera") globalThis.previewText=signature;
    else assert.equal(signature===globalThis.previewText,true,"Contenido de la portada");
    console.log("Medición",variant,ms,"ms");
    await page.close();
  }
  assert.deepEqual([...issues],[]);
} finally {await browser.close();}
