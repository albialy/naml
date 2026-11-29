import { Button } from "../components/ui/Button"
import { Numeric } from "./fields"
import { type Process, type Stage } from "./types"
export function ProcessEditor({
  spec,
  update,
}: {
  spec: Process
  update: (spec: Process) => void
}) {
  function stageChange(i: number, patch: Partial<Stage>) {
    update({ ...spec, stages: spec.stages.map((s, j) => (j === i ? { ...s, ...patch } : s)) })
  }
  return (
    <>
      <div className="grid sm:grid-cols-3 gap-4">
        <Numeric
          label="مدة التجربة (دقيقة)"
          value={spec.horizon_minutes}
          set={(n) => update({ ...spec, horizon_minutes: n })}
        />
        <Numeric
          label="وصول وحدة كل (دقيقة)"
          min={0.001}
          value={spec.arrival_interval_minutes}
          set={(n) => update({ ...spec, arrival_interval_minutes: n })}
        />
        <Numeric
          label="أقصى عدد للوحدات"
          max={5000}
          step="1"
          value={spec.max_entities}
          set={(n) => update({ ...spec, max_entities: n })}
        />
      </div>
      <p className="text-xs muted">
        الوحدات تصل بانتظام بدءًا من الدقيقة صفر. يتوقف الحساب عند نهاية المدة، ويظهر العمل المتبقي
        في النتائج.
      </p>
      <div className="space-y-4">
        {spec.stages.map((s, i) => (
          <section
            key={s.id}
            className="rounded-2xl border border-sky-100 bg-white/70 p-4 space-y-3"
          >
            <div className="flex items-center gap-3">
              <span className="rounded-full bg-sky-100 px-3 py-1">{i + 1}</span>
              <input
                aria-label={"اسم المرحلة " + (i + 1)}
                required
                maxLength={100}
                className="glass-input min-w-0 flex-1"
                value={s.name}
                onChange={(e) => stageChange(i, { name: e.target.value })}
              />
              <button
                type="button"
                aria-label={"حذف " + s.name}
                disabled={spec.stages.length === 1}
                className="text-red-700 text-sm disabled:opacity-30"
                onClick={() => update({ ...spec, stages: spec.stages.filter((_, j) => j !== i) })}
              >
                حذف
              </button>
            </div>
            <div className="grid sm:grid-cols-3 gap-3">
              <Numeric
                label="عدد الموارد المتوازية"
                max={100}
                step="1"
                value={s.capacity}
                set={(n) => stageChange(i, { capacity: n })}
              />
              <Numeric
                label={s.duration === "constant" ? "زمن الخدمة (دقيقة)" : "الزمن الأرجح (دقيقة)"}
                min={0.001}
                value={s.minutes}
                set={(n) => stageChange(i, { minutes: n })}
              />
              <label className="block text-sm space-y-2">
                <span>طبيعة الزمن</span>
                <select
                  className="glass-input w-full"
                  value={s.duration}
                  onChange={(e) =>
                    stageChange(i, {
                      duration: e.target.value as Stage["duration"],
                      minimum: s.minimum ?? s.minutes * 0.5,
                      maximum: s.maximum ?? s.minutes * 1.5,
                    })
                  }
                >
                  <option value="constant">ثابت</option>
                  <option value="triangular">متغير: حدان وزمن أرجح</option>
                </select>
              </label>
            </div>
            {s.duration === "triangular" && (
              <div className="grid sm:grid-cols-2 gap-3">
                <Numeric
                  label="أقل زمن (دقيقة)"
                  min={0.001}
                  value={s.minimum ?? s.minutes}
                  set={(n) => stageChange(i, { minimum: n })}
                />
                <Numeric
                  label="أكبر زمن (دقيقة)"
                  min={0.001}
                  value={s.maximum ?? s.minutes}
                  set={(n) => stageChange(i, { maximum: n })}
                />
              </div>
            )}
          </section>
        ))}
      </div>
      <Button
        type="button"
        variant="secondary"
        disabled={spec.stages.length >= 12}
        onClick={() =>
          update({
            ...spec,
            stages: [
              ...spec.stages,
              {
                id: "s" + crypto.randomUUID().replaceAll("-", ""),
                name: "مرحلة جديدة",
                capacity: 1,
                duration: "constant",
                minutes: 5,
                minimum: null,
                maximum: null,
              },
            ],
          })
        }
      >
        إضافة مرحلة
      </Button>
    </>
  )
}
