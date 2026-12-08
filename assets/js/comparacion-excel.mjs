// Los porcentajes de ambas bases vienen en puntos porcentuales.
const escala = (v, divisor) => Number.isFinite(v) ? v / divisor : v;
export function estados(data, sel, filas) {
  const ents = sel.map(k => data.entidades.find(e => e.clave === k));
  const rows = [], notes = ["Lugar entre 32 entidades, de mayor a menor. En desocupación, el primer lugar corresponde a la tasa más alta."];
  for (const f of filas) {
    const k = f.clave;
    const ds = [...ents.map(e => e.ind?.[k]), data.nacional?.[k]];
    const add = (label, unit, get) => {
      const values = ds.map(d => d && get(d));
      if (values.some(Number.isFinite) || !label)
        rows.push([label.includes("TIL1") ? "Informalidad laboral (TIL1)" : label.includes("mensual") ? "Inflación mensual (INPC)" : f.nombre + label, f.periodo, unit, ...values]);
    };
    const unit = ({ PIB:"Millones de pesos de 2018", ETEF:"mdd", IED:"mdd", IMSS:"Puestos", REMESAS:"mdd" })[k] || "%";
    add("", unit, d => d.valor);
    if (unit !== "%") {
      add(" · variación anual", "%", d => d.var);
      add(" · participación nacional", "%", d => d === data.nacional?.[k] ? "—" : d.part);
    }
    if (k === "IED") add(" · cambio anual", "mdd", d => d.cambio);
    if (k === "INPC") add(" · variación mensual", "%", d => d.variacion_mensual);
    if (k === "ENOE") add(" · informalidad laboral (TIL1)", "%", d => d.tasas?.["Informalidad laboral (TIL1)"]?.[0]);
    add(" · lugar", "Posición", d => d === data.nacional?.[k] ? "—" : d.lugar);
    notes.push(k + " · " + f.medida + " · " + f.fuente);
  }
  return { name:"estatal_"+sel.join("-")+"_"+data.actualizado.slice(0,10), title:"Comparación estatal",
    cols:[...ents.map(e => e.nombre), "Nacional"], rows, notes };
}

export function socios(R, sel, filas, modelos, periodo, fuente) {
  const fs = sel.map(k => R.porIso[k]);
  const rows = [], notes = [fuente + " · Variaciones frente a los 12 meses anteriores. Lugar entre " + R.filas.length + " economías con 12 meses completos."];
  for (const f of filas) {
    const add = (label, unit, values, fecha = periodo) => rows.push([label, fecha, unit, ...values]);
    if (f.clave === "ACU") {
      add(f.nombre,"Acuerdos",f.celdas.map(c => c.texto),"Vigentes");
      notes.push("Acuerdos comerciales · Secretaría de Economía.");
    } else if (f.clave === "IED") {
      const tramo = modelos.find(Boolean)?.tramo || f.nombre.split(", ")[1];
      add("IED en México","mdd",f.celdas.map(c => c.valor ?? c.texto),tramo);
      add("IED · variación vs. mismo periodo del año anterior","%",modelos.map(m => m?.variacion),tramo);
      add("IED · lugar como origen","Posición",modelos.map(m => m?.lugar),tramo);
      notes.push("IED · Secretaría de Economía, RNIE. Cifras originalmente publicadas desde enero. Lugar entre orígenes con inversión positiva.");
    } else {
      add(f.nombre,"mdd",f.celdas.map(c => escala(c.valor,1000)));
      if (f.clave !== "B") add(f.nombre+" · variación anual","%",fs.map(d => d["v"+f.clave]));
      if (f.clave === "T") {
        add("Participación en el comercio de México","%",fs.map(d => d.part));
        add("Lugar como socio comercial","Posición",fs.map(d => d.lugar));
      }
    }
  }
  return { name:"comercial_"+sel.join("-")+"_"+R.fin, title:"Socios comerciales de México", cols:fs.map(d => d.nombre), rows, notes };
}

