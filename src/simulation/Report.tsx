import {ResultTools} from "./ResultTools"
import { useState } from "react"
import { createPortal } from "react-dom"
import { Printer } from "lucide-react"
import { Button } from "../components/ui/Button"
import {
  type DataTable,
  type Detail,
  type Range,
  type Evidence,
  type Run,
  type Spec,
  date,
  indicators,
  kindOf,
  methods,
  num,
  stateLabels,
} from "./types"

export function References({ items }: { items: Evidence[] }) {
  if (!items.length) return null
  return (
    <section className="sim-references">
      <h3>مصادر القيم والتعديلات</h3>
      {items.map((e, i) => (
        <div key={i}>
          <b>{e.field}</b>
          {" · "}
          {e.url ? (
            <a href={e.url} target="_blank" rel="noreferrer">
              {e.source}
            </a>
          ) : (
            e.source
          )}
          {e.location && " · " + e.location}
          {e.value && <p>{e.value}</p>}
        </div>
      ))}
    </section>
  )
}
function cell(v: string | number | null) {
  return typeof v === "number" ? num(v) : (v ?? "—")
}
export function Table({ data, all = false }: { data: DataTable; all?: boolean }) {
  const [page, setPage] = useState(0),
    last = Math.max(0, Math.ceil(data.rows.length / 12) - 1),
    p = Math.min(page, last)
  const rows = all ? data.rows : data.rows.slice(p * 12, p * 12 + 12)
  return (
    <section>
      <h4 className="mb-2 font-bold">{data.title}</h4>
      <div className="sim-scroll">
        <table className="sim-table">
          <thead>
            <tr>
              {data.columns.map((s, i) => (
                <th key={i} scope="col">
                  {s}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                {r.map((v, j) => (
                  <td key={j}>{cell(v)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!all && last > 0 && (
        <div className="sim-bar text-sm">
          <button disabled={!p} onClick={() => setPage(p - 1)}>
            السابق
          </button>
          <span>
            {num(p + 1)} / {num(last + 1)}
          </span>
          <button disabled={p >= last} onClick={() => setPage(p + 1)}>
            التالي
          </button>
        </div>
      )}
    </section>
  )
}
function inputs(s: Spec): DataTable[] {
  if (s.schema_version === 2 && s.kind === "design") return []
  if (s.schema_version === 1)
    return [
      {
        title: "إعدادات المسار",
        columns: ["مدة التجربة (دقيقة)", "فاصل الوصول (دقيقة)", "حد الوحدات"],
        rows: [[s.horizon_minutes, s.arrival_interval_minutes, s.max_entities]],
      },
      {
        title: "المراحل",
        columns: ["المرحلة", "الموارد", "الزمن (دقيقة)", "الأدنى", "الأعلى"],
        rows: s.stages.map((v) => [
          v.name,
          v.capacity,
          v.minutes,
          v.duration === "triangular" ? v.minimum : null,
          v.duration === "triangular" ? v.maximum : null,
        ]),
      },
    ]
  if (s.kind === "queue")
    return [
      {
        title: "فترات الخدمة",
        columns: ["الفترة", "من الدقيقة", "إلى الدقيقة", "الموارد"],
        rows: s.periods.map((p) => [p.name, p.start, p.end, p.capacity]),
      },
      {
        title: "الزيارات",
        columns: ["الوصول (دقيقة)", "الخدمة (دقيقة)"],
        rows: s.visits.map((v) => [v.arrival, v.service]),
      },
    ]
  if (s.kind === "schedule")
    return [
      {
        title: "التغطية المطلوبة",
        columns: ["الوردية", "البداية", "النهاية", "المطلوب"],
        rows: s.shifts.map((v) => [v.name, v.start, v.end, v.required]),
      },
      {
        title: "التوافر والتكلفة",
        columns: ["الموظف", "التكلفة / وردية (" + s.currency + ")", "أقصى ورديات", "متاح في"],
        rows: s.staff.map((v) => [v.name, v.cost, v.max_shifts, v.available.join("، ")]),
      },
    ]
  return [
    { title: "التوزيع الأولي", columns: s.states, rows: [s.initial] },
    {
      title: "احتمالات الانتقال · " + num(s.steps) + " خطوة بوحدة " + s.unit,
      columns: ["من / إلى", ...s.states],
      rows: s.transitions.map((r, i) => [s.states[i], ...r]),
    },
  ]
}
function observedRange(range: Range | null, repetitions: number) {
  if (!range) return null
  return repetitions > 1
    ? num(range.mean) + " (" + num(range.min) + " – " + num(range.max) + ")"
    : range.mean
}
function renderedTables(r: Detail): DataTable[] {
  if (r.result?.tables) return r.result.tables
  return [
    {
      title: "أداء المراحل",
      columns: [
        "المرحلة",
        "انشغال الموارد",
        "متوسط انتظار من بدأ الخدمة (دقيقة)",
        "الطابور عند النهاية",
      ],
      rows: (r.result?.stations || []).map((s) => [
        s.name,
        num(s.utilization.mean * 100) + "٪",
        observedRange(s.mean_wait_minutes, r.repetitions),
        observedRange(s.queued_at_end, r.repetitions),
      ]),
    },
  ]
}
function Trend({ table, kind }: { table: DataTable; kind: string }) {
  if (!["cohort", "queue"].includes(kind) || !table || table.rows.length < 2) return null
  const queue = kind === "queue",
    title = queue ? "متوسط الانتظار حسب الفترة" : "تغيّر العدد المتوقع · " + table.columns[1]
  const idx = queue ? 4 : 1,
    points = table.rows.map((r, i) => ({
      x: i,
      y: typeof r[idx] === "number" ? (r[idx] as number) : null,
    }))
  const valid = points.filter((p) => p.y !== null)
  if (!valid.length) return null
  const max = Math.max(1, ...valid.map((p) => p.y)),
    coords = (i: number, y: number) => [12 + (276 * i) / (points.length - 1), 79 - (64 * y) / max]
  let next = true
  const d = points
    .map((p) => {
      if (p.y === null) {
        next = true
        return ""
      }
      const cmd = next ? "M" : "L"
      next = false
      return cmd + coords(p.x, p.y).join(" ")
    })
    .join(" ")
  return (
    <figure className="sim-trend">
      <figcaption>{title}</figcaption>
      <svg viewBox="0 0 300 90" role="img" aria-label={title} preserveAspectRatio="none">
        <path d="M12 10V79H288" stroke="#b0ced8" fill="none" />
        <path
          d={d}
          stroke="#08749a"
          strokeWidth="2.5"
          vectorEffect="non-scaling-stroke"
          fill="none"
        />
        {valid
          .filter((_, i) => points.length < 28 || i === 0 || i === valid.length - 1)
          .map((p) => {
            const [x, y] = coords(p.x, p.y)
            return <circle key={p.x} cx={x} cy={y} r="2" fill="#08749a" />
          })}
      </svg>
      <div dir="ltr" className="flex justify-between text-xs">
        <span>{cell(table.rows[0][0])}</span>
        <span>{cell(table.rows.at(-1)[0])}</span>
      </div>
    </figure>
  )
}
export function comparison(a?: Run, b?: Run): DataTable | null {
  if (!a || !b || a.id === b.id || (a.kind || "process") !== (b.kind || "process")) return null
  if (JSON.stringify(a.scope) !== JSON.stringify(b.scope)) return null
  const rows = indicators(a).flatMap((m) => {
    const other = indicators(b).find((k) => k.key === m.key && k.unit === m.unit)
    return other
      ? [
          [
            m.label + " (" + m.unit + ")",
            m.range ? observedRange(m.range, a.repetitions) : m.value,
            other.range ? observedRange(other.range, b.repetitions) : other.value,
            m.value !== null && other.value !== null ? other.value - m.value : null,
          ],
        ]
      : []
  })
  return rows.length
    ? {
        title: "مقارنة " + a.name + " مع " + b.name,
        columns: ["المؤشر", "الأساسية", "البديلة", "الفرق"],
        rows,
      }
    : null
}
function Sheet({
  run,
  cmp,
  print = false,
}: {
  run: Detail
  cmp: DataTable | null
  print?: boolean
}) {
  const { spec, result } = run
  const tables = renderedTables(run)
  const assumptions = (
    <div className="sim-inputs">
      <p>
        <b>الافتراضات</b> · {spec.assumptions}
      </p>
      <p>
        <b>مصدر الأرقام</b> · {spec.data_source}
      </p>
      {spec.schema_version === 1 && (
        <p>
          التكرارات {num(run.repetitions)} · رقم إعادة التجربة {num(run.seed)}
        </p>
      )}
      {inputs(spec).map((t) => (
        <Table key={t.title} data={t} all={print} />
      ))}
      <References items={run.evidence || []} />
    </div>
  )
  return (
    <article dir="rtl" className="sim-report">
      <header>
        {print && (
          <p>
            نمل · تقرير محاكاة · مرجع التجربة <bdi>{run.id.slice(0, 8)}</bdi>
          </p>
        )}
        <h2>{spec.name}</h2>
        <p className="sim-note">
          {methods[kindOf(spec)]} · {date(run.completed_at || run.created_at)} ·{" "}
          {stateLabels[run.status]}
        </p>
      </header>
      {result && (
        <>
          <div className="sim-metrics">
            {indicators(result).map((m) => (
              <div key={m.key}>
                <p>{m.label}</p>
                <b>{num(m.value)}</b> <small>{m.unit}</small>
                {m.range && run.repetitions > 1 && (
                  <small className="block">
                    المدى {num(m.range.min)} – {num(m.range.max)}
                  </small>
                )}
              </div>
            ))}
          </div>
          <Trend table={tables[0]} kind={kindOf(spec)} />
          {tables.map((t) => (
            <Table key={t.title} data={t} all={print} />
          ))}
          <ul className="sim-note list-disc pr-5">
            {result.limitations.map((v) => (
              <li key={v}>{v}</li>
            ))}
          </ul>
        </>
      )}
      {print && cmp && <Table data={cmp} all />}
      {print ? (
        <>
          <h3>مدخلات النسخة المشغّلة</h3>
          {assumptions}
        </>
      ) : (
        <details className="sim-preview">
          <summary>مدخلات النسخة المشغّلة ومصادرها</summary>
          {assumptions}
        </details>
      )}
    </article>
  )
}
export function Report({ run, cmp }: { run: Detail; cmp: DataTable | null }) {
  return (
    <section>
      <div className="sim-bar">
        <span role="status">{run.message}</span>
        {run.result && (
          <Button variant="secondary" size="sm" onClick={() => window.print()}>
            <Printer size={16} />
            طباعة التقرير / حفظ PDF
          </Button>
        )}
      </div>
      {run.result&&<ResultTools report={{title:run.name,summary:methods[kindOf(run.spec)]+" · "+date(run.completed_at||run.created_at),
        notes:["التكرارات "+run.repetitions+" · رقم إعادة التجربة "+run.seed,run.spec.assumptions,...run.result.limitations],
        tables:[{title:"مؤشرات التجربة",columns:["المؤشر","القيمة","الوحدة","الأدنى","الأعلى"],rows:indicators(run.result).map(m=>[m.label,m.value,m.unit,m.range?.min??null,m.range?.max??null])},
          ...renderedTables(run),...(cmp?[cmp]:[]),...inputs(run.spec)],
        sources:[run.spec.data_source,...(run.evidence||[]).map(e=>[e.field,e.source,e.location,e.value,e.url].filter(Boolean).join(" · "))].filter(Boolean)}}/>}
      <Sheet run={run} cmp={null} />
      {run.result &&
        createPortal(
          <div className="simulation-print">
            <Sheet run={run} cmp={cmp} print />
          </div>,
          document.body,
        )}
    </section>
  )
}
