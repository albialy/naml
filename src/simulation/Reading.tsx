import { RichText } from "./Output"
import { useEffect, useState } from "react"
import { useAuthStore } from "../store/authStore"
import { apiClient } from "../api/client"

type Job = {
  id: string
  state: "ready" | "queued" | "running" | "done" | "failed"
  files: string[]
  question: string
  estimated: number
  usd: number
  ceiling: number
  answer?: string
  message?: string
  usage_usd?: number
  input_tokens?: number
  output_tokens?: number
}
const labels = { ready: "بانتظار موافقتك", queued: "في الطابور", running: "جارٍ التحليل", done: "اكتملت القراءة", failed: "توقفت القراءة" }
const base = "/simulation/reading"
const max = 24 * 1024 * 1024
const running = (j: Job) => j.state === "running" || j.state === "queued"

export function Reading({ projectId, useText }: { projectId: string | null; useText: (s: string) => void }) {
  const user = useAuthStore(s => s.user)
  const params = { project_id: projectId }
  const [jobs, setJobs] = useState<Job[]>([])
  const [enabled, setEnabled] = useState<boolean>()
  const [files, setFiles] = useState<File[]>([])
  const [question, setQuestion] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [tick, setTick] = useState(0)
  const refresh = () => setTick(v => v + 1)
  useEffect(() => {
    const handle = new AbortController()
    let timer: number | undefined
    async function poll() {
      try {
        const { data } = await apiClient.get<{enabled: boolean; jobs: Job[]}>(base, {params, signal: handle.signal})
        if (handle.signal.aborted) return
        setJobs(data.jobs)
        setEnabled(data.enabled)
        if (data.jobs.some(running)) timer = window.setTimeout(poll, 4000)
      } catch {
        if (!handle.signal.aborted) setError("تعذر تحديث القراءات. أعد تحميل القائمة قبل إرسال أي طلب آخر.")
      }
    }
    void poll()
    return () => { handle.abort(); window.clearTimeout(timer) }
  }, [projectId, tick])

  async function act(job?: Job, remove = false) {
    if (busy) return
    setError("")
    setBusy(true)
    try {
      if (job) {
        if (remove) {
          if (!window.confirm("حذف القراءة؟ قد يحتسب المزوّد الطلب الذي بدأ بالفعل.")) return
          await apiClient.delete(base + "/" + job.id, {params})
        } else await apiClient.post(base + "/" + job.id + "/confirm", {}, {params})
      } else {
        if (files.length > 24 || files.reduce((s,f) => s + f.size, 0) > max) throw new Error("اختر حتى ٢٤ ملفًا ضمن ٢٤ ميبيبايت.")
        const sources: {name: string; text: string}[] = []
        for (const file of files) {
          let text: string
          try { text = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer()) }
          catch { throw new Error("تعذرت قراءة " + file.name + " بترميز UTF-8.") }
          sources.push({name:file.name, text})
        }
        await apiClient.post(base, {question, files:sources}, {params, timeout:120000})
        setFiles([])
        setQuestion("")
      }
      refresh()
    } catch (e: any) {
      const detail = e?.response?.data?.detail
      setError(typeof detail === "string" ? detail : e?.isAxiosError ? "تعذر تأكيد حالة الطلب. حدّث القائمة." : e.message)
    } finally { setBusy(false) }
  }

  if (!enabled && !jobs.length && !error) {
    if (enabled === false && user?.role === "super_admin") return <details className="sim-panel">
      <summary className="cursor-pointer">قراءة ملفات كبيرة · غير مفعّلة</summary>
      <p>معرّف حسابك للتفعيل على الخادم <bdi>{user.id}</bdi></p>
    </details>
    return null
  }
  return <details className="sim-panel min-w-0" dir="rtl">
    <summary className="cursor-pointer font-bold">قراءة ملفات كبيرة {jobs.some(running) && " · قيد التنفيذ"}</summary>
    <div className="mt-3 space-y-3">
      <p className="sim-note">اختر حتى ٢٤ ملفًا نصيًا بترميز UTF-8 ضمن ٢٤ ميبيبايت للطلب. ملفات PDF وExcel لها مسار الاستيراد المعتاد. يحفظ نمل الطلب لمدة ساعة للمراجعة، وتبقى النتيجة يومًا. تجنّب البيانات الحساسة والمفاتيح السرية.</p>
      {enabled && !jobs.some(j => running(j) || j.state === "ready") && <div className="space-y-2">
        <input className="max-w-full" type="file" aria-label="اختر الملفات النصية" multiple accept=".txt,.md,.csv,.json,.py,.ts,.tsx,.js,.log,.xml,.html" onChange={e => {setFiles(Array.from(e.target.files || [])); e.target.value=""}}/>
        {files.length > 0 && <p className="break-words">{files.map(f => f.name).join("، ")}</p>}
        <textarea className="glass-input w-full" rows={2} maxLength={4000} value={question} aria-label="سؤال القراءة" placeholder="ما القيود والأرقام اللازمة للمحاكاة؟" onChange={e=>setQuestion(e.target.value)}/>
        <button className="sim-chip" disabled={busy || !question.trim() || !files.length} onClick={()=>act()}>{busy ? "جارٍ التجهيز…" : "رفع إلى نمل وتقدير التكلفة"}</button>
      </div>}
      <button className="sim-link" disabled={busy} onClick={()=>{ setError(""); refresh() }}>تحديث القائمة</button>
      {error && <p role="alert">{error}</p>}
      {jobs.map(j => <article key={j.id} className="rounded-xl border p-3 space-y-2 break-words">
        <strong aria-live="polite">{labels[j.state]} · {j.files.join("، ")}</strong>
        <p>{j.question}</p>
        {j.state === "ready" && <>
          <p>تقدير تقريبي للمدخلات {j.estimated.toLocaleString()} توكن. مع حجز الرد نحو {j.usd.toFixed(5)} دولار. عند استهلاك النافذة الكاملة نحو {j.ceiling.toFixed(5)} دولار وفق أسعار النسخة.</p>
          <p>الموافقة ترسل نصوص الملفات والسؤال إلى SubQ وقد تخصم من رصيد الحساب.</p>
          <button className="sim-chip" disabled={busy || !enabled} onClick={()=>act(j)}>أوافق وأبدأ القراءة</button>
        </>}
        {j.message && <p>{j.message}</p>}
        {j.answer && <>
          <div className="max-h-80 overflow-auto"><RichText text={j.answer}/></div>
          {j.usage_usd != null && <p>المدخلات {j.input_tokens} · المخرجات {j.output_tokens} · تكلفة تقريبية {j.usage_usd.toFixed(6)} دولار</p>}
          <p className="sim-note">راجع الأرقام قبل الاستخدام. لن تُرسل النتيجة تلقائيًا إلى محادثة المحاكاة.</p>
          {j.answer.length <= 6000 && <button className="sim-chip" onClick={()=>useText(j.answer!)}>نقل إلى مسودة السؤال</button>}
          <button className="sim-chip" onClick={()=>navigator.clipboard.writeText(j.answer!).catch(()=>setError("حدد النص وانسخه يدويًا."))}>نسخ النص</button>
        </>}
        <button className="sim-link" disabled={busy} onClick={()=>act(j,true)}>{running(j) ? "إلغاء وحذف" : "حذف القراءة"}</button>
      </article>)}
    </div>
  </details>
}
