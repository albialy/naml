import { FormEvent, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Link, useParams, useSearchParams } from "react-router-dom"
import { apiClient } from "../api/client"
import { useAuthStore } from "../store/authStore"
import "./plan-comparison.css"

type Plan = {
  model: {
    sense: "max" | "min"
    variables: [string, number | null, number | null][]
    objective: number[]
    constraints: [string, number[], string, number][]
  }
  values: number[]
}
type Line = { values: number[]; slope: number; intercept: number; score: number }
type AllocationLine = Pick<Line, "slope" | "intercept" | "values">
type Decision = {rate: number; names: string[]; below: AllocationLine; above: AllocationLine}
type Comparison = {
  decision?: Decision | null
  variable: string; rate: number; original_rate: number
  baseline: Line; alternative: Line; difference: number; crossing: number | null; identical: boolean
}
type Study = { plan: Plan; comparison: Comparison | null }
const fmt = (v: number) => v.toLocaleString("ar", { maximumSignificantDigits: 8 })
const names = ["الخطة السابقة", "الخطة الجديدة"]
const colors = ["#285c88", "#ab451c"]

function Scores({ data, unit }: { data: Comparison; unit: string }) {
  const scores = [data.baseline.score, data.alternative.score]
  const low = Math.min(0, ...scores), high = Math.max(0, ...scores)
  const x = (v: number) => 12 + (v - low) / (high - low || 1) * 390
  return <figure><figcaption>قيمة الخطتين بالمعدّل الجديد</figcaption>
    {scores.map((value, i) => <div key={names[i]} className="pc-bar">
      <div><span>{names[i]}</span><strong>{fmt(value)} {unit}</strong></div>
      <svg viewBox="0 0 414 13" aria-hidden="true">
        <rect x={Math.min(x(0), x(value))} y="2" width={Math.abs(x(value) - x(0))} height="9" rx="3" fill={colors[i]} />
        <path d={`M ${x(0)} 0 v13`} stroke="#526476" />
      </svg></div>)}</figure>
}

function Sensitivity({ data, unit }: { data: Comparison; unit: string }) {
  const decision = data.decision
  const crossing = decision?.rate ?? data.crossing
  const lines = decision ? [decision.below, decision.above] : [data.baseline, data.alternative]
  const labels = decision ? lines.map(line => decision.names.map((name, i) =>
    `${name} ${fmt(line.values[i])}`).join("، ")) : names
  const rates = [data.original_rate, data.rate, ...(crossing === null ? [] : [crossing])]
  const low = Math.min(...rates), high = Math.max(...rates)
  const pad = (high - low || Math.max(1, Math.abs(high))) * 0.3
  const left = decision ? Math.max(0, low - pad) : low - pad, right = high + pad
  const at = (line: AllocationLine, rate: number) => line.slope * rate + line.intercept
  const ends = lines.flatMap(line => [at(line, left), at(line, right)])
  const bottom = Math.min(...ends), top = Math.max(...ends)
  const x = (v: number) => 70 + (v - left) / (right - left) * 380
  const y = (v: number) => top === bottom ? 86 : 147 - (v - bottom) / (top - bottom) * 112
  return <figure><figcaption>{decision ? `متى يتغيّر التوزيع الأمثل عند تغيير معدل ${data.variable}؟` : `أثر معدّل ${data.variable} على الخطتين`}</figcaption>
    <p className="pc-note">{unit || "قيمة الهدف"} عند تغيير معدل {data.variable} وثبات بقية المدخلات.</p>
    <svg viewBox="0 0 490 188" role="img" aria-label={`مقارنة الخطتين على نطاق المعدل من ${fmt(left)} إلى ${fmt(right)}`} direction="ltr">
      <path d="M70 26 V153 H450" fill="none" stroke="#8b9ca9" />
      {[left, right].map(v => <text key={v} x={x(v)} y="178" textAnchor="middle">{fmt(v)}</text>)}
      {Array.from(new Set([top, bottom])).map(v => <text key={v} x="60" y={y(v)+4} textAnchor="end">{fmt(v)}</text>)}
      {lines.map((line, i) => <line key={i} x1={x(left)} y1={y(at(line,left))} x2={x(right)} y2={y(at(line,right))} stroke={colors[i]} strokeWidth="3" strokeDasharray={i ? "7 4" : undefined} />)}
      {crossing !== null && <g>
        <line x1={x(crossing)} x2={x(crossing)} y1={y(at(lines[0], crossing))} y2="153" stroke="#425468" strokeDasharray="3 3" />
        <circle cx={x(crossing)} cy={y(at(lines[0], crossing))} r="4" fill="#263749" />
        <text x={x(crossing)} y="172" textAnchor="middle">{fmt(crossing)}</text>
      </g>}
    </svg>
    <div className="pc-legend">{labels.map((name,i) => <span key={name} style={{color:colors[i]}}>{i ? "┄" : "━"} {name}</span>)}</div>
    {decision && <div className="pc-rules">
      <p><strong>عتبة تغيير التوزيع {fmt(decision.rate)}</strong>{unit && " تأكيدات اهتمام في الساعة"}.</p>
      <p>تحت العتبة، التوزيع الأمثل {labels[0]}.</p>
      <p>فوق العتبة، التوزيع الأمثل {labels[1]}.</p>
      <p>عند العتبة يعطي التوزيعان وأي مزيج بينهما نفس القيمة المثلى ({fmt(at(lines[0], decision.rate))}).</p>
    </div>}
    {!decision && <p>{crossing !== null ? `تتساوى الخطتان عند معدل ${fmt(crossing)}.` : data.identical ? "تتساوى الخطتان عند كل معدل." : "لا توجد نقطة تعادل لهاتين الخطتين."}</p>}
  </figure>
}