const xml = s => String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const col = i => String.fromCharCode(65+i); // Hasta ocho columnas.
const ns = "http://schemas.openxmlformats.org/";
const main = ns+"spreadsheetml/2006/main", rel = ns+"officeDocument/2006/relationships";
const styles = `<styleSheet xmlns="${main}">
<numFmts count="2"><numFmt numFmtId="164" formatCode="#,##0.0#####"/><numFmt numFmtId="165" formatCode="0.00####%"/></numFmts>
<fonts count="2"><font><sz val="10"/><name val="Noto Sans"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Noto Sans"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF10312B"/></patternFill></fill></fills>
<borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="5">${[0,0,164,165,3].map((fmt,i)=>`<xf numFmtId="${fmt}" fontId="${i===1?1:0}" fillId="${i===1?2:0}" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>`).join("")}</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`;

export async function libro({title,cols,rows,notes}) {
  const {zipSync,strToU8} = await import("../vendor/fflate/fflate.mjs");
  const headers = ["Indicador","Periodo","Unidad",...cols], merges = [];
  const lines = [[title],headers,...rows,["Fuentes y criterios"],["mdd = millones de dólares. Sin dato y confidencial no equivalen a cero. El guion indica que no aplica o no hay cobertura."],...notes.map(n=>[n])];
  const body = lines.map((row,i)=>{
    const n=i+1, heading=i<2 || i===rows.length+2;
    if (row.length===1) merges.push(`<mergeCell ref="A${n}:${col(headers.length-1)}${n}"/>`);
    const cells=row.map((v,j)=>{
      const ref=col(j)+n;
      if (!Number.isFinite(v)) return `<c r="${ref}" s="${heading?1:0}" t="inlineStr"><is><t>${xml(v??"Sin dato")}</t></is></c>`;
      const pct=row[2]==="%";
      return `<c r="${ref}" s="${pct?3:["Posición","Puestos"].includes(row[2])?4:2}"><v>${pct?Number((v/100).toPrecision(15)):v}</v></c>`;
    }).join("");
    return `<row r="${n}" ht="${row[2]==="Acuerdos"?100:45}" customHeight="1">${cells}</row>`;
  }).join("");
  const widths=headers.map((_,i)=>`<col min="${i+1}" max="${i+1}" width="${i===0?42:24}" customWidth="1"/>`).join("");
  const links = items => `<Relationships xmlns="${ns}package/2006/relationships">${items.map(([type,path],i)=>`<Relationship Id="rId${i+1}" Type="${rel}/${type}" Target="${path}"/>`).join("")}</Relationships>`;
  const files = {
    "[Content_Types].xml":`<Types xmlns="${ns}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>${[["workbook","sheet.main"],["styles","styles"],["worksheets/sheet1","worksheet"]].map(([path,type])=>`<Override PartName="/xl/${path}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.${type}+xml"/>`).join("")}</Types>`,
    "_rels/.rels":links([["officeDocument","xl/workbook.xml"]]),
    "xl/workbook.xml":`<workbook xmlns="${main}" xmlns:r="${rel}"><sheets><sheet name="Comparación" sheetId="1" r:id="rId1"/></sheets></workbook>`,
    "xl/_rels/workbook.xml.rels":links([["worksheet","worksheets/sheet1.xml"],["styles","styles.xml"]]),
    "xl/styles.xml":styles,
    "xl/worksheets/sheet1.xml":`<worksheet xmlns="${main}"><sheetViews><sheetView workbookViewId="0"><pane xSplit="1" ySplit="2" topLeftCell="B3" activePane="bottomRight" state="frozen"/></sheetView></sheetViews><cols>${widths}</cols><sheetData>${body}</sheetData><mergeCells count="${merges.length}">${merges.join("")}</mergeCells></worksheet>`
  };
  return zipSync(Object.fromEntries(Object.entries(files).map(([k,v])=>[k,strToU8(v)])));
}

export function botonExcel(h, clase, modelo) {
  const label="Descargar comparación en Excel";
  return h("button",{type:"button",class:clase,onclick:async e=>{
    const btn=e.currentTarget;
    btn.disabled=true;
    try {
      const m=modelo(), a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([await libro(m)],{type:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}));
      a.download="Comparativo_"+m.name+".xlsx";
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),30000);
      btn.textContent=label;
    } catch {
      btn.textContent="Error de descarga · Reintentar";
    } finally { btn.disabled=false; }
  }},label);
}
