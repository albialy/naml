import { useState } from "react"
import { type Import, type Mapping, num } from "./types"

export function ImportPreview({
  doc,
  change,
}: {
  doc: Import
  change: (maps: Record<string, Mapping>) => void
}) {
  const [idx, setIdx] = useState(0),
    [page, setPage] = useState(0)
  const s = doc.sheets[idx],
    map = doc.mappings[idx]
  if (!s || !map) return null
  const header = s.rows.find((r) => r.number === map.header)?.cells || [],
    width = Math.max(0, ...s.rows.map((r) => r.cells.length))
  function setMapping(m: Mapping) {
    change({ ...doc.mappings, [idx]: m })
  }
  return (
    <details className="sim-preview">
      <summary>معاينة الملف وربط الأعمدة · {doc.name}</summary>
      {doc.warnings.map((msg, i) => (
        <p className="sim-warning" key={i}>
          {msg}
        </p>
      ))}
      <div className="sim-cells mt-3">
        <label className="sim-field">
          الورقة أو الصفحة
          <select
            className="glass-input"
            value={idx}
            onChange={(e) => {
              setIdx(Number(e.target.value))
              setPage(0)
            }}
          >
            {doc.sheets.map((s, i) => (
              <option key={i} value={i}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="sim-field">
          صف العناوين
          <select
            className="glass-input"
            value={map.header}
            onChange={(e) => setMapping({ header: Number(e.target.value), columns: {} })}
          >
            <option value={0}>بلا عنوان</option>
            {s.rows.map((r) => (
              <option value={r.number} key={r.number}>
                {r.number} · {r.cells.join(" / ").slice(0, 70)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="sim-scroll my-3">
        <table className="sim-table">
          <thead>
            <tr>
              <th>الصف</th>
              {Array.from({ length: width }, (_, i) => {
                const selected = Object.keys(map.columns).find((k) => map.columns[k] === i) || ""
                return (
                  <th key={i}>
                    <span>{header[i] || "عمود " + (i + 1)}</span>
                    <select
                      className="sim-map"
                      aria-label={"ربط العمود " + (i + 1)}
                      value={selected}
                      onChange={(e) => {
                        const cols = { ...map.columns }
                        delete cols[selected]
                        if (e.target.value) cols[e.target.value] = i
                        setMapping({ ...map, columns: cols })
                      }}
                    >
                      <option value="">بدون ربط</option>
                      {Object.entries(doc.fields).map(([v, l]) => (
                        <option value={v} key={v}>
                          {l}
                        </option>
                      ))}
                    </select>
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {s.rows.slice(page * 8, page * 8 + 8).map((r) => (
              <tr key={r.number}>
                <th>{num(r.number)}</th>
                {Array.from({ length: width }, (_, i) => (
                  <td key={i} className="max-w-64 break-words">
                    {r.cells[i]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {s.rows.length > 8 && (
        <div className="sim-bar text-sm">
          <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>
            السابق
          </button>
          <span>
            {num(page + 1)} / {num(Math.ceil(s.rows.length / 8))}
          </span>
          <button
            type="button"
            disabled={(page + 1) * 8 >= s.rows.length}
            onClick={() => setPage(page + 1)}
          >
            التالي
          </button>
        </div>
      )}
      {s.text && (
        <details>
          <summary>النص المستخرج من الصفحة</summary>
          <p className="whitespace-pre-wrap text-sm mt-3">{s.text}</p>
        </details>
      )}
    </details>
  )
}
