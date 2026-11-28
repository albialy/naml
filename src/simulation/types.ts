export type Kind = "process" | "queue" | "schedule" | "cohort" | "design"
export const methods: Record<Kind, string> = {
  process: "مراحل متتابعة",
  queue: "انتظار حسب الفترات",
  schedule: "توزيع الورديات",
  cohort: "تغيّر مجموعة عبر الزمن",
  design: "خطة دراسة",
}
type Common = { name: string; assumptions: string; data_source: string }
export type Stage = {
  id: string
  name: string
  capacity: number
  duration: "constant" | "triangular"
  minutes: number
  minimum: number | null
  maximum: number | null
}
export type Process = Common & {
  schema_version: 1
  domain: "production" | "workflow"
  unit: "minute"
  entity_label: string
  horizon_minutes: number
  arrival_interval_minutes: number
  max_entities: number
  stages: Stage[]
}
export type Period = { name: string; start: number; end: number }
export type Capacity = Period & { capacity: number }
export type Visit = { arrival: number; service: number }
export type Queue = Common & {
  schema_version: 2
  kind: "queue"
  clock_origin?: number | null
  periods: Capacity[]
  visits: Visit[]
}
export type Staff = { name: string; cost: number; max_shifts: number; available: string[] }
export type Roster = Common & {
  schema_version: 2
  kind: "schedule"
  clock_origin?: number | null
  shifts: (Period & { required: number })[]
  staff: Staff[]
  currency: string
}
export type Cohort = Common & {
  schema_version: 2
  kind: "cohort"
  states: string[]
  initial: number[]
  transitions: number[][]
  steps: number
  unit: string
}
export type Design = Common & {
  schema_version: 2
  kind: "design"
  objective: string
  measure: string
  requirements: string
  validation: string
  search_terms: string
}
export type Spec = Process | Queue | Roster | Cohort | Design
export const kindOf = (spec: Spec): Kind => (spec.schema_version === 1 ? "process" : spec.kind)
export type Evidence = {
  field: string
  source: string
  location: string
  value: string
  url: string
}
export type Scenario = {
  id: string
  project_id: string | null
  parent_id: string | null
  spec: Spec
  evidence?: Evidence[]
}
export type Range = { mean: number; min: number; max: number }
export type Summary = {
  completed: Range
  work_in_progress: Range
  throughput_per_hour: Range
  mean_flow_minutes: Range | null
}
export type Metric = {
  key: string
  label: string
  value: number | null
  unit: string
  range?: Range
}
export type DataTable = { title: string; columns: string[]; rows: (string | number | null)[][] }
export type Output = {
  kind?: Kind
  summary?: Summary
  metrics?: Metric[]
  tables?: DataTable[]
  coverage?: Capacity[]
  stations?: {
    id: string
    name: string
    utilization: Range
    mean_wait_minutes: Range | null
    queued_at_end: Range
  }[]
  limitations: string[]
}
export type Run = {
  id: string
  project_id: string | null
  name: string
  kind?: Kind
  scope?: unknown[]
  status: string
  created_at: string
  seed: number
  repetitions: number
  summary?: Summary
  metrics?: Metric[]
}
export type Detail = Run & {
  spec: Spec
  result: Output | null
  message: string
  completed_at?: string
  evidence?: Evidence[]
}
export type Sheet = {
  name: string
  origin: string
  excel: boolean
  scanned: boolean
  rows: { number: number; cells: string[] }[]
  text: string
}
export type Mapping = { header: number; columns: Record<string, number> }
export type Import = {
  id: string
  name: string
  sheets: Sheet[]
  warnings: string[]
  mappings: Record<string, Mapping>
  choices: Kind[]
  fields: Record<string, string>
}
export type Draft = { message: string; spec: Spec | null; evidence: Evidence[]; choices: Kind[] }
export const stateLabels: Record<string, string> = {
  queued: "بانتظار البدء",
  running: "جارٍ الحساب",
  complete: "مكتملة",
  failed: "تعذر إكمالها",
  cancelled: "متوقفة",
}
export const active = (s: string) => s === "running" || s === "queued"
export const num = (v: number | null | undefined) =>
  v == null ? "—" : v.toLocaleString("ar", { maximumFractionDigits: 3 })
export const date = (v: string) => new Date(v).toLocaleString("ar-SA")
export function problem(e: any) {
  const d = e?.response?.data?.detail
  if (typeof d === "string") return d
  if (Array.isArray(d)) {
    const arabic = d.find((v) => typeof v?.msg === "string" && /[\u0600-\u06ff]/.test(v.msg))
    return (
      arabic?.msg.replace(/^Value error, /, "") ||
      "راجع القيم المطلوبة ووحداتها وحدودها ثم حاول مرة أخرى."
    )
  }
  return "تعذر إكمال الطلب. تحقق من الاتصال وأعد المحاولة."
}
export function indicators(data: { metrics?: Metric[]; summary?: Summary }): Metric[] {
  if (data.metrics) return data.metrics
  if (!data.summary) return []
  const s = data.summary
  return (
    [
      ["completed", "الوحدات المكتملة", s.completed, "وحدة"],
      ["remaining", "العمل المتبقي", s.work_in_progress, "وحدة"],
      ["flow", "زمن إنجاز المكتمل", s.mean_flow_minutes, "دقيقة"],
      ["throughput", "معدل الإنجاز", s.throughput_per_hour, "وحدة/ساعة"],
    ] as const
  ).map(([key, label, range, unit]) => ({ key, label, range, value: range?.mean ?? null, unit }))
}
