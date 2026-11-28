import { Field, Numeric, Rows } from "./fields"
import { ProcessEditor } from "./ProcessEditor"
import { type Spec, type Cohort, type Capacity, type Period, type Visit, type Staff } from "./types"
import { Button } from "../components/ui/Button"

function put<T>(rows: T[], i: number, v: T) {
  return rows.map((a, j) => (i === j ? v : a))
}
function without<T>(rows: T[], i: number) {
  return rows.filter((_, j) => i !== j)
}
type PeriodRow = Capacity | (Period & { required: number })
function Periods<T extends PeriodRow>({
  rows,
  change,
  mode,
}: {
  rows: T[]
  change: (rows: T[]) => void
  mode: "queue" | "schedule"
}) {
  const queue = mode === "queue"
  const last = rows.at(-1)
  const patch = (i: number, values: Partial<PeriodRow>) =>
    change(put(rows, i, { ...rows[i], ...values }))
  return (
    <Rows
      title={queue ? "فترات الخدمة" : "الورديات والتغطية"}
      rows={rows}
      limit={48}
      remove={(i) => change(without(rows, i))}
      add={() =>
        change([
          ...rows,
          {
            name: "فترة " + (rows.length + 1),
            start: last?.end || 0,
            end: (last?.end || 0) + 60,
            [queue ? "capacity" : "required"]: 1,
          } as T,
        ])
      }
      render={(r, i) => (
        <>
          <Field label="اسم الفترة" value={r.name} set={(name) => patch(i, { name })} />
          <Numeric
            label="من الدقيقة"
            min={0}
            value={r.start}
            set={(start) => patch(i, { start })}
          />
          <Numeric label="إلى الدقيقة" value={r.end} set={(end) => patch(i, { end })} />
          {"capacity" in r ? (
            <Numeric
              label="الموارد المتاحة"
              value={r.capacity}
              min={0}
              max={100}
              step="1"
              set={(capacity) => patch(i, { capacity })}
            />
          ) : (
            <Numeric
              label="التغطية المطلوبة"
              value={r.required}
              min={0}
              max={100}
              step="1"
              set={(required) => patch(i, { required })}
            />
          )}
        </>
      )}
    />
  )
}
function CohortFields({ s, update }: { s: Cohort; update: (s: Cohort) => void }) {
  function addState() {
    const n = s.states.length
    update({
      ...s,
      states: [...s.states, "حالة " + (n + 1)],
      initial: [...s.initial, 0],
      transitions: [...s.transitions.map((row) => [...row, 0]), [...Array(n).fill(0), 1]],
    })
  }
  function removeState(i: number) {
    update({
      ...s,
      states: without(s.states, i),
      initial: without(s.initial, i),
      transitions: without(s.transitions, i).map((row) => without(row, i)),
    })
  }
  return (
    <>
      <div className="sim-cells">
        <Field
          label="وحدة الزمن لكل خطوة"
          value={s.unit}
          maxLength={32}
          set={(unit) => update({ ...s, unit })}
        />
        <Numeric
          label="عدد الخطوات"
          max={240}
          step="1"
          value={s.steps}
          set={(steps) => update({ ...s, steps })}
        />
      </div>
      <section className="sim-rows">
        <div className="sim-bar">
          <h3>حالات المجموعة</h3>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={s.states.length >= 16}
            onClick={addState}
          >
            إضافة حالة
          </Button>
        </div>
        {s.states.map((v, i) => (
          <div className="sim-row" key={i}>
            <div className="sim-cells">
              <Field
                label="اسم الحالة"
                value={v}
                set={(x) => update({ ...s, states: put(s.states, i, x) })}
              />
              <Numeric
                label="العدد في البداية"
                value={s.initial[i]}
                min={0}
                max={1e8}
                set={(x) => update({ ...s, initial: put(s.initial, i, x) })}
              />
            </div>
            <button
              type="button"
              className="sim-remove"
              disabled={s.states.length <= 2}
              onClick={() => removeState(i)}
            >
              حذف
            </button>
          </div>
        ))}
      </section>
      <section>
        <h3>احتمالات الانتقال لكل خطوة</h3>
        <p className="sim-note">
          كل صف يبدأ من الحالة على اليمين. أدخل احتمالات من صفر إلى واحد مجموعها واحد.
        </p>
        <div className="sim-scroll">
          <table className="sim-table">
            <thead>
              <tr>
                <th>من / إلى</th>
                {s.states.map((n, i) => (
                  <th key={i}>{n}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {s.transitions.map((row, i) => (
                <tr key={i}>
                  <th>{s.states[i]}</th>
                  {row.map((v, j) => (
                    <td key={j}>
                      <input
                        className="glass-input w-20"
                        required
                        aria-label={"من " + s.states[i] + " إلى " + s.states[j]}
                        type="number"
                        step="any"
                        min={0}
                        max={1}
                        value={Number.isFinite(v) ? v : ""}
                        onChange={(e) =>
                          update({
                            ...s,
                            transitions: put(s.transitions, i, put(row, j, e.target.valueAsNumber)),
                          })
                        }
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  )
}
export function StudyEditor({ spec, update }: { spec: Spec; update: (s: Spec) => void }) {
  if (spec.schema_version === 1) return <ProcessEditor spec={spec} update={update} />
  if (spec.kind === "design") {
    const fields = [
      ["objective", "سؤال الدراسة", 2000],
      ["measure", "المؤشر ووحدة القياس", 1200],
      ["requirements", "البيانات والقيود المطلوبة", 2000],
      ["validation", "كيف نختبر صلاحية الحساب؟", 1500],
      ["search_terms", "عبارة مقترحة للبحث عن دليل", 240],
    ] as const
    return (
      <>
        <p className="sim-note">
          احفظ خطة الدراسة واستكملها في المحادثة حتى تتحدد طريقة حساب مناسبة.
        </p>
        {fields.map(([field, label, limit]) => (
          <label key={field} className="sim-field">
            {label}
            <textarea
              className="glass-input"
              rows={2}
              required={field === "objective"}
              maxLength={limit}
              aria-label={label}
              value={spec[field]}
              onChange={(e) => update({ ...spec, [field]: e.target.value })}
            />
          </label>
        ))}
      </>
    )
  }
  if (spec.kind === "cohort") return <CohortFields s={spec} update={update} />
  if (spec.kind === "queue") {
    const change = (i: number, v: Partial<Visit>) =>
      update({ ...spec, visits: put(spec.visits, i, { ...spec.visits[i], ...v }) })
    return (
      <>
        <p className="sim-note">
          الأزمنة بالدقائق من نقطة بدء واحدة. يبدأ حساب الطابور من الدقيقة صفر.
        </p>
        <Periods
          mode="queue"
          rows={spec.periods}
          change={(periods) => update({ ...spec, periods })}
        />
        <Rows
          title="الزيارات"
          rows={spec.visits}
          limit={2000}
          remove={(i) => update({ ...spec, visits: without(spec.visits, i) })}
          add={() =>
            update({
              ...spec,
              visits: [...spec.visits, { arrival: spec.visits.at(-1)?.arrival || 0, service: 1 }],
            })
          }
          render={(v, i) => (
            <>
              <Numeric
                label="دقيقة الوصول"
                min={0}
                value={v.arrival}
                set={(arrival) => change(i, { arrival })}
              />
              <Numeric
                label="مدة الخدمة (دقيقة)"
                min={0.000001}
                value={v.service}
                set={(service) => change(i, { service })}
              />
            </>
          )}
        />
      </>
    )
  }
  const change = (i: number, v: Partial<Staff>) =>
    update({ ...spec, staff: put(spec.staff, i, { ...spec.staff[i], ...v }) })
  return (
    <>
      <Field
        label="عملة التكلفة"
        maxLength={24}
        value={spec.currency}
        set={(currency) => update({ ...spec, currency })}
      />
      <Periods
        mode="schedule"
        rows={spec.shifts}
        change={(shifts) => {
          const staff = spec.staff.map((p) => ({
            ...p,
            available: p.available
              .map((n) => {
                const i = spec.shifts.findIndex((s) => s.name === n)
                return shifts.length === spec.shifts.length && i >= 0 ? shifts[i].name : n
              })
              .filter((n) => shifts.some((s) => s.name === n)),
          }))
          update({ ...spec, shifts, staff })
        }}
      />
      <Rows
        title="توافر الموظفين"
        rows={spec.staff}
        limit={80}
        remove={(i) => update({ ...spec, staff: without(spec.staff, i) })}
        add={() =>
          update({
            ...spec,
            staff: [
              ...spec.staff,
              { name: "موظف " + (spec.staff.length + 1), cost: 0, max_shifts: 1, available: [] },
            ],
          })
        }
        render={(p, i) => (
          <>
            <Field label="اسم الموظف أو رمزه" value={p.name} set={(name) => change(i, { name })} />
            <Numeric
              label="تكلفة الوردية"
              value={p.cost}
              min={0}
              max={1e6}
              step="0.01"
              set={(cost) => change(i, { cost })}
            />
            <Numeric
              label="أقصى عدد للورديات"
              min={0}
              max={48}
              step="1"
              value={p.max_shifts}
              set={(max_shifts) => change(i, { max_shifts })}
            />
            <fieldset className="text-sm">
              <legend>متاح في</legend>
              {spec.shifts.map((s, j) => (
                <label key={j} className="inline-flex items-center gap-1 ml-3">
                  <input
                    type="checkbox"
                    checked={p.available.includes(s.name)}
                    onChange={(e) =>
                      change(i, {
                        available: e.target.checked
                          ? [...p.available, s.name]
                          : p.available.filter((n) => n !== s.name),
                      })
                    }
                  />
                  {s.name}
                </label>
              ))}
            </fieldset>
          </>
        )}
      />
    </>
  )
}
