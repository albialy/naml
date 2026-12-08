import { useEffect, useRef, useState } from "react"
import { createPortal } from "react-dom"
import { directionQuestions, directionsSource, matchesDirectionAnswer, type TrialQuestion } from "./directions"
import "./simulation.css"
import "./direction-trial.css"

type Status = "pending" | "complete" | "failed"
type Attempt = {
  id: string
  question: string
  status: Status
  answer?: string
  conversation?: string
}
export interface TrialGateway {
  ask(prompt: string, image?: string): Promise<{ id: string; conversation: string }>
  read(id: string, signal: AbortSignal): Promise<{ status: Status; answer?: string }>
}

function verdict(attempt: Attempt, questions: TrialQuestion[]) {
  if (attempt.status === "pending") return "قيد التشغيل"
  if (attempt.status === "failed") return "تعذّر إكمالها"
  const q = questions.find((q) => q.id === attempt.question)!
  return matchesDirectionAnswer(attempt.answer!, q) ? "إجابة مطابقة" : "إجابة غير مطابقة"
}

function readAttempts(key: string, questions: TrialQuestion[]): Attempt[] {
  try {
    const stored = JSON.parse(sessionStorage.getItem(key) || "[]")
    return Array.isArray(stored) ? stored.filter((row) =>
      row && questions.some((q) => q.id === row.question) &&
      typeof row.id === "string" && ["pending", "complete", "failed"].includes(row.status) &&
      (row.status !== "complete" || typeof row.answer === "string") &&
      (!row.conversation || typeof row.conversation === "string")
    ) : []
  } catch {
    return []
  }
}

