import { productName } from "./nombres-se.mjs";
const base = "downloads/raiavl/RAIAVL.";
const series = ["Ventas internas","Producción","Exportaciones"];
const count = new Intl.NumberFormat("es-MX");
const annual = new Intl.NumberFormat("es-MX",{style:"percent",minimumFractionDigits:1,maximumFractionDigits:1,signDisplay:"exceptZero"});
const month = key => new Date(key+"-01T12:00:00Z").toLocaleDateString("es-MX",{month:"short",year:"numeric",timeZone:"UTC"});

async function download(btn,label,data,ext) {
  btn.disabled = true;
  try {
    const hash = data.sha256[ext];
    const response = await fetch(base+ext+"?v="+hash,{cache:"no-cache"});
    if (!response.ok) throw Error();
    const file = await response.blob();
    const actual = new Uint8Array(await crypto.subtle.digest("SHA-256",await file.arrayBuffer()));
    if (Array.from(actual,b=>b.toString(16).padStart(2,"0")).join("")!==hash) throw Error();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(file);
    a.download = await productName(base+ext, "SE_RAIAVL_"+data.periodo+"."+ext);
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    btn.textContent = label;
  } catch { btn.textContent = label+" · Reintentar"; }
  finally { btn.disabled = false; }
}

export function mountVehicles(grid,data,el,sparkline,openModal) {
  const rows = data?.filas;
  if (!grid.isConnected || !Array.isArray(rows) || rows.length!==24 ||
      rows.at(-1)[0]!==data.periodo || rows.some(r=>r.length!==7 || !r.slice(1).every(Number.isFinite))) return;
  const last=rows.at(-1);
  function detail() {
    const body=el("div",{},el("p",{},month(data.periodo)+" · Reporte mensual completo, cifras originales. Las ventas internas incluyen vehículos importados."));
    const nav=el("div",{class:"product-bar"});
    for (const [ext,label] of [["pdf","Nota PDF"],["xlsx","Excel"],["csv","CSV"]])
      nav.append(el("button",{type:"button",class:"btn btn-primary",onclick:e=>download(e.currentTarget,label,data,ext)},label));
    body.append(nav);
    const select=el("select",{"aria-label":"Serie de vehículos ligeros"},
      ...series.map((name,i)=>el("option",{value:String(i)},name)));
    const chart=el("div",{});
    function update() {
      const i=select.selectedIndex;
      const values=rows.map(r=>r[1+i]);
      const changes=rows.map(r=>r[4+i]);
      const table=el("table",{},el("thead",{},el("tr",{},...["Mes","Unidades","Var. anual"].map(t=>el("th",{scope:"col"},t)))));
      const list=el("tbody",{});
      rows.forEach((r,j)=>list.prepend(el("tr",{},el("th",{scope:"row"},month(r[0])),
        el("td",{},count.format(values[j])),el("td",{},annual.format(changes[j])))));
      table.append(list);
      chart.replaceChildren(el("p",{},month(rows[0][0])+" a "+month(data.periodo)),
        el("p",{},"Unidades"),sparkline({series:values}),el("p",{},"Variación anual"),sparkline({series:changes}),table);
    }
    select.onchange=update;
    body.append(select,chart,el("a",{href:"https://www.inegi.org.mx/datosprimarios/iavl/",class:"acceso-link"},"INEGI · RAIAVL"));
    update();
    openModal("Vehículos ligeros en México",body);
  }
  grid.append(el("button",{id:"raiavl-card",type:"button",class:"matrix-card",onclick:detail},
    el("div",{class:"mc-top"},el("div",{class:"mc-title"},"RAIAVL · Vehículos ligeros")),
    el("div",{class:"mc-eyebrow"},"Reporte mensual completo · "+month(data.periodo)),
    ...series.map((name,i)=>el("div",{class:"mc-name"},name+" · "+count.format(last[i+1])+" ("+annual.format(last[i+4])+" anual)")),
    el("div",{class:"mc-metric"},"Unidades · INEGI")));
}
