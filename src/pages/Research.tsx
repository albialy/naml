import {useState} from "react"
import {Link,useSearchParams} from "react-router-dom"
import {useQuery} from "@tanstack/react-query"
import {apiClient} from "../api/client"
import {useAuthStore} from "../store/authStore"
import "./research.css"

type Team={id:string;reviewer:string;owner:string}
const labels={pending:"بانتظار المراجعة",supported:"تدعمه الأدلة المذكورة",revise:"يحتاج تعديلًا",insufficient:"الدليل غير كافٍ",disputed:"تعارضه الأدلة المذكورة",comment:"تعليق"}
const kinds={none:"دون تصنيف",review:"مراجعة علمية",observational:"دراسة رصدية",trial:"تجربة منشورة",guideline:"إرشادات منشورة",other:"مصدر آخر"}
type Entry={author:string;time:string;reference:string}
type Event=Entry & {decision:keyof typeof labels;text:string;limits:string;evidence:keyof typeof kinds}
type Item=Entry & {id:string;title:string;context:string;status:keyof typeof labels;events:Event[]}
function By({entry}:{entry:Entry}){
  return <small><bdi>{entry.author}</bdi> · {new Date(entry.time).toLocaleString("ar-EG")}</small>
}
function Share(){
  return <label><input type="checkbox" required name="public_only"/> أشارك معلومات بحثية عامة خالية من بيانات المرضى.</label>
}
function Report({item}:{item:Item}){
  function download(){
    const lines=[item.title,labels[item.status],item.author+" · "+item.time,item.context,item.reference,
      ...item.events.map(r=>[r.author+" · "+r.time,labels[r.decision],r.text,kinds[r.evidence],r.reference,r.limits].join("\n"))]
    const url=URL.createObjectURL(new Blob(["\ufeff"+lines.join("\n\n")],{type:"text/plain;charset=utf-8"}))
    const a=document.createElement("a")
    a.href=url;a.download="naml-review-"+item.id.slice(0,8)+".txt";a.click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <button className="alt" onClick={download}>تنزيل سجل المراجعة</button>
}
export default function Research(){
  const me=useAuthStore(s=>s.user)
  const [query,setQuery]=useSearchParams()
  const teams=useQuery<Team[]>({queryKey:["research",me?.id],refetchOnMount:"always",retry:false,
    queryFn:async()=>(await apiClient.get("/research")).data})
  const team=teams.data?.find(t=>t.id===query.get("member"))??teams.data?.[0]
  return <section dir="rtl" className="nr">
    <header><div><small>نمل / البحث المشترك</small><h1>مراجعة الأبحاث</h1></div>
      <a href="https://pubmed.ncbi.nlm.nih.gov/" target="_blank" rel="noreferrer">البحث في PubMed ↗</a></header>
    {teams.isError?<p>تعذّر تحميل الصلاحيات.</p>:teams.isLoading?<p>جارٍ التحميل…</p>:!team?
      <p>لا توجد مساحة مراجعة مفعّلة. {me?.role==="super_admin"&&<Link to="/admin/users">إدارة المستخدمين</Link>}</p>:<>
      {teams.data!.length>1&&<label>المراجع<select value={team.id} onChange={e=>setQuery({member:e.target.value})}>
        {teams.data!.map(t=><option value={t.id} key={t.id}>{t.reviewer}</option>)}</select></label>}
      <Board key={team.id+me?.id} team={team} reviewer={me?.id===team.id}/>
    </>}
  </section>
}

function Board({team,reviewer}:{team:Team;reviewer:boolean}){
  const path="/research/"+team.id
  const board=useQuery<Item[]>({queryKey:["board",team.id,reviewer],retry:false,refetchOnMount:"always",staleTime:0,
    queryFn:async()=>(await apiClient.get(path)).data})
  const [term,search]=useState("")
  const [status,filter]=useState("")
  const [active,select]=useState("")
  const [adding,add]=useState(false)
  const [busy,setBusy]=useState(false)
  const [notice,setNotice]=useState("")
  const items=board.data||[]
  const shown=items.filter(i=>(!status||i.status===status)&&[i.title,i.context,i.reference,...i.events.map(e=>e.text+" "+e.reference)].join(" ").toLowerCase().includes(term.toLowerCase()))
  const item=shown.find(i=>i.id===active)||shown[0]
  async function save(form:HTMLFormElement,target?:Item){
    setBusy(true);setNotice("")
    const data=Object.fromEntries(new FormData(form))
    try{
      const res=await apiClient.post(path+(target?"/"+target.id:""),{...data,public_only:true,version:target?.events.length})
      form.reset()
      if(!target){add(false);filter("");search("");select(res.data.id)}
      else {select(target.id);filter("");search("")}
      await board.refetch()
      setNotice("تم الحفظ في المساحة المشتركة.")
    }catch(err:any){
      const d=err.response?.data?.detail
      setNotice(typeof d==="string"?d:"تعذّر الحفظ. راجع الحقول والصلاحية.")
    }finally{setBusy(false)}
  }
  if(board.isError)return <p>تعذّر فتح المراجعات. تحقّق من الصلاحية وأعد تحميل الصفحة.</p>
  return <>
    <div className="nrintro">
      <h2>مساحة <bdi>{team.owner}</bdi> و<bdi>{team.reviewer}</bdi></h2>
      <p>يظهر هنا ما تضيفانه لهذه المساحة فقط. استخدما أبحاثًا منشورة أو أمثلة افتراضية. لا تُدخلا بيانات مرضى أو تقارير طبية شخصية.</p>
      <details><summary>كيف نبدأ أول مراجعة؟</summary>
        <ol><li>حددا سؤالًا واحدًا ونوع الدراسة والفئة التي تتناولها الأدلة المنشورة.</li>
        <li>سجّلا المرجع وما يدعمه فعلًا، وميّزا بين الارتباط والسببية.</li>
        <li>يحدّد المراجع حدود التفسير والعوامل المربكة وما يستدعي تعديل الفرضية.</li>
        <li>وثّقا الأسئلة المفتوحة قبل اعتماد أي افتراض للمحاكاة. هذه مراجعة بحثية ولا تقدّم تشخيصًا.</li></ol>
      </details>
    </div>
    <header><h2>الأسئلة ({items.length}) · بانتظار المراجعة ({items.filter(i=>i.status==="pending").length})</h2>
      <div className="nrrow"><button className="alt" disabled={busy} onClick={()=>board.refetch()}>تحديث</button>
      <button disabled={busy} onClick={()=>{add(!adding);setNotice("")}}>{adding?"إلغاء":"+ سؤال بحثي"}</button></div></header>
    {adding&&<form className="nrbox" onSubmit={e=>{e.preventDefault();void save(e.currentTarget)}}>
      <label>السؤال أو الفرضية<input required minLength={4} maxLength={180} name="title"/></label>
      <label>ما الذي يحتاج إلى مراجعة؟<textarea required minLength={4} maxLength={2500} name="context"/></label>
      <label>مرجع منشور أو DOI إن وجد<input name="reference" maxLength={500}/></label><Share/>
      <button disabled={busy}>مشاركة السؤال</button></form>}
    <div role="status" className="nrnotice">{notice}</div>
    <div className="nrcols">
      <div><input type="search" aria-label="بحث" placeholder="بحث في الأسئلة والمصادر" value={term} onChange={e=>search(e.target.value)}/>
      <select aria-label="حالة المراجعة" value={status} onChange={e=>filter(e.target.value)}><option value="">كل الحالات</option>
        {Object.entries(labels).filter(([k])=>k!=="comment").map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
      {shown.map(i=><button className="nrpick" key={i.id} aria-pressed={item?.id===i.id} onClick={()=>{select(i.id);setNotice("")}}>
        {i.title}<small>{labels[i.status]} · {i.events.length} رد</small></button>)}</div>
      {!item?<p>{board.isLoading?"جارٍ التحميل…":items.length?"لا توجد نتائج مطابقة.":"ابدأ بسؤال بحثي ليظهر هنا سجل المراجعة."}</p>:
      <article className="nrbox" key={item.id}>
        <header><span>{labels[item.status]}</span><Report item={item}/></header>
        <h2>{item.title}</h2><By entry={item}/><p>{item.context}</p><bdi>{item.reference}</bdi>
        {item.events.map((r,i)=><section key={i} className="nrevent">
          <strong>{labels[r.decision]}</strong><By entry={r}/><p>{r.text}</p>
          {r.reference&&<p>{kinds[r.evidence]} · <bdi>{r.reference}</bdi></p>}
          {r.limits&&<p>حدود الاستنتاج · {r.limits}</p>}
        </section>)}
        <form onSubmit={e=>{e.preventDefault();void save(e.currentTarget,item)}}>
          <h2>{reviewer?"إضافة مراجعة":"متابعة النقاش"}</h2>
          <label>نوع الرد<select name="decision">{Object.entries(labels).filter(([k])=>k==="comment"||reviewer&&k!=="pending").map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
          <label>التعليق أو خلاصة الدليل<textarea name="text" minLength={3} maxLength={3000} required/></label>
          <label>نوع الدليل<select name="evidence">{Object.entries(kinds).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
          <label>المرجع أو DOI<input name="reference" maxLength={500}/></label>
          <label>حدود الاستنتاج والتعديلات المقترحة<textarea name="limits" maxLength={1200}/></label>
          {reviewer&&<small>اذكر حدود الاستنتاج لأي قرار، وأضف نوع الدليل ومرجعه عند التأييد أو الاعتراض.</small>}
          <Share/><button disabled={busy}>حفظ الرد</button>
          <div role="status">{notice}</div>
        </form>
      </article>}
    </div>
  </>
}
