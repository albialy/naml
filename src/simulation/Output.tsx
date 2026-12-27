import {ResultTools} from "./ResultTools"
import {Duration} from "./Duration"
import { useState } from "react"
import Markdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { fields, titles, suggest, solve, type Values } from "./capacity"
import "./output.css"

export function RichText({text}:{text:string}){
  return <div className="nm-prose" dir="rtl"><Markdown skipHtml remarkPlugins={[remarkGfm]}
    components={{img:()=>null,a:({children})=><span>{children}</span>,
      table:({children})=><div className="nm-scroll"><table>{children}</table></div>,
      code:({children})=><code dir="ltr">{children}</code>}}>
    {text.replace(/^([ \t]*)\\([-*]) /gm,"$1$2 ").replace(/\\\*\\\*/g,"**")}
  </Markdown></div>
}
const workers=(n:number)=>n===0?"بدون إضافة":n===1?"عامل واحد":n===2?"عاملان":fmt(n)+" "+(n<=10?"عمال":"عاملًا")
const fmt=(n:number)=>n.toLocaleString("en-US",{maximumFractionDigits:4})
export function Capacity({question, excerpts}:{question:string;excerpts:string[]}){
  const [initial]=useState(()=>suggest(question,excerpts))
  const [values,setValues]=useState<Values>(initial.values)
  const [error,setError]=useState("")
  const [out,setOut]=useState<ReturnType<typeof solve>|null>(null)
  const [example,setExample]=useState(false)
  const [editing,setEditing]=useState(true)
  function check(){
    try {setOut(solve(values));setError("");setEditing(false)}
    catch(e){setOut(null);setError((e as Error).message)}
  }
  return <section dir="rtl" className="nm-card">
    <div className="nm-top"><strong>حساب الطاقة الإنتاجية</strong><span>حساب محلي</span></div>
    {editing && <>{!example && <><p>راجع القيم المقترحة قبل الحساب. أدخل صفرًا لأي خسارة غير موجودة.</p>
    <button type="button" className="sim-chip" onClick={()=>{
      if(Object.values(values).some(Boolean) && !window.confirm("استبدال قيم الحاسبة بمثال التعبئة؟"))return
      setExample(true)
      setValues({stations:"15",cycle:"3",shift:"435",rest:"0",affected:"2",down:"120",waste:"0",target:"2200"})
      setError("")
    }}>تجربة مثال التعبئة</button></>}
    <details open={!example}>
    <summary>{example?"مثال التعبئة · تعديل بيانات المثال":"بيانات المحطات"}</summary>
    <div className="nm-grid">{fields.filter(k=>k!=="down").map(k=><label key={k}>{titles[k]}
      <input dir="ltr" inputMode="decimal" aria-label={titles[k]} maxLength={10} value={values[k]}
       onChange={e=>{setValues({...values,[k]:e.target.value});setOut(null);setError("")}}/>
      <small>{values[k]===initial.values[k]?initial.origins[k]:"تعديل يدوي"}</small></label>)}</div>
    </details>
    <Duration values={values} change={down=>{setValues({...values,down});setError("");setOut(null)}}/>
    {!example && <small>{values.down===initial.values.down?initial.origins.down:"تعديل يدوي"}</small>}
    <p>لكل عامل محطة مستقلة تعمل بالتوازي. العطل يقع أثناء العمل الفعلي ويخص المحطات المحددة فقط. المحطات الإضافية تعمل الوردية كاملة بعد الاستراحة.</p>
    {error && <p className="nm-error" role="alert">{error}</p>}
    <button type="button" className="nm-primary" onClick={check}>اعتماد القيم وحساب الحد الأدنى</button></>}
    {!editing && out && <div aria-live="polite">
      <div className="nm-verdict">{out.extra?<>المطلوب {workers(out.extra)} مع محطة لكل عامل</>:"الطاقة الحالية تكفي لتحقيق الهدف في المتوسط"}</div>
      <div className="nm-stats">{[["الصالح حاليًا",out.actual],["العجز المتوقع",out.gap],["بعد الإضافة",out.after]].map(([label,v])=><div key={label}><small>{label}</small><b dir="ltr">{fmt(Number(v))}</b></div>)}</div>
      <ResultTools report={{title:"حاسبة المحطات المتوازية",summary:"الإنتاج الصالح المتوقع "+fmt(out.actual)+" وحدة",
        notes:["الهدف "+fmt(out.target)+" · العجز "+fmt(out.gap),"العمال الإضافيون "+out.extra+" · الإنتاج بعد الإضافة "+fmt(out.after),"الهدر "+values.waste+"% · الإنتاج الخام "+fmt(out.gross),"النتائج بعد الهدر متوسطات متوقعة."],
        tables:[{title:"توزيع وقت العمل",columns:["حالة المحطة","عدد المحطات","دقائق العمل","إنتاج المحطة"],rows:[["سليمة",out.normal,out.net,out.full],["بها عطل",out.affected,out.net-out.down,out.partial]]}]}}/>
      <h4>توزيع وقت العمل</h4>
      <div className="nm-scroll nm-cap-table"><table><thead><tr><th>المحطات</th><th>دقائق العمل</th><th>الإنتاج الخام</th></tr></thead>
      <tbody>{[[out.normal,"سليمة",out.net,out.full],[out.affected,"بها عطل",out.net-out.down,out.partial]].map(([n,s,t,v])=><tr key={s}><td>{n} {s}</td><td>{t}</td><td><bdi dir="ltr">{n} × {v} = {fmt(Number(n)*Number(v))}</bdi></td></tr>)}</tbody></table></div>
      <p>الإجمالي قبل الهدر <bdi>{fmt(out.gross)}</bdi> وحدة. نسبة الهدر <bdi>{values.waste}%</bdi>.</p>
      <h4>اختبار الحد الأدنى مقابل هدف {fmt(out.target)}</h4>
      {out.prior!==null && <p>{workers(out.extra-1)} · الإنتاج <bdi>{fmt(out.prior)}</bdi> وحدة، أقل من المطلوب.</p>}
      <p className="nm-pass">✓ {workers(out.extra)} · الإنتاج <bdi>{fmt(out.after)}</bdi> وحدة. يتحقق الهدف في المتوسط.</p>
      <small>القيم بعد الهدر متوسطات متوقعة. الحساب يفترض توافر المواد واستئناف العمل بعد التوقف، ولا يضمن نتيجة كل وردية.</small>
      <div><button type="button" className="sim-chip" onClick={()=>setEditing(true)}>مراجعة القيم وتعديلها</button></div>
    </div>}
  </section>
}
