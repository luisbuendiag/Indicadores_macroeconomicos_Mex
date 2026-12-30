const palette = ["#145447","#821c40","#79540c","#294d78"];
const shapes = ["●","◆","▲","■"];
const fmt = new Intl.NumberFormat("es-MX",{maximumFractionDigits:2});
const finite = Number.isFinite;

export function monthly(trade, iso, month, mode) {
  const row = trade.paises[iso]?.mensual;
  const total = d => finite(d?.X) && finite(d.M) ? d.X + d.M : null;
  const cur = row?.[month], value = total(cur);
  if (value == null) return null;
  if (mode === "saldo") return (cur.X-cur.M)/1000;
  if (mode === "monto") return value/1000;
  const base = mode === "peso" ? total(trade.total_mexico[month])
    : total(row[Number(month.slice(0,4))-1 + month.slice(4)]);
  return base > 0 ? 100*(value/base - (mode === "peso" ? 0 : 1)) : null;
}

function svg(tag,attrs) {
  const n = document.createElementNS("http://www.w3.org/2000/svg",tag);
  for (const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
  return n;
}

// Se conservan los símbolos de las selecciones que permanecen en pantalla.
export function identities() {
  const ids = new Map();
  return keys => {
    for (const k of ids.keys()) if (!keys.includes(k)) ids.delete(k);
    for (const k of keys) if (!ids.has(k))
      ids.set(k, shapes.findIndex((_,i)=>![...ids.values()].includes(i)));
    return keys.map(k=>ids.get(k));
  };
}

export function plot(h,names,ids,options,read,prefs={}) {
  const picker = h("select",{"aria-label":"Medida de comparación"},
    ...options.map(([v,label])=>h("option",{value:v},label)));
  if(options.some(([k])=>k===prefs.measure)) picker.value=prefs.measure;
  const body = h("div",{});
  const box = h("section",{class:"se-series"},h("label",{},"Comparar por ",picker),body);
  function draw() {
    const {periods,rows,unit,note,bar,formatValue} = read(picker.value);
    const valid = rows.flat().filter(finite);
    const low = Math.min(0,...valid), high = Math.max(0,...valid);
    const y = v => 145-125*(v-low)/(high-low || 1);
    const x = i => 56+348*i/Math.max(1,periods.length-1);
    const graph = svg("svg",{viewBox:"0 0 420 170","aria-hidden":"true"});
    graph.append(svg("line",{x1:50,x2:415,y1:y(0),y2:y(0),stroke:"#798984"}));
    const marker = i => h("span",{style:"color:"+palette[ids[i]],"aria-hidden":"true"},shapes[ids[i]]+" ");
    const value = v => finite(v) ? (formatValue ? formatValue(v) : fmt.format(v)) : v ?? "Sin dato";
    const selector = h("select",{"aria-label":"Periodo"},
      ...periods.map(p=>h("option",{},p)));
    selector.selectedIndex = periods.includes(prefs.period)?periods.indexOf(prefs.period):periods.length-1;
    const legend = h("ul",{"aria-live":"polite"});
    const refresh = () => legend.replaceChildren(...rows.map((r,i)=>
      h("li",{},marker(i),names[i]," · ",h("b",{},value(r[selector.selectedIndex])))));
    const notify=()=>{prefs.period=periods[selector.selectedIndex];prefs.change?.(picker.value,prefs.period);};
    selector.onchange = ()=>{refresh();notify();};
    if(prefs.userChange) notify();
    refresh();
    if (bar) {
      const width = v => 100*(v-low)/(high-low||1);
      rows.forEach(([v],i)=>{
        if (!finite(v)) return;
        const style = "margin-left:"+Math.min(width(v),width(0))+"%;width:"+Math.abs(width(v)-width(0))+"%;background:"+palette[ids[i]];
        legend.children[i].append(h("div",{class:"se-track"},h("div",{style})));
      });
    } else {
      const tick = new Intl.NumberFormat("es-MX",{notation:"compact",maximumFractionDigits:1});
      for (const v of new Set([low,high])) {
        const label = svg("text",{x:48,y:y(v)+4,"text-anchor":"end","font-size":11});
        label.textContent = tick.format(v);
        graph.append(label);
      }
      rows.forEach((r,i)=>r.forEach((v,j)=>{
        if (!finite(v)) return;
        const color = palette[ids[i]];
        if (finite(r[j-1])) graph.append(svg("line",{x1:x(j-1),y1:y(r[j-1]),x2:x(j),y2:y(v),stroke:color,"stroke-width":2}));
        const point = svg("text",{x:x(j),y:y(v)+4,"text-anchor":"middle",fill:color,"font-size":12});
        point.textContent = shapes[ids[i]];
        graph.append(point);
      }));
      for (const j of new Set([0,periods.length-1])) {
        const label=svg("text",{x:j?415:5,y:166,"text-anchor":j?"end":"start","font-size":13});
        label.textContent=periods[j]; graph.append(label);
      }
    }
    body.replaceChildren(h("p",{},unit," · ",note),...(bar ? [periods[0]] :
      [graph,h("label",{},"Periodo ",selector)]),legend);
  }
  picker.onchange = ()=>{prefs.userChange=true;draw();};
  draw();
  return box;
}

export function workbook(model,trade,ied,keys,periods) {
  for (const [mode,label,unit] of [["monto","Comercio mensual","mdd"],["saldo","Saldo mensual","mdd"],
    ["peso","Participación mensual","%"],["anual","Cambio anual del comercio mensual","%"]]) {
    for (const month of periods)
      model.rows.push([label,month,unit,...keys.map(k=>monthly(trade,k,month,mode))]);
  }
  for (const y of ied?.revisada?.anios || [])
    model.rows.push(["IED anual revisada",String(y),"mdd",...keys.map(k=>annualInvestment(ied,k,y))]);
  if (ied?.revisada?.anios?.length) model.notes.push("IED anual revisada · SE, RNIE · corte "+ied.revisada.corte);
  return model;
}

export function annualInvestment(ied,k,y) {
  const cell = ied?.paises?.[k]?.anual?.[y];
  if (cell?.estado === "confidencial") return "Confidencial";
  return cell?.estado === "publicado" && finite(cell.mdd) ? cell.mdd : null;
}
