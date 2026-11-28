import { useState, type ReactNode } from "react"
import { Button } from "../components/ui/Button"
import { num } from "./types"

export function Field({
  label,
  value,
  set,
  maxLength = 100,
}: {
  label: string
  value: string
  set: (v: string) => void
  maxLength?: number
}) {
  return (
    <label className="sim-field">
      <span>{label}</span>
      <input
        className="glass-input"
        required
        maxLength={maxLength}
        value={value}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  )
}
export function Numeric({
  label,
  value,
  set,
  min = 1,
  max = 100000,
  step = "any",
}: {
  label: string
  value: number
  set: (n: number) => void
  min?: number
  max?: number
  step?: string
}) {
  return (
    <label className="sim-field">
      <span>{label}</span>
      <input
        required
        className="glass-input"
        type="number"
        min={min}
        max={max}
        step={step}
        value={Number.isFinite(value) ? value : ""}
        onChange={(e) => set(e.target.valueAsNumber)}
      />
    </label>
  )
}
export function Rows<T>({
  title,
  rows,
  render,
  add,
  remove,
  limit,
}: {
  title: string
  rows: T[]
  render: (v: T, i: number) => ReactNode
  add: () => void
  remove: (i: number) => void
  limit: number
}) {
  const [page, setPage] = useState(0)
  const last = Math.max(0, Math.ceil(rows.length / 8) - 1),
    current = Math.min(page, last)
  return (
    <section className="sim-rows">
      <div className="sim-bar">
        <h3>
          {title} <small>({num(rows.length)})</small>
        </h3>
        <Button
          size="sm"
          type="button"
          variant="secondary"
          disabled={rows.length >= limit}
          onClick={() => {
            add()
            setPage(Math.floor(rows.length / 8))
          }}
        >
          إضافة صف
        </Button>
      </div>
      {rows.slice(current * 8, current * 8 + 8).map((v, k) => {
        const i = current * 8 + k
        return (
          <div key={i} className="sim-row">
            <div className="sim-cells">{render(v, i)}</div>
            <button
              type="button"
              className="sim-remove"
              aria-label={title + " حذف صف " + (i + 1)}
              disabled={rows.length < 2}
              onClick={() => remove(i)}
            >
              حذف
            </button>
          </div>
        )
      })}
      {last > 0 && (
        <nav className="sim-bar text-sm">
          <button type="button" disabled={!current} onClick={() => setPage(current - 1)}>
            السابق
          </button>
          <span>
            {num(current + 1)} / {num(last + 1)}
          </span>
          <button type="button" disabled={current === last} onClick={() => setPage(current + 1)}>
            التالي
          </button>
        </nav>
      )}
    </section>
  )
}
