import {ResultTools,stepsTable} from "./ResultTools"

import { Capacity, RichText } from "./Output"
import { relevant } from "./capacity"
import { useEffect, useRef, useState } from "react"
import { useAuthStore } from "../store/authStore"
import { apiClient } from "../api/client"
import { problem } from "./types"

type Hit = {name:string; line:number; end:number; body:string}
type Scores = Record<string,number>
type Audit = {route:string;model:string;seconds:number;tokens:number|null;before:Scores;after:Scores;rating?:Scores;issues:Scores}
const reasons = {scope:"نطاق القيد", math:"الحساب", sources:"المصادر", format:"التنسيق", other:"أخرى"}
type Step = {source:number|null;formula:string;value:string;unit:string}
type Verification={state:string;stations?:number;affected?:number;net?:string;down?:string;cycle?:string}
function ArithmeticReport({rows,hits,check,question,reused}:{question:string;reused?:boolean;rows:Step[];hits:Hit[];check?:Verification}){
  const last=rows[rows.length-1]
  return <>
    <div className="nm-top"><strong>نتيجة الحساب</strong><span>تنفيذ برمجي</span></div>
    <div className="nm-verdict" role="status"><bdi dir="ltr">{last.value}</bdi> <bdi>{last.unit}</bdi></div>
    {check?.state==="scope_checked"?<div className="nm-pass">
      طابقت النتيجة حسابًا مستقلًا لنطاق العطل. توقفت {check.affected} من {check.stations} محطة لمدة {check.down} دقيقة ضمن {check.net} دقيقة عمل. زمن الوحدة {check.cycle} دقيقة.
    </div>:<p>تم التحقق من الأرقام والعمليات فقط. راجع الوحدات وعلاقات القيود قبل اعتماد النتيجة.</p>}
    <ResultTools report={{title:"تقرير الحساب الصارم",summary:last.value+" "+last.unit,
      notes:[question,check?.state==="scope_checked"?
        `طابقت النتيجة حسابًا مستقلًا لنطاق العطل. توقفت ${check.affected} من ${check.stations} محطة لمدة ${check.down} دقيقة ضمن ${check.net} دقيقة عمل. زمن الوحدة ${check.cycle} دقيقة.`:
        "تحقق حسابي فقط. راجع الوحدات والقيود.",reused?"إعادة تنفيذ طريقة محفوظة دون طلب خارجي.":"تنفيذ برمجي على خادم نمل."],
      tables:[stepsTable(rows)],sources:hits.map((h,i)=>(i+1)+" · "+h.name+" · السطور "+h.line+"–"+h.end+" · "+h.body)}}/>
    <details open><summary>كيف تم الوصول إلى النتيجة؟</summary>
      <div className="nm-scroll"><table><thead><tr><th>المرجع</th><th>المدخل أو العملية</th><th>القيمة</th><th>الوحدة</th></tr></thead>
        <tbody>{rows.map((r,i)=><tr key={i}>
          <td><bdi dir="ltr">#{i+1}</bdi></td>
          <td>{r.source===null?<bdi dir="ltr">{r.formula}</bdi>:<>{r.source===0?"السؤال":"المقطع "+r.source} · <bdi dir="ltr">{r.formula}</bdi></>}</td>
          <td><bdi dir="ltr">{r.value}</bdi></td><td>{r.unit||"—"}</td>
        </tr>)}</tbody></table></div>
      <small>يشير كل رمز # إلى صف سابق. تُعرض بعض النتائج ككسور دقيقة.</small>
    </details>
    <details><summary>المقاطع المرسلة</summary>{hits.map((h,i)=><blockquote key={i}>{i+1} · <bdi>{h.name}</bdi> · السطور {h.line}–{h.end}<br/>{h.body}</blockquote>)}</details>
  </>
}
type Result = {reused?:boolean;switched?:boolean;memorySaved?:boolean;attempts?:number;verification?:Verification;calculation?:Step[];audit?:Audit; answer:string; quotes:{id:number; text:string}[]; receipt:string}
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
type LocalProps = {
  projectId:string|null
  useText:(s:string)=>void
  batch:File[]
  q:string
  leave:()=>void
  searchId:number
  ready:(v:boolean)=>void
  working:(v:boolean)=>void
}
export function ContextPanel({projectId,useText,batch,q,leave,searchId,ready,working}:LocalProps){
  const uid=useAuthStore(s=>s.user?.id)
  const key=JSON.stringify([uid,projectId])
  const params={project_id:projectId}
  const worker=useRef<Worker|null>(null)
  const [files,setFiles]=useState<File[]>([])
  const [count,setCount]=useState(0)

  const [hits,setHits]=useState<Hit[]|null>(null)
  const [ids,setIds]=useState<number[]>([])
  const [models,setModels]=useState<Record<string,string>>({})
  const [budget,setBudget]=useState(1)
  const [bench,setBench]=useState<{model:string;status:string;tokens?:number;seconds?:number;verified:boolean}[]>([])
  const stop=useRef(false)
  useEffect(()=>()=>{stop.current=true},[])
  const [services,setServices]=useState<string[]>([])
  const [busy,setBusy]=useState("")
  const [notice,setNotice]=useState("")
  const [result,setResult]=useState<Result|null>(null)
  const [saved,setSaved]=useState(false)
  const lastSearch=useRef(searchId)
  useEffect(()=>{if(count)reset()},[q])
  useEffect(()=>{ready(count>0);working(!!busy)},[count,busy,ready,working])
  useEffect(()=>()=>{working(false);ready(false)},[working,ready])
  useEffect(()=>{
    if(lastSearch.current===searchId)return
    lastSearch.current=searchId
    if(!count||busy||!q.trim()||q.length>600||!worker.current)return
    reset()
    setBusy("جارٍ البحث…")
    worker.current.postMessage({query:q})
  },[searchId,q,count,busy])
  const selected=(hits||[]).filter((_,i)=>ids.includes(i))
  const draft=[q,...selected.map((h,i)=>"["+(i+1)+"] "+h.name+" · "+h.line+"–"+h.end+"\n"+h.body)].join("\n\n")
  function reset(){setBench([]);setHits(null);setIds([]);setResult(null);setNotice("")}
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
    if(!uid)return
    let alive=true
    apiClient.get(base,{params}).then(r=>{if(alive && Array.isArray(r.data.services)){setServices(r.data.services);setModels(r.data.models||{})}}).catch(()=>{})
    setBusy("جارٍ استعادة الملفات…")
    if(batch.length) load(batch)
    else disk(key).then(list=>{
      if(!alive)return
      if(list.length){setSaved(true);load(list)}else {setBusy("");setNotice("لا توجد ملفات محفوظة. استخدم إرفاق ملفات.")}
    }).catch(()=>{if(alive){setBusy("");setNotice("تعذر فتح التخزين المحلي. يمكنك البحث مؤقتًا.")}})
    return ()=>{alive=false;worker.current?.terminate();worker.current=null}
  },[batch,key,uid])
  async function persist(remove=false){
    if(!remove && batch.length && !window.confirm("حفظ هذه المجموعة بدل أي ملفات محفوظة للمشروع على هذا الجهاز؟"))return
    setBusy("جارٍ تحديث التخزين…")
    try{
      if(!remove||saved)await disk(key,remove?null:files)
      setSaved(!remove)
      if(remove){worker.current?.terminate();worker.current=null;setFiles([]);setCount(0);reset();leave()}
      else setNotice("تم الحفظ على هذا الجهاز.")
    }catch{setNotice("تعذر تحديث التخزين المحلي.")}
    finally{setBusy("")}
  }
  const [allowRepair,setAllowRepair]=useState(false)
  const [memory,setMemory]=useState(false)
  const [alternate,setAlternate]=useState(false)
  const routes=Object.keys(models)
  async function compare(){
    const total=budget*routes.length
    if(!total||total>10||busy||!window.confirm("سيُرسل السؤال والمقاطع المحددة إلى "+Object.values(models).join(" و ")+" ضمن "+total+" طلبات بحد أقصى. قد تُحتسب تكلفة كل طلب. هل توافق؟"))return
    stop.current=false
    setResult(null);setBench([]);setNotice("")
    try{
      for(let i=0;i<total&&!stop.current;i++){
        const route=routes[i%routes.length],model=models[route]
        setBusy("اختبار "+(i+1)+" من "+total)
        try{
          const {data}=await apiClient.post(base+"/ask",{arithmetic:true,benchmark:route,confirmed:true,services,question:q,excerpts:selected.map(h=>h.body)},{params,timeout:52000})
          const last=data.calculation.at(-1),verified=data.verification.state==="scope_checked"
          setBench(rows=>[...rows,{model,status:last.value+" "+last.unit+(verified?" · تحقق مستقل":" · حساب فقط"),verified,tokens:data.audit?.tokens,seconds:data.audit?.seconds}])
        }catch(e:any){
          setBench(rows=>[...rows,{model,status:problem(e),verified:false}])
          if(!e.response||[401,403,429].includes(e.response.status))break
        }
      }
    }finally{setBusy("")}
  }
  async function ask(arithmetic=false){
    const repair=arithmetic && allowRepair, fallback=arithmetic&&alternate
    const extra=(repair?" أسمح بتصحيح البرنامج بنفس الخدمة.":"")+(fallback?" أسمح بإرسال نفس البيانات إلى مسار بديل من الخدمات المذكورة عند تعذّر الاتصال.":"")
    const info=arithmetic&&memory?"سيحاول الخادم إعادة تنفيذ برنامج محفوظ والتحقق منه أولًا. إن تعذّر ذلك، قد يحفظ بنية البرنامج الناجح. ":""
    if(!window.confirm(info+"سيصل السؤال والمقاطع إلى خادم نمل وقد تُرسل إلى "+services.join(" أو ")+". "+extra+" الحد الأقصى "+(repair||fallback?"طلبان":"طلب واحد")+" وقد تُحتسب تكلفة كل طلب. هل توافق؟"))return
    setAlternate(false)
    setAllowRepair(false);setNegative(false);setBusy(arithmetic?"جارٍ إعداد برنامج الحساب وتنفيذه…":"جارٍ التحقق من الاقتباسات…");setResult(null);setNotice("")
    try{const reply=(await apiClient.post(base+"/ask",{arithmetic,repair,memory:arithmetic&&memory,fallback,question:q,excerpts:selected.map(h=>h.body),confirmed:true,services},{params,timeout:repair||fallback?95000:52000})).data
      if(arithmetic && (!Array.isArray(reply.calculation)||!reply.calculation.length)){
        setNotice("لم يرد سجل تنفيذ. لن تُعرض نتيجة حسابية.")
        return
      }
      setResult(reply)
    }
    catch(e){setNotice(problem(e))}
    finally{setBusy("")}
  }
  const [negative,setNegative]=useState(false)
  async function rate(useful:boolean,issue?:string){
    setBusy("جارٍ تسجيل التقييم…")
    try{
      const {data}=await apiClient.post(base+"/rate",{receipt:result?.receipt,useful,issue},{params})
      setResult(r=>r&&{...r,receipt:"",audit:r.audit?{...r.audit,rating:data.priorities}:undefined});setNotice("تم تحديث تفضيلات المسار لهذا المشروع.")
    }catch(e){setNotice(problem(e))}
    finally{setBusy("")}
  }
  if(!uid)return null
  return <section className="naml-local min-w-0" dir="rtl">
    {q.length>600 && <p role="alert">اختصر السؤال إلى ٦٠٠ حرف.</p>}
    <fieldset disabled={!!busy} className="min-w-0 space-y-3 mt-3">
      <p className="sim-note">ابحث في النصوص والأكواد على جهازك دون إرسال محتوى الملفات. اختر حتى ٤٠ ملفًا بترميز UTF-8 بإجمالي ٣٢ ميبيبايت.</p>
      {count>0 && <>
        <div className="sim-actions">{files.map(f=><bdi key={f.name} className="naml-file">{f.name}</bdi>)} <span>{count} مقطع</span></div>
        {!saved && <button type="button" className="sim-chip" onClick={()=>persist()}>حفظ الملفات على الجهاز</button>}
        <button type="button" className="sim-link" onClick={()=>{if(!saved||window.confirm("حذف النسخة المحفوظة من هذا المتصفح؟"))void persist(true)}}>مسح الملفات</button>
        <p className="sim-note">الحفظ اختياري ويُبقي نسخة في المتصفح بعد تسجيل الخروج. تجنّبه على الأجهزة المشتركة.</p>
      </>}
      {hits?.length===0 && <p>لم أجد تطابقًا. جرّب كلمات من المستند.</p>}
      {hits?.map((h,i)=><label key={i} className="block border rounded-xl p-3">
        <input type="checkbox" checked={ids.includes(i)} onChange={()=>{setResult(null);setBench([]);setNotice("");setIds(ids.includes(i)?ids.filter(n=>n!==i):[...ids,i])}}/>
        <bdi className="break-all"> {h.name} </bdi> · السطور {h.line}–{h.end}
        <span className="block whitespace-pre-wrap max-h-40 overflow-auto break-words" dir="auto">{h.body}</span>
      </label>)}
      {!!selected.length && <>
        <p>حددت {selected.length} مقطعًا. نقلها للمسودة لا يرسلها حتى تضغط إعداد التجربة.</p>
        <button className="sim-chip" type="button" disabled={draft.length>6000} onClick={()=>useText(draft)}>نقل المقاطع إلى مسودة السؤال</button>
        {draft.length>6000 && <p>قلّل المقاطع لتناسب حد ٦٠٠٠ حرف.</p>}
        {relevant(q) && <details><summary>حاسبة المحطات المتوازية</summary><Capacity key={JSON.stringify([q,ids])} question={q} excerpts={selected.map(h=>h.body)} /></details>}
        {!!services.length && <section className="nm-card">
          <div className="nm-top"><strong>استخدام المقاطع المحددة</strong><span>خدمة خارجية</span></div>
          <p>للحساب اطلب نتيجة واحدة بأرقام صريحة ووحدات متسقة. يقترح النموذج العمليات وينفّذها خادم نمل.</p>
          <div className="naml-choices">
            <label><input type="checkbox" checked={allowRepair} onChange={e=>setAllowRepair(e.target.checked)}/>السماح بمحاولة تصحيح واحدة، بما فيها أخطاء منطق الحساب.</label>
            {(routes.length>1||services.length>1)&&<label><input type="checkbox" checked={alternate} onChange={e=>setAlternate(e.target.checked)}/>السماح بمسار بديل عند فشل الاتصال.</label>}
            <label><input type="checkbox" checked={memory} onChange={e=>setMemory(e.target.checked)}/>حفظ وإعادة استخدام طريقة الحل بعد التحقق المستقل في هذا المشروع.</label>
          </div>
          <div className="nm-actions"><button className="nm-primary" type="button" onClick={()=>ask(true)}>حساب صارم</button>
          <button className="sim-chip" type="button" onClick={()=>ask()}>تحليل خارجي للمقاطع المحددة</button></div>
          <small>قد يتوقف الحساب الصارم إذا احتوت المقاطع على أرقام زائدة. التحليل النصي لا يتحقق من الأرقام. يتطلب كل خيار موافقتك قبل الإرسال.</small>
        </section>}
        {routes.length>0&&<details className="naml-run"><summary>مختبر المدير · قياس ثبات الحساب</summary>
          <p>اختبار السؤال الحالي دون ذاكرة أو تصحيح، بالتناوب بين المسارات المفعّلة. كل تشغيل يستهلك من حصة الساعة.</p>
          <p dir="ltr">{Object.values(models).join(" · ")}</p>
          <div className="naml-choices"><label>التكرار لكل نموذج
            <select value={budget} onChange={e=>setBudget(Number(e.target.value))}>
              {Array.from({length:Math.floor(10/routes.length)},(_,i)=><option key={i} value={i+1}>{i+1}</option>)}
            </select>
          </label></div>
          <button type="button" className="sim-chip" onClick={compare}>تشغيل المقارنة ({routes.length*budget})</button>
          {bench.length>0&&<><p>مطابقة مستقلة في {bench.filter(b=>b.verified).length} من {bench.length} محاولة</p>
          <ResultTools report={{title:"مختبر المدير",summary:"مطابقة مستقلة في "+bench.filter(b=>b.verified).length+" من "+bench.length+" محاولة",notes:[q],tables:[{title:"المقارنة",columns:["النموذج","النتيجة","الثواني","التوكنات"],rows:bench.map(b=>[b.model,b.status,b.seconds??null,b.tokens??null])}]}}/>
          {bench.map((b,i)=><p key={i}><bdi>{b.model}</bdi> · {b.status} · {b.seconds??"—"} ثانية · {b.tokens??"—"} توكن</p>)}</>}
        </details>}
      </>}
      {result && <article className="nm-card">
        {result.reused&&<p>أُعيد تنفيذ طريقة محفوظة بالأرقام الحالية والتحقق منها دون طلب خارجي.</p>}
        {result.memorySaved&&<p>حُفظت طريقة الحل لإعادة التحقق منها عند الاستخدام.</p>}
        {result.switched&&<p>نجح التنفيذ على المسار البديل.</p>}
        {result.attempts===2 && !result.switched && <p>نجح التنفيذ بعد محاولة تصحيح واحدة. راجع سبب رفض المحاولة الأولى في سجل التحقق.</p>}
        {result.calculation?<ArithmeticReport question={q} reused={result.reused} rows={result.calculation} hits={selected} check={result.verification}/>:<>
        <div className="nm-top"><strong>تحليل المقاطع</strong><span>تمت مطابقة الاقتباسات</span></div>
        <small>راجع الاستنتاجات والأرقام. التحقق هنا يخص نصوص الاقتباسات فقط.</small>
        <ResultTools report={{title:"تحليل المقاطع",summary:result.answer,notes:[q,"تمت مطابقة الاقتباسات فقط. راجع الاستنتاجات."],tables:[],sources:result.quotes.map(r=>"["+r.id+"] "+(selected[r.id-1]?.name||"")+" · "+r.text)}}/>
        <RichText text={result.answer}/>
        <details><summary>المصادر والاقتباسات ({result.quotes.length})</summary>
        {result.quotes.map(r=><blockquote key={r.id}><bdi>[{r.id}] {selected[r.id-1]?.name}</bdi> · السطور {selected[r.id-1]?.line}–{selected[r.id-1]?.end}<br/>«{r.text}»</blockquote>)}</details>
        </>}
        {result.audit && <details><summary>تفاصيل التنفيذ للمدير</summary>
          <p><bdi>{result.audit.model}</bdi> · {result.audit.seconds} ثانية · {result.audit.tokens??"غير مسجّل"} توكن</p>
          <small>اختير أعلى مسار متاح قبل الطلب. تراعي الأولوية سجل الأداء والزمن والاستهلاك وتكلفة الطلب المقدرة إن ضُبطت. هذه الأرقام أوزان للمقارنة، وليست نسبة ثقة أو فاتورة.</small>
          <div className="nm-scroll"><table><thead><tr><th>المسار</th><th>قبل الطلب</th><th>بعد الرد</th><th>بعد التقييم</th></tr></thead>
          <tbody>{Object.entries(result.audit.before).map(([k,v])=><tr key={k}><td>{k===result.audit?.route?"✓ ":""}{k}</td><td>{v}</td><td>{result.audit?.after[k]}</td><td>{result.audit?.rating?.[k]??"—"}</td></tr>)}</tbody></table></div>
          {Object.entries(result.audit.issues).map(([k,n])=><small key={k}>{reasons[k as keyof typeof reasons]} · {n} </small>)}
        </details>}
        {result.receipt && <div className="nm-actions">
          <button type="button" className="sim-chip" onClick={()=>rate(true)}>مفيد</button>
          <button type="button" className="sim-chip" onClick={()=>setNegative(!negative)}>غير مفيد</button>
        </div>}
        {negative && result.receipt && <div><p>ما سبب التقييم؟ اختر لتسجيله.</p>
          {Object.entries(reasons).map(([k,label])=><button type="button" className="sim-chip" key={k} onClick={()=>rate(false,k)}>{label}</button>)}</div>}
      </article>}
    </fieldset>
    {busy.startsWith("اختبار ")&&<button type="button" className="sim-chip" onClick={()=>{stop.current=true}}>إيقاف بعد الطلب الحالي</button>}
    <p role="status">{busy||notice}</p>
  </section>
}