function StudyBody({ study, staffing, apply }: { study: Study; staffing: boolean; apply: (name: string, rate: number) => void }) {
  const {plan, comparison} = study
  const {model} = plan
  const [variable, setVariable] = useState(comparison?.variable ?? model.variables[0][0])
  const [rate, setRate] = useState(String(comparison?.rate ?? model.objective[0]))
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (rate.trim() && Number.isFinite(Number(rate))) apply(variable, Number(rate))
  }
  return <>
    <section><h2>الخطة المرجعية</h2>
      <div className="pc-table"><table><thead><tr><th>المتغير</th><th>{staffing ? "الساعات الأصلية" : "التوزيع الأصلي"}</th><th>المعدل الأصلي</th><th>أدنى حد</th><th>أعلى حد</th></tr></thead>
      <tbody>{model.variables.map(([name, lo, hi],i) => <tr key={name}><th>{name}</th><td>{fmt(plan.values[i])}</td><td>{fmt(model.objective[i])}</td><td>{lo === null ? "—" : fmt(lo)}</td><td>{hi === null ? "—" : fmt(hi)}</td></tr>)}</tbody></table></div>
      <details><summary>قيود النموذج</summary>{model.constraints.map(([name, coeffs, op, limit]) =>
        <p key={name}>{name} <bdi dir="ltr">{coeffs.map((v,i)=>`(${fmt(v)} × ${model.variables[i][0]})`).join(" + ")} {op} {fmt(limit)}</bdi></p>)}</details>
    </section>
    <form onSubmit={submit}><label>تغيير معدل <select value={variable} onChange={e => {
      setVariable(e.target.value)
      setRate(String(model.objective[model.variables.findIndex(v => v[0] === e.target.value)]))
    }}>{model.variables.map(([name])=><option key={name}>{name}</option>)}</select></label>
      <label>{staffing ? "تأكيدات الاهتمام في الساعة" : "قيمة المعامل الجديدة"}<input required type="number" step="any" min={staffing ? 0 : -1e12} max={1e12} value={rate} onChange={e=>setRate(e.target.value)} /></label>
      <button type="submit">احسب المقارنة</button>
    </form>
    {comparison && <section><h2>نتيجة تغيير معدل {comparison.variable} إلى {fmt(comparison.rate)}</h2>
      <p>الفرق بين الخطتين بالمعدل الجديد <strong>{fmt(comparison.difference)}</strong> {staffing && "تأكيد اهتمام متوقع"}.</p>
      {comparison.decision && comparison.baseline.values.every((v,i) => v === comparison.alternative.values[i]) &&
        <p>الفرق صفر لأن التوزيع السابق يظل أمثل عند هذا المعدّل.</p>}
      <p>التوزيع الجديد {model.variables.map(([name],i)=>`${name} (${fmt(comparison.alternative.values[i])})`).join("، ")}.</p>
      <div className="pc-charts"><Scores data={comparison} unit={staffing ? "تأكيدًا متوقعًا" : ""} /><Sensitivity data={comparison} unit={staffing ? "تأكيدات الاهتمام المتوقعة" : ""} /></div>
    </section>}
  </>
}

export function PlanComparisonPage() {
  const {source} = useParams()
  const [params, setParams] = useSearchParams()
  const user = useAuthStore(s=>s.user?.id)
  const variable = params.get("variable"), rate = params.get("rate")
  const study = useQuery({queryKey:["plan-comparison",user,source,variable,rate], enabled:!!user,
    retry:false, queryFn: async (): Promise<Study> => {
      const url = "/simulation/plans/" + encodeURIComponent(source!)
      if (variable !== null || rate !== null) {
        if (!variable || !rate?.trim() || !Number.isFinite(Number(rate))) throw Error("invalid rate")
        return (await apiClient.post(url,{variable, rate:Number(rate)})).data
      }
      return (await apiClient.get(url)).data
    }})
  const staffing = source === "staffing"
  return <main dir="rtl" className="pc-study">
    <Link to="/simulation">العودة إلى المحاكاة</Link>
    <h1>{staffing ? "كفاءات الموسم · خطط التواصل" : "مقارنة خطط المحادثة"}</h1>
    {staffing && <p>تجربة بأرقام افتراضية لتوزيع عشر ساعات بين المكالمات وواتساب.</p>}
    {study.isPending && <p role="status">جارٍ حساب الخطة…</p>}
    {study.isError && <p role="alert">تعذّر فتح المقارنة أو اعتماد حل لهذا المعدّل. <button onClick={()=>setParams({})}>العودة للخطة الأصلية</button></p>}
    {study.data && <StudyBody key={JSON.stringify([source,variable,rate])} study={study.data} staffing={staffing} apply={(variable,rate)=>setParams({variable,rate:String(rate)})} />}
  </main>
}
