import { useEffect, useState } from "react"
import { Link, useLocation, useSearchParams } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "../api/client"
import { useAuthStore } from "../store/authStore"
import { Button } from "../components/ui/Button"
import { StudyEditor } from "./StudyEditor"
import { Workbench } from "./Workbench"
import { Field, Numeric } from "./fields"
import { Report, References, Table, comparison } from "./Report"
import {
  type Capacity,
  type Detail,
  type Evidence,
  type Run,
  type Scenario,
  type Spec,
  active,
  date,
  kindOf,
  methods,
  problem,
  stateLabels,
} from "./types"
import { peekRequest, clearRequest } from "./handoff"
import "./simulation.css"

export function SimulationPage() {
  const [params] = useSearchParams(),
    location = useLocation(),
    user = useAuthStore((s) => s.user),
    projectId = params.get("project_id")
  return (
    <Workspace
      key={[user?.id, projectId, location.key].join(":")}
      projectId={projectId}
      handoffKey={location.state?.requestKey}
    />
  )
}
function Workspace({ projectId, handoffKey }: { projectId: string | null; handoffKey?: string }) {
  const user = useAuthStore((s) => s.user)
  const cache = useQueryClient()
  const scope = ["simulation", user?.id]
  const [request] = useState(() => peekRequest(handoffKey, user?.id))
  useEffect(() => {
    if (request) clearRequest(handoffKey)
  }, [request, handoffKey])
  const [spec, setSpec] = useState<Spec | null>(null),
    [sources, setSources] = useState<Evidence[]>([]),
    [saved, setSaved] = useState<Scenario | null>(null)
  const [parent, setParent] = useState<string | null>(null),
    [reviewed, setReviewed] = useState(false),
    [reps, setReps] = useState(5),
    [seed, setSeed] = useState(42),
    [requestKey, setKey] = useState(() => crypto.randomUUID())
  const [selected, setSelected] = useState(""),
    [base, setBase] = useState(""),
    [alt, setAlt] = useState(""),
    [draftBusy, setDraftBusy] = useState(false)
  const [conversationEpoch, setConversationEpoch] = useState(0)
  const [transfer, setTransfer] = useState<{
      periods: Capacity[]
      origin?: number | null
      title: string
      id: string
    } | null>(null),
    [notice, setNotice] = useState("")
  const scenarios = useQuery({
    queryKey: [...scope, "scenarios"],
    queryFn: async () => (await apiClient.get("/simulation/scenarios")).data as Scenario[],
  })
  const runs = useQuery({
    queryKey: [...scope, "runs"],
    queryFn: async () => (await apiClient.get("/simulation/runs")).data as Run[],
    refetchInterval: 5000,
  })
  const status = useQuery({
    queryKey: [...scope, "status"],
    queryFn: async () =>
      (await apiClient.get("/simulation/status")).data as {
        available: boolean
        adaptive_available: boolean
      },
    refetchInterval: 10000,
  })
  const detail = useQuery({
    queryKey: [...scope, "run", selected],
    enabled: !!selected,
    queryFn: async () => (await apiClient.get("/simulation/runs/" + selected)).data as Detail,
    refetchInterval: (q) => (active(q.state.data?.status || "") ? 1000 : false),
  })
  function refresh() {
    void cache.invalidateQueries({ queryKey: scope })
  }
  function resetRun() {
    setReviewed(false)
    setKey(crypto.randomUUID())
  }
  function change(next: Spec, refs: Evidence[], fresh = false) {
    setSpec(next)
    setSources(refs)
    setSaved(null)
    resetRun()
    setNotice("")
    if (fresh || (spec && kindOf(next) !== kindOf(spec))) setParent(null)
    save.reset()
    start.reset()
  }
  function manual(next: Spec) {
    // The original source stays visible alongside the current editable values.
    const changed = Object.keys(next).filter(
      (k) => JSON.stringify(next[k]) !== JSON.stringify(spec?.[k]),
    )
    if (!changed.length) return
    const labels: Record<string, string> = {
      visits: "الزيارات",
      periods: "فترات الخدمة",
      shifts: "الورديات",
      staff: "الموظفون",
      stages: "المراحل",
      transitions: "الانتقالات",
      initial: "الأعداد الأولية",
      states: "الحالات",
      assumptions: "الافتراضات",
      data_source: "مصدر الأرقام",
      name: "الاسم",
      steps: "الخطوات",
      unit: "وحدة الزمن",
      currency: "العملة",
      max_entities: "عدد الوحدات",
      arrival_interval_minutes: "فاصل الوصول",
      horizon_minutes: "مدة التجربة",
    }
    const fields = changed.map((k) => labels[k] || k)
    const past = sources.filter((e) => e.source !== "تعديل يدوي" || !fields.includes(e.field))
    change(
      next,
      [
        ...past,
        ...fields.map((field) => ({
          field,
          source: "تعديل يدوي",
          location: "بعد إعداد المسودة",
          value: "القيمة المعتمدة في مدخلات هذه النسخة",
          url: "",
        })),
      ].slice(-80),
    )
  }
  const save = useMutation({
    mutationFn: async () =>
      (
        await apiClient.post("/simulation/scenarios", {
          spec,
          evidence: sources,
          project_id: projectId,
          parent_id: parent,
        })
      ).data as Scenario,
    onSuccess: (s) => {
      setSaved(s)
      setParent(s.id)
      setSpec(s.spec)
      setReviewed(false)
      refresh()
    },
  })
  const start = useMutation({
    mutationFn: async () =>
      (
        await apiClient.post("/simulation/runs", {
          scenario_id: saved.id,
          repetitions: spec.schema_version === 1 ? reps : 1,
          seed: spec.schema_version === 1 ? seed : 0,
          reviewed,
          request_key: requestKey,
        })
      ).data as Detail,
    onSuccess: (d) => {
      setSelected(d.id)
      resetRun()
      refresh()
    },
  })
  const cancel = useMutation({
    mutationFn: (id: string) => apiClient.post("/simulation/runs/" + id + "/cancel"),
    onSuccess: refresh,
  })
  const example = useMutation({
    mutationFn: async (k: string) =>
      (await apiClient.get("/simulation/examples/model/" + k)).data as Spec,
    onSuccess: (s) => {
      change(s, [], true)
      setConversationEpoch((v) => v + 1)
    },
  })
  const busy = draftBusy || save.isPending || start.isPending || example.isPending
  const available =
    spec?.schema_version === 2 ? status.data?.adaptive_available : status.data?.available
  const visible = (runs.data || []).filter((r) => r.project_id === projectId),
    library = (scenarios.data || []).filter((s) => s.project_id === projectId)
  const completed = visible.filter((r) => r.status === "complete"),
    left = completed.find((r) => r.id === base),
    right = completed.find((r) => r.id === alt),
    cmp = comparison(left, right)
  const error = save.error || start.error || cancel.error || example.error
  function open(s: Scenario) {
    setConversationEpoch((v) => v + 1)
    change(structuredClone(s.spec), s.evidence || [])
    setSaved(s)
    setParent(s.id)
  }
  function applyCoverage() {
    if (!transfer || spec?.schema_version !== 2 || spec.kind !== "queue") return
    if ((transfer.origin ?? null) !== (spec.clock_origin ?? null)) {
      setNotice("استخدم جدول ورديات وزيارات بنفس مرجع الساعة أو بنفس نقطة بدء الدقائق.")
      return
    }
    const periods: Capacity[] = []
    let end = 0
    for (const p of transfer.periods) {
      if (p.start > end)
        periods.push({
          name: "خارج الجدول " + periods.length,
          start: end,
          end: p.start,
          capacity: 0,
        })
      periods.push({ ...p })
      end = p.end
    }
    if (
      end !== spec.periods.at(-1)?.end ||
      periods.length > 48 ||
      new Set(periods.map((p) => p.name)).size !== periods.length
    ) {
      setNotice(
        "طابق نهاية الجدول مع نهاية فترة رصد الزيارات، وراجع عدد الفترات وأسماءها قبل تطبيقه.",
      )
      return
    }
    change(
      { ...spec, periods, name: spec.name.slice(0, 82) + " · بعد التوزيع" },
      [
        ...sources,
        {
          field: "الموارد حسب الفترة",
          source: transfer.title,
          location: "تجربة " + transfer.id,
          value: "التغطية الفعلية من جدول الورديات",
          url: "",
        },
      ].slice(-80),
    )
    setTransfer(null)
  }
  return (
    <div className="sim-workspace">
      {projectId && (
        <Link to={"/projects/" + projectId} className="sim-link">
          العودة إلى المشروع
        </Link>
      )}
      <header className="sim-intro">
        <p>نمل / المحاكاة</p>
        <h1>مساحة التجارب</h1>
        <p>صف السؤال أو ارفع البيانات، ثم راجع التجربة وشغّلها.
          <br /><Link className="sim-link" to="/simulation/plans/staffing">كفاءات الموسم · مقارنة خطط التواصل</Link>
          <br /><Link className="sim-link" to="/simulation/vision">جرّب أسئلة الصور من Kaggle</Link>
          <br /><Link className="sim-link" to="/simulation/directions">اختبر ثبات إجابات نمل في تتبّع الاتجاهات</Link>
        </p>
      </header>
      <Workbench
        conversationEpoch={conversationEpoch}
        autoStart={!!request}
        projectId={projectId}
        initialQuestion={request?.question || ""}
        initialFile={request?.file}
        current={spec}
        evidence={sources}
        disabled={busy}
        onBusy={setDraftBusy}
        onDraft={(s, e) => change(s, e)}
        onExample={(k) => example.mutate(k)}
        onSource={(e) => {
          if (sources.length >= 80) {
            setNotice("وصلت إلى حد المراجع لهذه النسخة.")
            return
          }
          setSources((v) => [...v, e])
          setSaved(null)
          resetRun()
          setNotice("أُرفق المقتطف. يمكنك استخدامه في سؤالك التالي وحفظه مع النسخة.")
        }}
      />
      {notice && (
        <p role="status" className="sim-warning">
          {notice}
        </p>
      )}
      {transfer && (
        <section className="sim-panel">
          <b>جدول التغطية من {transfer.title}</b>
          <p className="sim-note">
            افتح تجربة انتظار، أو جهّزها من ملف الزيارات، لتطبيق تغطية الورديات عليها.
          </p>
          <div className="sim-actions">
            <Button
              disabled={busy || spec?.schema_version !== 2 || spec.kind !== "queue"}
              onClick={applyCoverage}
            >
              تطبيق التغطية على الزيارات
            </Button>
            <Button variant="ghost" onClick={() => setTransfer(null)}>
              إلغاء
            </Button>
          </div>
        </section>
      )}
      <div className="sim-layout">
        <section className="sim-panel min-w-0">
          <div className="sim-bar">
            <h2>{spec ? "مراجعة التجربة" : "نماذج للبدء"}</h2>
            {spec && <small>{methods[kindOf(spec)]}</small>}
          </div>
          <div className="sim-actions">
            {[
              ["production", "خط إنتاج"],
              ["workflow", "مسار معاملات"],
              ["queue", methods.queue],
              ["schedule", methods.schedule],
              ["cohort", methods.cohort],
            ].map(([k, label]) => (
              <button
                className="sim-chip"
                disabled={busy}
                key={k}
                onClick={() => example.mutate(k)}
              >
                {label}
              </button>
            ))}
          </div>
          {spec && (
            <form
              onSubmit={(e) => {
                e.preventDefault()
                save.mutate()
              }}
            >
              <fieldset disabled={busy} className="space-y-4">
                <Field
                  label="اسم السيناريو"
                  value={spec.name}
                  set={(name) => manual({ ...spec, name })}
                />
                <StudyEditor key={kindOf(spec)} spec={spec} update={manual} />
                <label className="sim-field">
                  الافتراضات وحدود التجربة
                  <textarea
                    className="glass-input"
                    maxLength={4000}
                    required
                    rows={2}
                    value={spec.assumptions}
                    onChange={(e) => manual({ ...spec, assumptions: e.target.value })}
                  />
                </label>
                <label className="sim-field">
                  مصدر الأرقام
                  <input
                    className="glass-input"
                    maxLength={2000}
                    value={spec.data_source}
                    onChange={(e) => manual({ ...spec, data_source: e.target.value })}
                  />
                </label>
                {sources.length > 0 && (
                  <details className="sim-preview">
                    <summary>الأدلة والمصادر ({sources.length})</summary>
                    <References items={sources} />
                  </details>
                )}
                <Button type="submit" disabled={!!saved} isLoading={save.isPending}>
                  {saved ? "النسخة محفوظة" : parent ? "حفظ نسخة معدلة" : "حفظ السيناريو"}
                </Button>
              </fieldset>
            </form>
          )}
          {saved && spec?.schema_version === 2 && spec.kind === "design" && (
            <p className="sim-note">
              خطة الدراسة محفوظة. أضف البيانات أو وضّح طريقة القياس في المحادثة لإعداد تجربة قابلة
              للتشغيل.
            </p>
          )}
          {saved && !(spec.schema_version === 2 && spec.kind === "design") && (
            <section className="sim-run">
              <h3>تشغيل النسخة المحفوظة</h3>
              {spec.schema_version === 1 && (
                <div className="sim-cells">
                  <Numeric
                    label="عدد التكرارات"
                    value={reps}
                    min={1}
                    max={20}
                    step="1"
                    set={(n) => {
                      setReps(n)
                      resetRun()
                    }}
                  />
                  <Numeric
                    label="رقم إعادة التجربة"
                    value={seed}
                    min={0}
                    max={2147483600}
                    step="1"
                    set={(n) => {
                      setSeed(n)
                      resetRun()
                    }}
                  />
                </div>
              )}
              {!available && !status.isLoading && (
                <p role="status" className="sim-warning">
                  التشغيل غير متاح حاليًا. النسخة محفوظة.
                </p>
              )}
              <label className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={reviewed}
                  onChange={(e) => setReviewed(e.target.checked)}
                />
                راجعت المدخلات والافتراضات وأريد تشغيل هذه النسخة.
              </label>
              <Button
                disabled={
                  busy ||
                  !reviewed ||
                  !available ||
                  (spec.schema_version === 1 &&
                    (!Number.isInteger(reps) ||
                      reps < 1 ||
                      reps > 20 ||
                      !Number.isInteger(seed) ||
                      seed < 0 ||
                      seed > 2147483600))
                }
                isLoading={start.isPending}
                onClick={() => start.mutate()}
              >
                تشغيل التجربة
              </Button>
            </section>
          )}
          {error && (
            <p role="alert" className="sim-error">
              {problem(error)}
            </p>
          )}
        </section>
        <aside className="sim-panel sim-library">
          <h2>السيناريوهات المحفوظة</h2>
          {!library.length && <p className="sim-note">لم تحفظ سيناريو بعد.</p>}
          {library.map((s) => (
            <button
              key={s.id}
              disabled={busy}
              aria-pressed={saved?.id === s.id}
              onClick={() => open(s)}
            >
              <b>{s.spec.name}</b>
              <small>
                {methods[kindOf(s.spec)]} · {s.parent_id ? "نسخة معدلة" : "نسخة أصلية"}
              </small>
            </button>
          ))}
        </aside>
      </div>
      {(scenarios.isError || runs.isError || status.isError) && (
        <p className="sim-warning">
          تعذّر تحميل بعض البيانات. <button onClick={refresh}>إعادة المحاولة</button>
        </p>
      )}
      <section className="sim-panel">
        <h2>التجارب والنتائج</h2>
        {!visible.length && <p className="sim-note">ستظهر التجارب هنا بعد تشغيلها.</p>}
        <div className="sim-runlist">
          {visible.map((r) => (
            <div key={r.id}>
              <button aria-pressed={r.id === selected} onClick={() => setSelected(r.id)}>
                <strong>{r.name}</strong>
                <small>
                  {stateLabels[r.status]} · {date(r.created_at)}
                </small>
              </button>
              {active(r.status) && (
                <button
                  className="sim-remove"
                  disabled={cancel.isPending}
                  onClick={() => cancel.mutate(r.id)}
                >
                  إيقاف
                </button>
              )}
            </div>
          ))}
        </div>
        {detail.isError && <p className="sim-error">تعذر تحميل النتيجة.</p>}
        {detail.data && (
          <>
            <Report
              key={selected}
              run={detail.data}
              cmp={selected === base || selected === alt ? cmp : null}
            />
            {detail.data.result?.coverage && (
              <Button
                variant="secondary"
                onClick={() => {
                  setTransfer({
                    periods: detail.data.result.coverage,
                    origin:
                      detail.data.spec.schema_version === 2 && detail.data.spec.kind === "schedule"
                        ? detail.data.spec.clock_origin
                        : null,
                    title: detail.data.spec.name,
                    id: selected,
                  })
                  window.scrollTo({ top: 0, behavior: "smooth" })
                }}
              >
                اختبار جدول الورديات على الزيارات
              </Button>
            )}
          </>
        )}
      </section>
      {completed.length >= 2 && (
        <section className="sim-panel">
          <h2>مقارنة تجربتين</h2>
          <p className="sim-note">اختر تجربتين من النوع نفسه بأفق زمني ووحدات متوافقة.</p>
          <div className="sim-cells">
            {[
              {
                label: "التجربة الأساسية",
                value: base,
                options: completed,
                set: (v: string) => {
                  setBase(v)
                  setAlt("")
                },
              },
              {
                label: "التجربة البديلة",
                value: alt,
                options: completed.filter(
                  (r) => r.id !== base && (r.kind || "process") === (left?.kind || "process"),
                ),
                set: setAlt,
              },
            ].map((x) => (
              <label key={x.label} className="sim-field">
                {x.label}
                <select
                  className="glass-input"
                  aria-label={x.label}
                  value={x.value}
                  onChange={(e) => x.set(e.target.value)}
                >
                  <option value="">اختر تجربة</option>
                  {x.options.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} · {date(r.created_at)}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
          {left && right && !cmp && (
            <p className="sim-warning">
              اختلف الأفق الزمني أو الوحدات أو تعريف المؤشرات. اختر تجربتين متوافقتين للمقارنة.
            </p>
          )}
          {cmp && (
            <>
              <Table data={cmp} />
              <button className="sim-link" onClick={() => setSelected(base)}>
                فتح التقرير الأساسي مع المقارنة
              </button>
            </>
          )}
        </section>
      )}
    </div>
  )
}
