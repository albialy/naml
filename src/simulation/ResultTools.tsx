import {useRef,useState} from "react"
import {Copy,Download,Printer,FileText,Sheet,Table,X} from "lucide-react"
import {plain,escapeText,type ReportData} from "./resultFiles"
import "./resultTools.css"

export function stepsTable(rows:{formula:string;value:string;unit:string;source?:number|null}[]){
  return {title:"خطوات الحساب",columns:["المرجع","المدخل أو العملية","القيمة","الوحدة"],rows:rows.map((r,i)=>[
    "#"+(i+1),r.source==null?r.formula:(r.source===0?"السؤال":"المقطع "+r.source)+" · "+r.formula,
    /^-?\d+(\.\d+)?$/.test(r.value)&&r.value.replace(/[-.]/g,"").length<=15?Number(r.value):r.value,
    r.unit==="دقيقة · عبوة^-1"?"دقيقة لكل عبوة":r.unit||"—"
  ])}
}
function printable(r:ReportData){
  const e=escapeText
  return '<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>'+e(r.title)+'</title><style>@page{size:A4 '+(r.tables.some(t=>t.columns.length>6)?"landscape":"portrait")+';margin:14mm}body{font:11pt/1.6 Arial,sans-serif;color:#173747}h2,h3{color:#105665;break-after:avoid}p{white-space:pre-wrap;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}th,td{text-align:right;overflow-wrap:anywhere;padding:5px;border:1px solid #bbd2d5}tr{break-inside:avoid}th{background:#def2f4}thead{display:table-header-group}</style><body><b>نمل / تقرير النتائج</b><h2>'+e(r.title)+'</h2><h3>'+e(r.summary)+'</h3>'+
    r.notes.map(t=>'<p>'+e(t)+'</p>').join("")+r.tables.map(t=>'<h3>'+e(t.title)+'</h3><table><thead><tr>'+t.columns.map(h=>'<th>'+e(h)+'</th>').join("")+'</tr></thead><tbody>'+t.rows.map(row=>'<tr>'+row.map(v=>'<td><bdi dir="auto">'+e(v)+'</bdi></td>').join("")+'</tr>').join("")+'</tbody></table>').join("")+'</body></html>'
}
function printReport(r:ReportData){
  const f=document.createElement("iframe")
  f.style.cssText="position:fixed;left:-200vw;top:0;width:1000px;height:800px;border:0"
  f.title="معاينة الطباعة"
  f.onload=()=>{
    const w=f.contentWindow
    if(!w)return
    w.onafterprint=()=>setTimeout(()=>f.remove(),500)
    w.focus();w.print()
  }
  f.srcdoc=printable(r)
  document.body.appendChild(f)
  setTimeout(()=>f.remove(),180000)
}
const safe=(v:unknown)=>{
  const s=String(v??"").replace(/[\r\n\t]/g," ")
  return typeof v==="string"&&/^\s*[=+@-]/.test(s)?"'"+s:s
}
export function ResultTools({report}:{report:ReportData}){
  const ref=useRef<HTMLDialogElement>(null)
  const [msg,message]=useState(""),[include,includeSources]=useState(false),[busy,setBusy]=useState(false)
  const [manual,setManual]=useState("")
  async function act(kind:string){
    const r={...report,notes:[...report.notes,"تاريخ التصدير · "+new Date().toLocaleString("ar-EG-u-ca-gregory"),...(include?report.sources||[]:[])]}
    const table=r.tables[0]
    setBusy(true);message("");setManual("")
    try{
      if(kind==="print"){printReport(r);return}
      if(kind.startsWith("copy")){
        const value=kind==="copySummary"?r.summary:kind==="copyTable"?[table.columns,...table.rows].map(row=>row.map(safe).join("\t")).join("\n"):plain(r)
        try{await navigator.clipboard.writeText(value);message("تم النسخ")}catch{setManual(value);message("حدّد النص وانسخه يدويًا")}
        return
      }
      const blob=kind==="pdf"?await (await import("./resultPdf")).pdf(r):
        kind==="docx"?(await import("./resultFiles")).word(r):
        kind==="xlsx"?(await import("./resultFiles")).excel(r):
        new Blob(["\uFEFF",plain(r)],{type:"text/plain;charset=utf-8"})
      const link=document.createElement("a")
      link.href=URL.createObjectURL(blob)
      link.download="Naml-"+Date.now()+"."+kind
      document.body.appendChild(link);link.click();link.remove()
      setTimeout(()=>URL.revokeObjectURL(link.href),60000)
      message("تم تجهيز الملف للتنزيل")
    }catch{message(kind==="pdf"?"تعذر تجهيز PDF المباشر. اختر طباعة ثم حفظ بتنسيق PDF.":"تعذر تجهيز الملف. جرّب التنزيل النصي.")}
    finally{setBusy(false)}
  }
  return <div className="nm-actions-export" dir="rtl">
    <button type="button" className="sim-chip" onClick={()=>{includeSources(false);message("");setManual("");ref.current?.showModal()}}><Download size={16}/>نسخ وتصدير</button>
    <dialog className="nm-export" ref={ref} aria-label="تصدير النتائج" onClick={e=>{if(e.target===e.currentTarget)ref.current?.close()}}>
      <div>
        <header><strong>{report.title}</strong><button type="button" aria-label="إغلاق" onClick={()=>ref.current?.close()}><X size={18}/></button></header>
        <p>{report.summary}</p>
        {!!report.sources?.length&&<label><input type="checkbox" checked={include} onChange={e=>includeSources(e.target.checked)}/> تضمين نصوص المصادر في التقرير</label>}
        <fieldset disabled={busy}>
          <button type="button" onClick={()=>act("copySummary")}><Copy/>نسخ النتيجة</button>
          <button type="button" onClick={()=>act("copy")}><Copy/>نسخ التقرير</button>
          {report.tables.length>0&&<button type="button" onClick={()=>act("copyTable")}><Table/>{report.tables.length>1?"نسخ أول جدول":"نسخ الجدول"}</button>}
          <button type="button" onClick={()=>act("print")}><Printer/>طباعة</button>
          <button type="button" onClick={()=>act("xlsx")}><Sheet/>Excel</button>
          <button type="button" onClick={()=>act("docx")}><FileText/>Word</button>
          <button type="button" onClick={()=>act("pdf")}><Download/>PDF</button>
          <button type="button" onClick={()=>act("txt")}><FileText/>نص TXT</button>
        </fieldset>
        <small>لملف PDF بنص قابل للبحث، اختر طباعة ثم حفظ بصيغة PDF.</small>
        <div role="status">{busy?"جارٍ التجهيز…":msg}</div>
        {manual&&<textarea readOnly value={manual} aria-label="نسخ يدوي" onFocus={e=>e.target.select()}/>}
      </div>
    </dialog>
  </div>
}
