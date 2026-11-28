import { useState } from "react"
import { useMutation } from "@tanstack/react-query"
import { apiClient } from "../api/client"
import { Button } from "../components/ui/Button"
import { type Evidence, problem } from "./types"

type Hit = { title: string; url: string; snippet: string }
type Page = { title: string; url: string; text: string }
export function SourceFinder({
  onUse,
  disabled,
  suggestion,
}: {
  suggestion: string
  onUse: (v: Evidence) => void
  disabled: boolean
}) {
  const [query, setQuery] = useState(""),
    [url, setUrl] = useState(""),
    [quote, setQuote] = useState(""),
    [field, setField] = useState("")
  const search = useMutation({
    mutationFn: async () =>
      (await apiClient.post("/simulation/sources/search", { query })).data as Hit[],
  })
  const read = useMutation({
    mutationFn: async (target: string) =>
      (await apiClient.post("/simulation/sources/read", { url: target })).data as Page,
    onSuccess: () => setQuote(""),
  })
  const page = read.data
  return (
    <details className="sim-preview">
      <summary>ابحث عن مصدر أو أضف مرجعًا</summary>
      <fieldset disabled={disabled} className="space-y-3 mt-4">
        {suggestion && (
          <button type="button" className="sim-link" onClick={() => setQuery(suggestion)}>
            استخدام عبارة البحث المقترحة · {suggestion}
          </button>
        )}
        <label className="sim-field">
          عبارة البحث العامة
          <input
            className="glass-input"
            value={query}
            maxLength={240}
            placeholder="موضوع الدراسة والمقياس المطلوب"
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <p className="sim-note">يُرسل للبحث النص المكتوب في هذه الخانة فقط.</p>
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={query.trim().length < 3}
          isLoading={search.isPending}
          onClick={() => search.mutate()}
        >
          بحث عن مصادر
        </Button>
        {search.isSuccess && !search.data.length && (
          <p className="sim-note">لم تظهر نتائج. جرّب عبارة أدق أو أدخل رابط المرجع.</p>
        )}
        {search.data?.map((h) => (
          <div className="sim-reference" key={h.url}>
            <a href={h.url} target="_blank" rel="noreferrer">
              {h.title || h.url}
            </a>
            <p>{h.snippet}</p>
            <button
              type="button"
              disabled={read.isPending}
              onClick={() => {
                setUrl(h.url)
                read.mutate(h.url)
              }}
            >
              قراءة المصدر
            </button>
          </div>
        ))}
        <label className="sim-field">
          رابط مرجع
          <input
            className="glass-input"
            type="url"
            dir="ltr"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            maxLength={1200}
          />
        </label>
        <Button
          size="sm"
          type="button"
          variant="secondary"
          disabled={!/^https?:\/\//i.test(url)}
          isLoading={read.isPending}
          onClick={() => read.mutate(url)}
        >
          قراءة الرابط
        </Button>
        {page && (
          <div className="space-y-3">
            <strong>{page.title}</strong>
            <p
              tabIndex={0}
              className="sim-excerpt"
              onMouseUp={() => {
                const s = window.getSelection()?.toString().trim()
                if (s && page.text.includes(s)) setQuote(s.slice(0, 360))
              }}
            >
              {page.text}
            </p>
            <label className="sim-field">
              المقتطف الذي يدعم القيمة
              <textarea
                className="glass-input"
                rows={2}
                value={quote}
                maxLength={360}
                onChange={(e) => setQuote(e.target.value)}
              />
            </label>
            <label className="sim-field">
              ما الذي يوثقه؟
              <input
                className="glass-input"
                maxLength={140}
                value={field}
                onChange={(e) => setField(e.target.value)}
              />
            </label>
            <Button
              type="button"
              size="sm"
              disabled={!field.trim() || !quote.trim() || !page.text.includes(quote.trim())}
              onClick={() => {
                onUse({
                  field: field.trim(),
                  source: page.title,
                  location: "مقتطف من الصفحة",
                  value: quote.trim(),
                  url: page.url,
                })
                setQuote("")
                setField("")
              }}
            >
              إرفاق المقتطف بالتجربة
            </Button>
          </div>
        )}
        {(search.error || read.error) && (
          <p className="sim-error" role="alert">
            {problem(search.error || read.error)}
          </p>
        )}
      </fieldset>
    </details>
  )
}
