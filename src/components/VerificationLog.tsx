import {ResultTools,stepsTable} from "../simulation/ResultTools"
import {useState} from "react"
import {useQuery} from "@tanstack/react-query"
import {apiClient} from "../api/client"
import {useAuthStore} from "../store/authStore"

const states:Record<string,string>={
  provider_auth:"رفضت خدمة الحساب صلاحية الوصول. راجع إعدادات الاتصال.",
  provider_limit:"بلغت الخدمة الخارجية حد الطلبات. انتظر قبل المحاولة مجددًا.",
  provider_error:"تعذّر الحصول على رد ناجح من الخدمة الخارجية.",
  reply_cut:"انقطع الرد عند حد التوليد قبل اكتمال البرنامج.",
  reply_empty:"لم تُرجع الخدمة برنامجًا.",
  json_error:"تعذّر قراءة صيغة البرنامج المرسل.",
  no_plan:"لم يقترح النموذج خطة حسابية للمعطيات.",
  schema_error:"بنية المدخلات أو خطوات البرنامج غير صالحة.",
  source_error:"تعذّرت مطابقة رقم مع مصدره المحدد.",
  unit_error:"صيغة الوحدات غير صالحة أو الوحدات غير متوافقة.",
  percent_error:"استُخدمت نسبة مئوية بطريقة غير صالحة.",
  step_error:"عملية غير مدعومة أو إشارة إلى خطوة غير موجودة.",
  zero_division:"حاول البرنامج القسمة على صفر.",
  unused_steps:"توجد مدخلات أو خطوات لا تؤثر في النتيجة.",
  program_size:"تجاوز البرنامج حد الحجم المسموح.",
  number_limit:"تجاوزت العملية حدود الحساب الآمن.",
  internal_error:"حدث خطأ داخلي أثناء فحص البرنامج.",
  arithmetic_only:"نُفّذت العمليات فقط",scope_checked:"طابقت النتيجة حساب نطاق العطل",
  scope_blocked:"توقّف الحساب لمراجعة القيود",execution_failed:"تعذّر التنفيذ",
  citations_only:"تمت مطابقة الاقتباسات فقط",incomplete:"تنفيذ غير مكتمل",
  review_failed:"تعذّرت المراجعة",not_reviewed:"دون مراجعة نقدية",
  revision_pending:"صياغة معدّلة تحتاج مراجعة",issues:"رصد الناقد ملاحظات",reviewed:"اكتملت المراجعة"
}
const critics:Record<string,string>={same:"نفس النموذج",distinct_id:"معرّف نموذج مختلف",unknown:"الاستقلال غير معلوم",none:"—"}
const methods:Record<string,string>={strict:"حساب صارم",excerpts:"تحليل مقاطع",linear_program:"تحسين خطي",team:"فريق",vision:"صور",single:"فردي",direct:"مباشر",research:"بحث",clarify:"استيضاح"}
type Execution={run:string;model:string;attempt:number;seconds?:number;tokens?:number;status?:number;detail?:string;benchmark?:boolean;
  trace?:{value:string;formula:string;unit:string}[];operations?:(string|number)[][]}
function Run({data:d}:{data:Execution}){
  return <details className="naml-run"><summary>تفاصيل التنفيذ · {d.attempt?"محاولة "+d.attempt:"إعادة تنفيذ محلية"} {d.benchmark&&" · اختبار"}</summary>
    <p><bdi>{d.model}</bdi> · {d.seconds??"—"} ثانية · {d.tokens??"—"} توكن {d.status&&<bdi>HTTP {d.status}</bdi>}</p>
    <small>رقم التجربة <bdi>{d.run.slice(0,10)}</bdi></small>
    {!!d.trace?.length&&<ResultTools report={{title:"سجل الحساب",summary:d.trace.at(-1)!.value+" "+d.trace.at(-1)!.unit,notes:["التجربة "+d.run.slice(0,10),d.attempt?"المحاولة "+d.attempt:"إعادة تنفيذ محلية"],tables:[stepsTable(d.trace)]}}/>}
    {d.detail&&<p>{d.detail}</p>}
    {d.trace?.length?<ol>{d.trace.map((t,i)=><li key={i}><bdi dir="ltr">#{i+1} · {t.formula} = {t.value}</bdi> {t.unit}</li>)}</ol>:
     !!d.operations?.length&&<details><summary>العمليات المقترحة المرفوضة</summary><pre dir="ltr">{d.operations.map(s=>s.join(" ")).join("\n")}</pre></details>}
  </details>
}
type Row={execution?:Execution;method:string;at:string;state:string;critic:string;severity:number|null;shape?:string}
export function VerificationLog({owner}:{owner?:string}){
  const viewer=useAuthStore(s=>s.user)
  const [open,setOpen]=useState(false)
  const log=useQuery<Row[]>({queryKey:["verification",viewer?.id,owner],enabled:open&&!!viewer,
    retry:false,staleTime:0,queryFn:async({signal})=>(await apiClient.get("/simulation/context/verification",{signal,params:{owner}})).data})
  return <details dir="rtl" className="mt-3 rounded-xl bg-sky-50 p-3" onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary className="cursor-pointer font-bold">سجل التحقق</summary>
    {open&&<>
      <p className="text-sm my-2">آخر ٨٠ عملية مسجّلة للحساب عبر مشاريعه. اكتمال المراجعة لا يضمن صحة الاستنتاج.</p>
      <button type="button" className="alt sim-chip" disabled={log.isFetching} onClick={()=>log.refetch()}>تحديث السجل</button>
      {log.isError?<p>تعذّر تحميل السجل.</p>:log.isFetching?<p>جارٍ التحميل…</p>:!log.data?.length?<p>لا توجد عمليات مسجّلة بعد.</p>:
        <div className="max-h-80 overflow-auto">{log.data.map((r,i)=><div key={i} className="border-b py-3">
          <strong>{states[r.state]||"غير محدد"}</strong>
          <div className="text-sm">{new Date(r.at).toLocaleString("ar-EG")} · {methods[r.method]||"مهمة"}</div>
          {viewer?.role==="super_admin"&&r.execution&&<Run data={r.execution}/>}
          {r.severity!==null&&<div>شدة ملاحظات الناقد {r.severity} من ١٠</div>}
          {viewer?.role==="super_admin"&&r.critic!=="none"&&<small>المراجعة · {critics[r.critic]}</small>}
          {viewer?.role==="super_admin"&&r.shape&&<small>بصمة الخطوات · <bdi>{r.shape}</bdi></small>}
        </div>)}</div>}
    </>}
  </details>
}
