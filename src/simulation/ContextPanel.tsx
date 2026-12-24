import { useEffect, useRef, useState } from "react"
import { useAuthStore } from "../store/authStore"
import { apiClient } from "../api/client"
import { problem } from "./types"

type Hit = {name:string; line:number; end:number; body:string}
type Result = {answer:string; quotes:{id:number; text:string}[]; receipt:string}
const base="/simulation/context"
async function disk(key:string, files?:File[] | null):Promise<File[]> {
  return new Promise((resolve,reject)=>{
    const req=indexedDB.open("naml-context-v1",1)
    req.onupgradeneeded=()=>req.result.createObjectStore("files")
    req.onerror=()=>reject(req.error)
    req.onsuccess=()=>{
      const db=req.result
      const tx=db.transaction("files",files===undefined?"readonly":"readwrite")
      const store=tx.objectStore("files")
      const op=files===undefined?store.get(key):files===null?store.delete(key):store.put(files,key)
      tx.oncomplete=()=>{db.close();resolve(files===undefined?op.result||[]:[])}
      tx.onabort=()=>{db.close();reject(tx.error)}
    }
  })
}
export function ContextPanel({projectId,useText}:{projectId:string|null;useText:(s:string)=>void}){
  const uid=useAuthStore(s=>s.user?.id)
  const key=JSON.stringify([uid,projectId])
  const params={project_id:projectId}
  const worker=useRef<Worker|null>(null)
  const [files,setFiles]=useState<File[]>([])
  const [count,setCount]=useState(0)
  const [q,setQ]=useState("")
  const [hits,setHits]=useState<Hit[]|null>(null)
  const [ids,setIds]=useState<number[]>([])
  const [services,setServices]=useState<string[]>([])
  const [busy,setBusy]=useState("")
  const [notice,setNotice]=useState("")
  const [result,setResult]=useState<Result|null>(null)
  const [saved,setSaved]=useState(false)
  const [opened,setOpened]=useState(false)
  const selected=(hits||[]).filter((_,i)=>ids.includes(i))
  const draft=[q,...selected.map((h,i)=>"["+(i+1)+"] "+h.name+" · "+h.line+"–"+h.end+"\n"+h.body)].join("\n\n")
  function reset(){setHits(null);setIds([]);setResult(null);setNotice("")}
  function load(list:File[]){
    reset()
    if(!list.length)return
    setBusy("جارٍ تجهيز الملفات على جهازك…")
    try{
      const w=worker.current || new Worker(new URL("./context.worker.ts",import.meta.url),{type:"module"})
      worker.current=w
      w.onerror=()=>{w.terminate();worker.current=null;setCount(0);setFiles([]);setBusy("");setNotice("تعذر تشغيل البحث المحلي. حاول بملفات أصغر.")}
      w.onmessage=({data})=>{
        setBusy("")
        if(data.error) setNotice(data.error)
        else if(data.hits){setHits(data.hits);setIds(data.hits.slice(0,3).map((_:Hit,i:number)=>i))}
        else {setFiles(list);setCount(data.count)}
      }
      w.postMessage({files:list})
    }catch{setBusy("");setNotice("تعذر بدء البحث على الجهاز.")}
  }
  useEffect(()=>{
    if(!opened||!uid)return
    let alive=true
    apiClient.get(base,{params}).then(r=>{if(alive && Array.isArray(r.data.services))setServices(r.data.services)}).catch(()=>{})
    setBusy("جارٍ استعادة الملفات…")
    disk(key).then(list=>{
      if(!alive)return
      if(list.length){setSaved(true);load(list)}else setBusy("")
    }).catch(()=>{if(alive){setBusy("");setNotice("تعذر فتح التخزين المحلي. يمكنك البحث مؤقتًا.")}})
    return ()=>{alive=false;worker.current?.terminate();worker.current=null}
  },[opened,key,uid])
  async function persist(remove=false){
    setBusy("جارٍ تحديث التخزين…")
    try{
      if(!remove||saved)await disk(key,remove?null:files)
      setSaved(!remove)
      if(remove){worker.current?.terminate();worker.current=null;setFiles([]);setCount(0);reset();setQ("")}
      else setNotice("تم الحفظ على هذا الجهاز.")
    }catch{setNotice("تعذر تحديث التخزين المحلي.")}
    finally{setBusy("")}
  }
  async function ask(){
    if(!window.confirm("سيُرسل السؤال ونص المقاطع المحددة إلى خادم نمل ثم إلى خدمة واحدة من "+services.join(" أو ")+" وقد تُحسب تكلفة. هل توافق؟"))return
    setBusy("جارٍ التحقق من الاقتباسات…");setResult(null);setNotice("")
    try{setResult((await apiClient.post(base+"/ask",{question:q,excerpts:selected.map(h=>h.body),confirmed:true,services},{params,timeout:52000})).data)}
    catch(e){setNotice(problem(e))}
    finally{setBusy("")}
  }
  async function rate(useful:boolean){
    setBusy("جارٍ تسجيل التقييم…")
    try{
      await apiClient.post(base+"/rate",{receipt:result?.receipt,useful},{params})
      setResult(r=>r&&{...r,receipt:""});setNotice("تم تحديث تفضيلات المسار لهذا المشروع.")
    }catch(e){setNotice(problem(e))}
    finally{setBusy("")}
  }
  if(!uid)return null
  return <details className="sim-panel min-w-0" dir="rtl" onToggle={e=>{if(e.currentTarget.open)setOpened(true)}}>
    <summary className="cursor-pointer font-bold">البحث في ملفات المشروع · محلي</summary>
    <fieldset disabled={!!busy} className="min-w-0 space-y-3 mt-3">
      <p className="sim-note">ابحث في النصوص والأكواد على جهازك دون إرسال محتوى الملفات. اختر حتى ٤٠ ملفًا بترميز UTF-8 بإجمالي ٣٢ ميبيبايت.</p>
      {!files.length && <input type="file" multiple className="max-w-full" aria-label="ملفات البحث المحلي" onChange={e=>{load(Array.from(e.target.files||[]));e.target.value=""}}/>}
      {count>0 && <>
        <p className="break-words">{files.map(f=>f.name).join("، ")} · {count} مقطع</p>
        {!saved && <button type="button" className="sim-chip" onClick={()=>persist()}>حفظ الملفات على الجهاز</button>}
        <button type="button" className="sim-link" onClick={()=>{if(!saved||window.confirm("حذف النسخة المحفوظة من هذا المتصفح؟"))void persist(true)}}>مسح الملفات</button>
        <p className="sim-note">الحفظ اختياري ويُبقي نسخة في المتصفح بعد تسجيل الخروج. تجنّبه على الأجهزة المشتركة.</p>
        <input aria-label="سؤال البحث المحلي" className="glass-input w-full" placeholder="مثال: زمن التعبئة وعدد العمال" value={q} maxLength={600} onChange={e=>{reset();setQ(e.target.value)}}/>
        <button type="button" className="sim-chip" disabled={!q.trim()} onClick={()=>{reset();setBusy("جارٍ البحث…");worker.current?.postMessage({query:q})}}>بحث محلي</button>
      </>}
      {hits?.length===0 && <p>لم أجد تطابقًا. جرّب كلمات من المستند.</p>}
      {hits?.map((h,i)=><label key={i} className="block border rounded-xl p-3">
        <input type="checkbox" checked={ids.includes(i)} onChange={()=>{setResult(null);setNotice("");setIds(ids.includes(i)?ids.filter(n=>n!==i):[...ids,i])}}/>
        <bdi className="break-all"> {h.name} </bdi> · السطور {h.line}–{h.end}
        <span className="block whitespace-pre-wrap max-h-40 overflow-auto break-words" dir="auto">{h.body}</span>
      </label>)}
      {!!selected.length && <>
        <p>حددت {selected.length} مقطعًا. نقلها للمسودة لا يرسلها حتى تضغط إرسال في محادثة المحاكاة.</p>
        <button className="sim-chip" type="button" disabled={draft.length>6000} onClick={()=>useText(draft)}>نقل المقاطع إلى مسودة السؤال</button>
        {draft.length>6000 && <p>قلّل المقاطع لتناسب حد ٦٠٠٠ حرف.</p>}
        {!!services.length && <button className="sim-chip" type="button" onClick={ask}>تحليل خارجي للمقاطع المحددة</button>}
      </>}
      {result && <article>
        <p className="whitespace-pre-wrap break-words">{result.answer}</p>
        {result.quotes.map(r=><blockquote key={r.id} className="my-2 break-words">[{r.id}] {selected[r.id-1]?.name} · «{r.text}»</blockquote>)}
        <p>تحقّق نمل من وجود الاقتباسات في النص. راجع صحة الاستنتاج بنفسك.</p>
        {result.receipt && <><button type="button" className="sim-chip" onClick={()=>rate(true)}>مفيد</button><button type="button" className="sim-chip" onClick={()=>rate(false)}>غير مفيد</button></>}
      </article>}
    </fieldset>
    <p role="status">{busy||notice}</p>
  </details>
}
