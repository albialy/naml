import type {ReportData} from "./resultFiles"

// Use the browser's Arabic text shaping for a portable, offline visual PDF.
export async function pdf(report:ReportData){
  await document.fonts.ready
  const landscape=report.tables.some(t=>t.columns.length>5)
  const W=landscape?1123:794,H=landscape?794:1123,L=44,R=W-L,B=H-66
  const canvas=document.createElement("canvas")
  canvas.width=W*2;canvas.height=H*2
  const c=canvas.getContext("2d")!
  c.scale(2,2)
  const images:Uint8Array[]=[]
  let y=0
  function rect(x:number,y:number,w:number,h:number,color:string){
    c.fillStyle=color;c.fillRect(x,y,w,h)
  }
  function font(size:number,bold=false){c.font=(bold?"700 ":"400 ")+size+'px Tajawal, Arial, sans-serif'}
  function line(text:string,x:number,y:number,w:number,color:string){
    c.direction=/[\u0600-\u06ff]/.test(text)?"rtl":"ltr"
    c.textAlign="right";c.fillStyle=color;c.fillText(text,x,y,w)
  }
  function page(){
    rect(0,0,W,H,"white")
    font(18,true);line("نمل   /   تقرير النتائج",R,49,R-L,"#12616c")
    rect(L,62,R-L,2,"#1a8791")
    font(14);line("صفحة "+(images.length+1),R,H-27,R-L,"#476272")
    y=90
  }
  async function flush(){
    if(images.length>=60)throw Error("pages")
    const b=await new Promise<Blob>((resolve,reject)=>canvas.toBlob(v=>v?resolve(v):reject(Error()),"image/jpeg",0.94))
    images.push(new Uint8Array(await b.arrayBuffer()))
  }
  function wrap(text:string,width:number){
    const lines:string[]=[]
    for(const p of text.split(/\r?\n/)){
      let buf=""
      for(const word of p.split(/\s+/)){
        if(buf&&c.measureText(buf+" "+word).width>width){lines.push(buf);buf=""}
        if(buf)buf+=" "
        if(c.measureText(word).width>width){
          for(const ch of word){
            if(buf&&c.measureText(buf+ch).width>width){lines.push(buf);buf=""}
            buf+=ch
          }
        }else buf+=word
      }
      lines.push(buf)
    }
    return lines
  }
  async function paragraph(text:string,size=16,bold=false){
    font(size,bold)
    for(const s of wrap(text,R-L)){
      if(y+size+8>B){await flush();page();font(size,bold)}
      line(s,R,y+size,R-L,bold?"#125565":"#203849")
      y+=size+8
    }
    y+=7
  }
  page()
  await paragraph(report.title,24,true)
  await paragraph(report.summary,21,true)
  for(const note of report.notes)await paragraph(note)
  for(const table of report.tables){
    if(y+132>B){await flush();page()}
    await paragraph(table.title,18,true)
    const n=table.columns.length
    if(!n)continue
    if(n>10)throw Error("wide")
    const widths=table.columns.map((_,i)=> (R-L)*(n===4&&table.columns[0]==="المرجع"?[.13,.39,.18,.30][i]:1/n))
    function row(values:(string|number|null)[],index:number,draw=false){
      font(n>6?13:15,!index)
      const cells=values.map((v,i)=>wrap(String(v??"—"),widths[i]-18))
      const height=14+Math.max(1,...cells.map(v=>v.length))*21
      if(draw){
        let x=R
        rect(L,y,R-L,height,index?index%2?"#eaf4f6":"#f7fafb":"#125565")
        cells.forEach((lines,i)=>{
          lines.forEach((s,j)=>line(s,x-9,y+22+j*21,widths[i]-18,index?"#173748":"white"))
          x-=widths[i]
        })
        y+=height
      }
      return height
    }
    const header=row(table.columns,0)
    if(y+header>B){await flush();page()}
    row(table.columns,0,true)
    for(let i=0;i<table.rows.length;i++){
      const values=table.rows[i],height=row(values,i+1)
      if(y+height>B){await flush();page();row(table.columns,0,true)}
      if(y+height>B)throw Error("tall")
      row(values,i+1,true)
    }
    y+=14
  }
  await flush()
  const blocks:BlobPart[]=[],offsets:number[]=[0]
  let bytes=0
  function add(data:string|Uint8Array){
    const buf=typeof data==="string"?new TextEncoder().encode(data):data
    blocks.push(buf.buffer as ArrayBuffer);bytes+=buf.byteLength
  }
  function obj(id:number,body:string){offsets[id]=bytes;add(id+" 0 obj\n"+body)}
  const w=landscape?842:595,h=landscape?595:842
  add("%PDF-1.4\n")
  obj(1,"<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
  obj(2,`<< /Type /Pages /Count ${images.length} /Kids [${images.map((_,i)=>(3+i*3)+" 0 R").join(" ")}] >>\nendobj\n`)
  images.forEach((img,i)=>{
    const id=3+i*3,ops=`q ${w} 0 0 ${h} 0 0 cm /I Do Q\n`
    obj(id,`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${w} ${h}] /Resources << /XObject << /I ${id+2} 0 R >> >> /Contents ${id+1} 0 R >>\nendobj\n`)
    obj(id+1,`<< /Length ${ops.length} >>\nstream\n${ops}endstream\nendobj\n`)
    obj(id+2,`<< /Type /XObject /Subtype /Image /Width ${canvas.width} /Height ${canvas.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${img.length} >>\nstream\n`)
    add(img);add("\nendstream\nendobj\n")
  })
  const start=bytes
  add(`xref\n0 ${offsets.length}\n0000000000 65535 f \n`)
  for(const pos of offsets.slice(1))add(String(pos).padStart(10,"0")+" 00000 n \n")
  add(`trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${start}\n%%EOF`)
  return new Blob(blocks,{type:"application/pdf"})
}
