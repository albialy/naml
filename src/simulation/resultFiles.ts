import type {DataTable} from "./types"

export type ReportData={title:string;summary:string;notes:string[];tables:DataTable[];sources?:string[]}
export function plain(r:ReportData){
  return [r.title,r.summary,...r.notes,...r.tables.map(t=>t.title+"\n"+[t.columns,...t.rows].map(row=>row.map(c=>c??"—").join("\t")).join("\n"))].join("\n\n")
}
const enc=new TextEncoder()
const xml='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
export const escapeText=(v:unknown)=>String(v??"—").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g,"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")
const rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
const mime="application/vnd.openxmlformats-officedocument."
const crcTable=Array.from({length:256},(_,n)=>{
  for(let i=0;i<8;i++)n=n&1?(n>>>1)^0xedb88320:n>>>1
  return n
})
// Stored ZIP entries. All part paths come from our templates.
function zip(parts:Record<string,string>,type:string){
  const files:BlobPart[]=[],index:BlobPart[]=[]
  let offset=0,length=0
  const le=(...fields:number[])=>new Uint8Array(fields.flatMap(n=>[n&255,(n>>>8)&255])).buffer
  for(const [name,body] of Object.entries(parts)){
    const bytes=enc.encode(xml+body)
    let crc=-1
    for(const b of bytes)crc=(crc>>>8)^crcTable[(crc^b)&255]
    crc^=-1
    const size=bytes.length
    const common=le(20,0,0,0,33,crc,crc>>>16,size,size>>>16,size,size>>>16,name.length,0)
    files.push(le(0x4b50,0x0403),common,name,bytes.buffer)
    index.push(le(0x4b50,0x0201,20),common,le(0,0,0,0,0,offset,offset>>>16),name)
    length+=46+name.length
    offset+=30+name.length+size
  }
  const n=Object.keys(parts).length
  return new Blob([...files,...index,le(0x4b50,0x0605,0,0,n,n,length,length>>>16,offset,offset>>>16,0)],{type:mime+type})
}
const rels=(entries:string[][])=>'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+entries.map(([kind,target],i)=>`<Relationship Id="rId${i+1}" Type="${rel}/${kind}" Target="${target}"/>`).join("")+'</Relationships>'
const types=(entries:string[][])=>'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+entries.map(([part,kind])=>`<Override PartName="/${part}" ContentType="${mime}${kind}+xml"/>`).join("")+'</Types>'
const ss='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
const col=(n:number):string=>(n>=26?col(Math.floor(n/26)-1):"")+String.fromCharCode(65+n%26)
function sheet(t:DataTable){
  const rows=[t.columns,...t.rows]
  const cols=t.columns.map((c,i)=>{
    const width=Math.min(85,Math.max(16,...rows.slice(0,100).map(r=>String(r[i]??"").length*1.45+4)))
    return `<col min="${i+1}" max="${i+1}" width="${width}" customWidth="1"/>`
  }).join("")
  const data=rows.map((row,i)=>`<row r="${i+1}" ${i?"":'ht="27" customHeight="1"'}>`+row.map((v,j)=>{
    const start=`<c r="${col(j)}${i+1}" s="${!i?1:i%2?2:3}"`
    // Text is always inline, never an Office formula or external reference.
    if(typeof v==="number"&&Number.isFinite(v))return start+"><v>"+v+"</v></c>"
    if(String(v).length>32767)throw Error("cell")
    return start+' t="inlineStr"><is><t xml:space="preserve">'+escapeText(v)+'</t></is></c>'
  }).join("")+"</row>").join("")
  return `<worksheet xmlns="${ss}"><sheetViews><sheetView workbookViewId="0" rightToLeft="1"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>${cols}</cols><sheetData>${data}</sheetData><autoFilter ref="A1:${col(t.columns.length-1)}${rows.length}"/></worksheet>`
}
export function excel(r:ReportData){
  const tables:DataTable[]=[{title:"ملخص",columns:["نمل",r.title],rows:[["النتيجة",r.summary],...r.notes.map(x=>["تفاصيل",x]),...r.tables.map((t,i)=>["جدول "+(i+1),t.title])]},...r.tables]
  const paths=tables.map((_,i)=>"worksheets/sheet"+(i+1)+".xml")
  const styles=`<styleSheet xmlns="${ss}"><fonts count="2"><font><sz val="11"/><name val="Arial"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="12"/><name val="Arial"/></font></fonts><fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF125565"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFE9F5F6"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="4">${[0,2,0,3].map(f=>`<xf xfId="0" fontId="${f===2?1:0}" fillId="${f}" borderId="0" numFmtId="0" applyAlignment="1" applyFill="1" applyFont="1"><alignment vertical="center" horizontal="right" wrapText="1"/></xf>`).join("")}</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`
  return zip({
    "[Content_Types].xml":types([["xl/workbook.xml","spreadsheetml.sheet.main"],["xl/styles.xml","spreadsheetml.styles"],...paths.map(p=>["xl/"+p,"spreadsheetml.worksheet"])]),
    "_rels/.rels":rels([["officeDocument","xl/workbook.xml"]]),
    "xl/_rels/workbook.xml.rels":rels([...paths.map(p=>["worksheet",p]),["styles","styles.xml"]]),
    "xl/styles.xml":styles,
    "xl/workbook.xml":`<workbook xmlns="${ss}" xmlns:r="${rel}"><sheets>${tables.map((t,i)=>`<sheet name="${escapeText(i?i+" "+t.title.replace(/[\\/?*:\[\]]/g," ").slice(0,24).replace(/'/g,""):"ملخص")}" sheetId="${i+1}" r:id="rId${i+1}"/>`).join("")}</sheets></workbook>`,
    ...Object.fromEntries(paths.map((p,i)=>["xl/"+p,sheet(tables[i])]))
  },"spreadsheetml.sheet")
}
function para(value:unknown,size=23,bold=false,color="183947"){
  const text=String(value??"—")
  const rtl=/[\u0600-\u06ff]/.test(text)
  return `<w:p><w:pPr>${rtl?"<w:bidi/>":""}<w:spacing w:before="50" w:after="80"/><w:jc w:val="right"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>${bold?"<w:b/><w:bCs/>":""}<w:color w:val="${color}"/><w:sz w:val="${size}"/><w:szCs w:val="${size}"/>${rtl?"<w:rtl/>":""}</w:rPr><w:t xml:space="preserve">${escapeText(text).replace(/\r?\n/g,"</w:t><w:br/><w:t xml:space='preserve'>")}</w:t></w:r></w:p>`
}
export function word(r:ReportData){
  const wide=r.tables.some(t=>t.columns.length>6)
  const tables=r.tables.map(t=>{
    const width=Math.floor((wide?14800:9800)/t.columns.length)
    return para(t.title,25,true,"125565")+`<w:tbl><w:tblPr><w:bidiVisual/><w:tblW w:w="5000" w:type="pct"/></w:tblPr><w:tblGrid>${t.columns.map(()=>`<w:gridCol w:w="${width}"/>`).join("")}</w:tblGrid>`+
      [t.columns,...t.rows].map((row,i)=>'<w:tr><w:trPr><w:cantSplit/>'+(i?"":"<w:tblHeader/>")+'</w:trPr>'+row.map(c=>`<w:tc><w:tcPr><w:tcW w:w="${width}" w:type="dxa"/><w:shd w:val="clear" w:fill="${!i?"125565":i%2?"EAF5F6":"F7FAFB"}"/></w:tcPr>${para(c,21,!i,i?"193947":"FFFFFF")}</w:tc>`).join("")+'</w:tr>').join("")+"</w:tbl><w:p/>"
  }).join("")
  const doc=`<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>${para("نمل  /  تقرير النتائج",22,true,"127580")}${para(r.title,34,true)}${para(r.summary,29,true,"125565")}${r.notes.map(n=>para(n)).join("")}${tables}<w:sectPr><w:pgSz w:w="${wide?16838:11906}" w:h="${wide?11906:16838}" w:orient="${wide?"landscape":"portrait"}"/><w:pgMar w:top="950" w:right="950" w:left="950" w:bottom="950" w:header="420" w:footer="420" w:gutter="0"/></w:sectPr></w:body></w:document>`
  return zip({"[Content_Types].xml":types([["word/document.xml","wordprocessingml.document.main"]]),"_rels/.rels":rels([["officeDocument","word/document.xml"]]),"word/document.xml":doc},"wordprocessingml.document")
}