export function DirectionTrial({ storageKey, gateway, questions = directionQuestions }: {
  storageKey: string; gateway?: TrialGateway; questions?: TrialQuestion[];
}) {
  const visual = !!questions[0].image
  const title = visual ? "هل يقرأ نمل تفاصيل الصورة؟" : "هل يتتبّع نمل الاتجاهات بدقة؟"
  const attribution = visual
    ? "صور أصلية من Google DeepMind، وترجمة عربية لثلاثة أسئلة من Humanity’s First Exam."
    : "ترجمة عربية للمجموعة 308 من Humanity’s First Exam، من Google DeepMind."
  const [attempts, setAttempts] = useState(() => readAttempts(storageKey, questions))
  const [selected, setSelected] = useState(() =>
    attempts.find((a) => a.status === "pending")?.question || questions[0].id
  )
  const [draft, setDraft] = useState("")
  const [copyNote, setCopyNote] = useState("")
  const [startNote, setStartNote] = useState("")
  const [starting, setStarting] = useState(false)
  const [readError, setReadError] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const zoom = useRef<HTMLDialogElement>(null)
  const lock = useRef(false)
  const mounted = useRef(false)
  const question = questions.find((q) => q.id === selected)!
  const pending = attempts.find((a) => a.status === "pending")
  const completed = attempts.filter((a) => a.status === "complete")
  const correct = completed.filter((a) => matchesDirectionAnswer(a.answer!, questions.find((q) => q.id === a.question)!))
  const tested = new Set(completed.map((a) => a.question)).size
  const history = attempts.filter((a) => a.question === selected).slice().reverse()

  useEffect(() => {
    try { sessionStorage.setItem(storageKey, JSON.stringify(attempts)) } catch { /* The current page still works. */ }
  }, [storageKey, attempts])

  useEffect(() => {
    mounted.current = true
    const recover = () => setAttempts(readAttempts(storageKey, questions))
    window.addEventListener(storageKey, recover)
    return () => { mounted.current = false; window.removeEventListener(storageKey, recover) }
  }, [storageKey, questions])

  useEffect(() => {
    if (!gateway || !pending) return
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    setReadError(false)
    async function poll() {
      try {
        const reply = await gateway.read(pending.id, controller.signal)
        if (controller.signal.aborted) return
        if (reply.status === "pending") {
          timer = setTimeout(poll, 2500)
        } else {
          setAttempts((rows) => rows.map((a) => a.id === pending.id ? { ...a, ...reply } : a))
        }
      } catch {
        if (!controller.signal.aborted) setReadError(true)
      }
    }
    void poll()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [gateway, pending, refresh])

  function select(id: string) {
    setSelected(id)
    setCopyNote("")
    setStartNote("")
    setDraft("")
  }
  async function ask() {
    if (!gateway || lock.current || pending) return
    lock.current = true
    setStarting(true)
    setStartNote("")
    try {
      const session = await gateway.ask(question.prompt, question.image)
      const next: Attempt = { ...session, question: question.id, status: "pending" }
      if (mounted.current) {
        setAttempts((rows) => [...rows, next])
      } else {
        // The chat may finish opening after the user navigates away from this page.
        try {
          sessionStorage.setItem(storageKey, JSON.stringify([...readAttempts(storageKey, questions), next]))
          window.dispatchEvent(new Event(storageKey))
        } catch { /* The conversation is still available in chat history. */ }
      }
    } catch {
      setStartNote("تعذّر تأكيد بدء المحاولة. راجع المحادثات الأخيرة قبل إعادة الإرسال.")
    } finally {
      lock.current = false
      setStarting(false)
    }
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(question.prompt)
      setCopyNote("نُسخ السؤال.")
    } catch {
      setCopyNote("حدّد نص السؤال وانسخه يدويًا.")
    }
  }
  function gradePasted() {
    if (!draft.trim()) return
    setAttempts((rows) => [...rows, { id: crypto.randomUUID(), question: question.id, status: "complete", answer: draft }])
    setDraft("")
  }

  return (
    <section className="direction-trial" dir="rtl" lang="ar" aria-label={title}>
      <header>
        <p lang="en" dir="ltr">Humanity’s First Exam</p>
        <h1>{title}</h1>
        <p>{visual ? "اختر صورة وجرّب سؤالها. بعد الإجابة تقدر تقارن الرد بالمرجع المنشور."
          : "أربع مسائل منشورة عن المهارة نفسها. جرّب كل مسألة في محادثة مستقلة، ثم أعد أي محاولة لترى هل يتكرر النجاح."}</p>
      </header>
      <section className="dir-card" aria-label="المسائل">
        <nav aria-label="اختر مسألة">
          {questions.map((q) => (
            <button key={q.id} aria-pressed={selected === q.id} onClick={() => select(q.id)}>{q.title}</button>
          ))}
        </nav>
        <h2>{question.title}</h2>
        {question.image && <>
          <button type="button" className="dir-zoom" onClick={() => zoom.current?.showModal()} aria-label="تكبير صورة السؤال">
            <img decoding="async" loading="lazy" className="dir-image" src={question.image} alt={"الصورة الأصلية لسؤال " + question.title} />
          </button>
          <dialog ref={zoom} aria-label={"صورة " + question.title}>
            <button type="button" onClick={() => zoom.current?.close()}>إغلاق الصورة</button>
            <img decoding="async" loading="lazy" src={question.image} alt={question.title} />
          </dialog>
        </>}
        <p className="dir-prompt">{question.prompt}</p>
        {gateway ? (
          <div className="dir-actions">
            <button className="dir-primary" onClick={ask} disabled={starting || !!pending}>
              {starting ? "جارٍ فتح المحادثة…" : visual ? "أرسل الصورة والسؤال إلى نمل" : "شغّل المسألة في محادثة جديدة"}
            </button>
          </div>
        ) : (
          <>
            <div className="dir-actions">
              <button className="dir-primary" onClick={copy}>نسخ السؤال</button>
              {question.image && <a href={question.image} download={question.id + "." + question.image.split(".").pop()}>تنزيل الصورة الأصلية</a>}
              <a href="https://naml.onrender.com/" target="_blank" rel="noopener noreferrer">فتح نمل في محادثة جديدة ↗</a>
            </div>
            {visual && <p>للتجربة اليدوية، نزّل الصورة وانسخ السؤال ثم أرسلهما معًا في محادثة تدعم الصور. ويمكنك كتابة إجابتك هنا لتختبر نفسك.</p>}
            {copyNote && <p role="status">{copyNote}</p>}
            <label>{visual ? "الإجابة المراد تصحيحها" : "رد نمل الكامل"}
              <textarea value={draft} onChange={(e) => setDraft(e.target.value)} dir="auto"
                placeholder="الصق الرد كما وصلك، ثم اضغط تصحيح الرد." />
            </label>
            <div><button onClick={gradePasted} disabled={!draft.trim()}>تصحيح الرد</button></div>
          </>
        )}
        {startNote && <p role="alert">{startNote}</p>}
        {pending && (
          <div className="dir-actions" role="status">
            <span>{readError ? "تعذرت قراءة حالة المحاولة." : "بانتظار رد نمل…"} {questions.find((q) => q.id === pending.question)?.title}</span>
            {readError && <button onClick={() => setRefresh((n) => n + 1)}>أعد جلب الرد</button>}
          </div>
        )}
        {history.length > 0 && (
          <section aria-label="محاولات هذه المسألة" aria-live="polite">
            <h3>محاولات هذه المسألة</h3>
            {history.map((a, i) => (
              <article key={a.id}>
                <strong>محاولة {history.length - i} · {verdict(a, questions)}</strong>
                {a.status === "complete" && <>
                  <div>{visual && !gateway ? "الإجابة المدخلة" : "رد نمل"} <bdi>{a.answer || "رد فارغ"}</bdi></div>
                  <div>المرجع <bdi dir="ltr">{question.reference}</bdi></div>
                </>}
                {gateway && a.conversation && <a href={"/conversation/" + encodeURIComponent(a.conversation)} target="_blank" rel="noopener noreferrer">افتح المحادثة ↗</a>}
              </article>
            ))}
          </section>
        )}
      </section>
      <section className="dir-card dir-score" aria-label="نتيجة التجربة">
        <h2>نتيجة التجربة</h2>
        <p aria-live="polite">{completed.length ? <>المسائل المجرّبة <b>{tested} / {questions.length}</b> · المحاولات المطابقة <b>{correct.length} / {completed.length}</b></> : "تظهر النتيجة بعد أول محاولة مكتملة."}</p>
        <p>{visual ? "في أسئلة العدّ تُقبل الأرقام العربية والإنجليزية. في سؤال اللافتة تُطابق الألوان بالترتيب."
          : "التصحيح يطابق ترتيب الرموز وصيغة الإجابة المطلوبة. تُقبل الفاصلة العربية أو الإنجليزية والمسافات حولها."} تدخل المحاولات المكتملة فقط في الحساب. يحتفظ هذا التبويب بسجل المحاولات.</p>
        {completed.length > 0 && <div><button onClick={() => window.print()}>طباعة التقرير / حفظ PDF</button></div>}
      </section>
      <footer>{attribution} النتيجة تخص محاولاتك هنا.
        <a href={directionsSource} target="_blank" rel="noopener noreferrer">بيانات Kaggle</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>
      </footer>
      {completed.length > 0 && createPortal(
        <div className="simulation-print" dir="rtl" lang="ar">
          <section className="sim-report">
            <h1>{visual ? "تقرير أسئلة الصور" : "تقرير تتبّع الاتجاهات في نمل"}</h1>
            <p>اكتملت {completed.length} محاولة، طابقت {correct.length} منها المرجع. شملت التجربة {tested} من {questions.length} مسائل.</p>
            <table><thead><tr><th>المسألة</th><th>{visual && !gateway ? "الإجابة المدخلة" : "رد نمل"}</th><th>المرجع</th><th>الحالة</th></tr></thead>
              <tbody>{attempts.map((a) => {
                const q = questions.find((q) => q.id === a.question)!
                return <tr key={a.id}><td>{q.title}</td><td><bdi>{a.answer || "—"}</bdi></td>
                  <td><bdi dir="ltr">{a.status === "complete" ? q.reference : "—"}</bdi></td><td>{verdict(a, questions)}</td></tr>
              })}</tbody>
            </table>
            <p>{attribution}
              {" "}<a href={directionsSource}>بيانات Kaggle</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></p>
          </section>
        </div>, document.body)}
    </section>
  )
}
