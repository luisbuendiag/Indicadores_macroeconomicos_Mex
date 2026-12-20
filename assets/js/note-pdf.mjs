// Local PDF export. The received bulletin and generated note stay in browser memory.
import {unzipSync,strFromU8} from '../vendor/fflate/fflate.mjs';
import {PDFDocument} from '../vendor/pdf-lib/pdf-lib.mjs';
const W='http://schemas.openxmlformats.org/wordprocessingml/2006/main';
const R='http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const children=(n,name)=>Array.from(n.children||[]).filter(c=>c.localName===name);
const descendants=(n,name)=>Array.from(n.getElementsByTagNameNS(W,name));
const attr=(n,name)=>n?.getAttributeNS(W,name);
const parse=b=>new DOMParser().parseFromString(strFromU8(b),'application/xml');
const text=n=>descendants(n,'t').map(t=>t.textContent).join('');
async function image(bytes,type='image/png'){
 const url=URL.createObjectURL(new Blob([bytes],{type}));
 try{const img=new Image();img.src=url;await img.decode();return img;}finally{URL.revokeObjectURL(url);}
}
export function wrapText(ctx,value,width){
 const result=[];let line='';
 for(const word of String(value).split(/\s+/)){
  if(ctx.measureText(line+(line?' ':'')+word).width<=width){line+=(line?' ':'')+word;continue;}
  if(line)result.push(line);line='';
  for(const char of word){if(ctx.measureText(line+char).width>width&&line){result.push(line);line='';}line+=char;}
 }
 if(line||!result.length)result.push(line);return result;
}
export async function docxPdf(bytes){
 await document.fonts.load('11px "Noto Sans"');await document.fonts.load('bold 11px "Noto Sans"');
 const files=unzipSync(bytes),doc=parse(files['word/document.xml']);
 if(doc.getElementsByTagName('parsererror').length)throw Error('No se pudo leer la nota.');
 const body=doc.getElementsByTagNameNS(W,'body')[0],section=descendants(body,'sectPr').at(-1);
 const size=descendants(section,'pgSz')[0],width=Number(attr(size,'w')||12240)/20,height=Number(attr(size,'h')||15840)/20;
 const margin=descendants(section,'pgMar')[0];
 const left=Number(attr(margin,'left')||1080)/20,right=Number(attr(margin,'right')||1080)/20;
 const top=Math.max(65,Number(attr(margin,'top')||1080)/20),bottom=Math.max(45,Number(attr(margin,'bottom')||1080)/20);
 const usable=width-left-right,pages=[];let canvas,ctx,y;
 const newPage=()=>{canvas=document.createElement('canvas');canvas.width=Math.round(width*2);canvas.height=Math.round(height*2);ctx=canvas.getContext('2d');ctx.scale(2,2);ctx.fillStyle='#fff';ctx.fillRect(0,0,width,height);ctx.fillStyle='#145447';ctx.font='bold 13px "Noto Sans", sans-serif';
 ctx.fillText('Secretaría de Economía',left,29);
 ctx.fillStyle='#72243d';ctx.font='9px "Noto Sans", sans-serif';
 ctx.fillText('Subsecretaría de Industria y Comercio',left,44);
 ctx.strokeStyle='#b79a63';ctx.lineWidth=.5;ctx.beginPath();ctx.moveTo(left,top-11);ctx.lineTo(width-right,top-11);ctx.stroke();pages.push(canvas);y=top;};
 const ensure=h=>{if(y+h>height-bottom&&y>top)newPage();};newPage();
 const setFont=(size,bold=false)=>{ctx.font=`${bold?'bold ':''}${size}px "Noto Sans", sans-serif`;ctx.fillStyle='#222B28';ctx.textBaseline='top';};
 const format=(p,base=11)=>{const pr=descendants(p,'rPr')[0],sz=descendants(pr||p,'sz')[0];return {size:Number(attr(sz,'val')||base*2)/2,bold:!!descendants(pr||p,'b').find(n=>attr(n,'val')!=='0'),align:attr(descendants(p,'jc')[0],'val')||'left',after:Number(attr(descendants(p,'spacing')[0],'after')||0)/20};};
 const paragraph=(p,x=left,w=usable,base=11)=>{
  const f=format(p,base),value=text(p);setFont(f.size,f.bold);const lines=wrapText(ctx,value,w),lineH=f.size*1.25;
  for(const line of lines){ensure(lineH);setFont(f.size,f.bold);const offset=f.align==='center'?(w-ctx.measureText(line).width)/2:f.align==='right'?w-ctx.measureText(line).width:0;ctx.fillText(line,x+offset,y);y+=lineH;}
  y+=f.after;
 };
 const rels=files['word/_rels/document.xml.rels']?parse(files['word/_rels/document.xml.rels']):null;
 const imageFor=async p=>{
  const blips=Array.from(p.getElementsByTagNameNS('http://schemas.openxmlformats.org/drawingml/2006/main','blip'));
  for(const blip of blips){const id=blip.getAttributeNS(R,'embed'),rel=Array.from(rels?.documentElement.children||[]).find(n=>n.getAttribute('Id')===id);if(!rel)throw Error('Gráfica sin referencia.');const path='word/'+rel.getAttribute('Target').replace(/^\//,'');if(!files[path])throw Error('No se encontró una gráfica.');const img=await image(files[path],/jpe?g$/i.test(path)?'image/jpeg':'image/png');const extent=p.getElementsByTagNameNS('http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing','extent')[0];let iw=extent?Number(extent.getAttribute('cx'))/12700:usable;let ih=extent?Number(extent.getAttribute('cy'))/12700:iw*img.height/img.width;const scale=Math.min(1,usable/iw,(height-top-bottom)/ih);iw*=scale;ih*=scale;ensure(ih+6);ctx.drawImage(img,left+(usable-iw)/2,y,iw,ih);y+=ih+6;}
 };
 for(const node of body.children){
  if(node.localName==='p'){
   if(descendants(node,'br').some(n=>attr(n,'type')==='page')&&y>top)newPage();
   if(text(node)){
    // Reservar espacio para el primer elemento de la sección.
    const next=node.nextElementSibling;
    if(next && format(node).bold && text(node).length<120){
     const image=next.getElementsByTagNameNS('http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing','extent')[0];
     const h=image?Number(image.getAttribute('cy'))/12700:next.localName==='tbl'?58:28;
     ensure(30+h);
    }
    paragraph(node);
   }
   await imageFor(node);
  }else if(node.localName==='tbl'){
   const grid=descendants(node,'gridCol').map(n=>Number(attr(n,'w'))),total=grid.reduce((a,b)=>a+b,0);
   const rows=children(node,'tr');let header=null;
   const drawRow=row=>{
    const cells=children(row,'tc');let x=left,index=0;const content=cells.map(cell=>{const span=Number(attr(descendants(cell,'gridSpan')[0],'val')||1);let w=total?grid.slice(index,index+span).reduce((a,b)=>a+b,0)/total*usable:usable/cells.length;index+=span;w=w||usable/cells.length;const ps=children(cell,'p');const lines=ps.flatMap(p=>{const f=format(p,9);setFont(f.size,f.bold);return wrapText(ctx,text(p),w-8).map(s=>({s,...f}));});return {cell,w,lines};});
    const rowH=Math.max(19,...content.map(c=>c.lines.reduce((h,l)=>h+l.size*1.25,8)));
    if(rowH>height-top-bottom)throw Error('Una fila excede el tamaño de página.');
    if(y+rowH>height-bottom&&y>top){newPage();if(header&&header!==row)drawRow(header);}
    for(const c of content){const shade=attr(descendants(c.cell,'shd')[0],'fill');if(shade&&shade!=='auto'){ctx.fillStyle='#'+shade;ctx.fillRect(x,y,c.w,rowH);}ctx.strokeStyle='#D9D9D9';ctx.lineWidth=.4;ctx.strokeRect(x,y,c.w,rowH);let yy=y+4;for(const line of c.lines){setFont(line.size,line.bold);if(shade&&/^[0-9a-f]{6}$/i.test(shade)){const rgb=shade.match(/../g).map(x=>parseInt(x,16));if(rgb[0]*.299+rgb[1]*.587+rgb[2]*.114<145)ctx.fillStyle='#FFFFFF';}ctx.fillText(line.s,x+4,yy);yy+=line.size*1.25;}x+=c.w;}y+=rowH;
   };
   for(const row of rows){if(descendants(row,'tblHeader').length)header=row;drawRow(row);}y+=5;
  }
 }
 const pdf=await PDFDocument.create();pdf.setTitle('Secretaría de Economía');pdf.setCreator('Secretaría de Economía');
 for(let i=0;i<pages.length;i++){const c=pages[i],cctx=c.getContext('2d');cctx.font='8px "Noto Sans", sans-serif';cctx.textAlign='center';cctx.fillStyle='#46554e';cctx.fillText(`${i+1} / ${pages.length}`,width/2,height-21);const png=await new Promise((resolve,reject)=>c.toBlob(b=>b?resolve(b):reject(Error('No se pudo preparar el PDF.')),'image/png'));const embedded=await pdf.embedPng(await png.arrayBuffer());pdf.addPage([width,height]).drawImage(embedded,{x:0,y:0,width,height});c.width=c.height=0;}
 return pdf.save();
}
export function savePdf(bytes,filename){const url=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'})),a=document.createElement('a');a.href=url;a.download=filename.replace(/\.docx$/i,'.pdf');document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);}
