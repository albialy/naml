import { RichText, Capacity } from "./Output"
import { VerificationLog } from "../components/VerificationLog"
import { ContextPanel } from "./ContextPanel"
import { Reading } from "./Reading"
import { useEffect, useRef, useState } from "react"
import { useMutation } from "@tanstack/react-query"
import { FileSpreadsheet, Paperclip, Play, Search } from "lucide-react"
import { apiClient } from "../api/client"
import { Button } from "../components/ui/Button"
import { ImportPreview } from "./ImportPreview"
import { SourceFinder } from "./SourceFinder"
import {
  type Draft,
  type Evidence,
  type Import,
  type Kind,
  type Spec,
  methods,
  problem,
} from "./types"

type Props = {
  conversationEpoch: number
  autoStart: boolean
  projectId: string | null
  initialQuestion: string
  initialFile?: File
  current: Spec | null
  evidence: Evidence[]
  disabled: boolean
  onDraft: (s: Spec, e: Evidence[]) => void
  onSource: (e: Evidence) => void
  onBusy: (v: boolean) => void
  onExample: (k: string) => void
}
export function Workbench({
  conversationEpoch,
  autoStart,
  projectId,
  initialQuestion,
  initialFile,
  current,
  evidence,
  disabled,
  onDraft,
  onSource,
  onBusy,
  onExample,
}: Props) {
  const [q, setQ] = useState(initialQuestion),
    [doc, setDoc] = useState<Import | null>(null),
    [turns, setTurns] = useState<{ q: string; a: string }[]>([])
  const [choices, setChoices] = useState<Kind[]>([]),
    [localError, setLocalError] = useState("")
  const autoBuilt = useRef(false)
  const file = useRef<HTMLInputElement>(null),
    applied = useRef(false)
  useEffect(() => {
    if (conversationEpoch) {
      setTurns([])
      setChoices([])
      setQ("")
    }
  }, [conversationEpoch])
  const upload = useMutation({
    mutationFn: async (f: File) => {
      if (!/\.(xlsx|pdf)$/i.test(f.name) || f.size > 4 * 1024 * 1024)
        throw new Error("اختر ملف xlsx أو PDF بحجم أقصاه ٤ ميغابايت.")
      const { data } = await apiClient.post("/simulation/imports", f, {
        params: { filename: f.name, project_id: projectId || undefined },
        headers: { "Content-Type": "application/octet-stream" },
      })
      return data as Import
    },
    onMutate: () => {
      onBusy(true)
      setLocalError("")
    },
    onSuccess: (d) => {
      setDoc(d)
      setChoices(d.choices)
      setTurns([])
    },
    onSettled: () => onBusy(false),
  })
  useEffect(() => {
    if (initialFile && !applied.current) {
      applied.current = true
      if (window.confirm("رفع "+initialFile.name+" إلى خادم نمل لاستيراده؟")) upload.mutate(initialFile)
      else autoBuilt.current = true
    }
  }, [initialFile])
  const build = useMutation({
    mutationFn: async (args: { question: string; method?: Kind }) =>
      (
        await apiClient.post("/simulation/draft", {
          ...args,
          project_id: projectId,
          current,
          evidence,
          import_id: doc?.id,
          mappings: doc?.mappings || {},
          clarification: turns
            .slice(-4)
            .map((t) => t.a)
            .join("\n")
            .slice(-6000),
          context: turns
            .slice(-4)
            .map((t) => t.q)
            .join("\n")
            .slice(-6000),
        })
      ).data as Draft,
    onMutate: () => {
      onBusy(true)
      setLocalError("")
    },
    onSuccess: (d, args) => {
      setTurns((t) => [
        ...t.slice(-7),
        { q: args.question || methods[args.method] || "الملف", a: d.message },
      ])
      setChoices(d.choices)
      setQ("")
      if (d.spec) onDraft(d.spec, d.evidence)
    },
    onSettled: () => onBusy(false),
  })
  useEffect(() => {
    if (
      !autoStart ||
      autoBuilt.current ||
      (!initialQuestion && !initialFile) ||
      (initialFile && !doc)
    )
      return
    autoBuilt.current = true
    build.mutate({ question: initialQuestion })
  }, [autoStart, initialQuestion, initialFile, doc])
  const download = useMutation({
    mutationFn: async () => {
      const { data } = await apiClient.get("/simulation/examples/workbook", {
        responseType: "blob",
      })
      const href = URL.createObjectURL(data)
      const a = document.createElement("a")
      a.href = href
      a.download = "naml-service-center.xlsx"
      a.click()
      setTimeout(() => URL.revokeObjectURL(href), 1000)
    },
  })
  const busy = disabled || upload.isPending || build.isPending
  const [batch,setBatch] = useState<File[]>([])
  const [canSearch,setCanSearch] = useState(false)
  const [searchBusy,setSearchBusy] = useState(false)
  const [searchId,search] = useState(0)
  const [local,setLocal] = useState(false)
  const [revision,refreshPanel] = useState(0)
  function attach(list:File[]) {
    if(busy || searchBusy || !list.length)return
    setLocalError("")
    if(list.some(f=>/\.(xlsx|pdf)$/i.test(f.name))){
      if(list.length!==1) return setLocalError("استورد ملف PDF أو XLSX واحدًا في المرة، واختر النصوص في دفعة منفصلة.")
      if(list[0].size>4*1024**2)return setLocalError("الحد الأقصى للمستند ٤ ميبيبايت.")
      if(doc)return setLocalError("أزل المستند الحالي قبل استيراد مستند آخر.")
      if(!window.confirm("رفع "+list[0].name+" إلى خادم نمل لاستيراده؟"))return
      leaveSearch()
      upload.mutate(list[0])
      return
    }
    if(local && !window.confirm("استبدال ملفات البحث الحالية؟ لن تحذف النسخة المحفوظة."))return
    setCanSearch(false)
    setBatch(list)
    refreshPanel(v=>v+1)
    setLocal(true)
  }
  function leaveSearch(){
    setCanSearch(false)
    setBatch([])
    setLocal(false)
  }
  const go = (method?: Kind) => {
    if (!busy && !local && (q.trim() || doc))
      build.mutate({ question: q.trim(), ...(method ? { method } : {}) })
  }
  const elevate = () => file.current?.closest("form")?.scrollIntoView({block:"start"})
  const find = () => {
    if(canSearch && q.trim() && q.length<=600 && !searchBusy && !busy) search(v=>v+1)
  }
  const error = upload.error || build.error || download.error
  return (
    <section className="sim-panel sim-builder">
      <h2>ما الذي تريد اختباره؟</h2>
      {turns.length > 0 && (
        <div className="sim-turns" aria-live="polite">
          {turns.map((t, i) => (
            <div key={i}>
              <strong>{t.q}</strong>
              <RichText text={t.a}/>
            </div>
          ))}
        </div>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if(local)find(); else go()
        }}
        className="space-y-3 naml-compose"
        onDragOver={e=>e.preventDefault()}
        onDrop={e=>{e.preventDefault();attach(Array.from(e.dataTransfer.files))}}
      >
        <label className="sim-field">
          <span className="sr-only">وصف التجربة</span>
          <textarea
            aria-label="وصف التجربة"
            className="glass-input"
            rows={3}
            disabled={busy||searchBusy}
            maxLength={local?600:6000}
            value={q}
            placeholder={
              current
                ? "اطلب تعديل التجربة أو صف سؤالًا آخر…"
                : "مثلاً، أين يطول الانتظار في مركز الخدمة؟"
            }
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                if (!e.repeat) { if(local) find(); else go() }
              }
            }}
          />
        </label>
        <div className="sim-actions">
          <Button type="button" variant="secondary" isLoading={upload.isPending}
            disabled={busy||searchBusy} onClick={() => file.current?.click()}>
            <Paperclip size={18} /> إرفاق ملفات
          </Button>
          {local ? <>
            <Button type="button" disabled={!q.trim()||q.length>600||busy||!canSearch||searchBusy}
              onClick={find}>
              <Search size={17}/> بحث محلي
            </Button>
            <button type="button" disabled={searchBusy} className="sim-link" onClick={leaveSearch}>إنهاء البحث</button>
          </> : <Button type="submit" isLoading={build.isPending} disabled={busy || (!q.trim() && !doc)}>
            <Play size={16}/> إعداد التجربة
          </Button>}
          <input
            aria-label="ملف بيانات التجربة"
            ref={file}
            type="file"
            multiple
            hidden
            onChange={(e) => {
              const list = Array.from(e.target.files||[])
              e.target.value = ""
              attach(list)
            }}
          />
        </div>
        <small>{local?"السؤال للبحث على جهازك فقط. حد البحث ٦٠٠ حرف.":"اسحب الملفات هنا. النصوص والأكواد تُقرأ محليًا، ورفع PDF أو XLSX يحتاج موافقتك."}</small>
      </form>
      {local && <ContextPanel key={revision} projectId={projectId} batch={batch} q={q} searchId={searchId} ready={setCanSearch} working={setSearchBusy}
        leave={leaveSearch} useText={text=>{setQ(text);leaveSearch()}}/>}
      {!local && <details className="naml-capacity">
        <summary>حاسبة المحطات المتوازية</summary>
        <Capacity key={q} question={q} excerpts={[]}/>
      </details>}
      {doc && (
        <div className="space-y-2">
          <fieldset disabled={busy}>
            <ImportPreview
              key={doc.id}
              doc={doc}
              change={(mappings) => {
                setDoc({ ...doc, mappings })
                setChoices([])
              }}
            />
          </fieldset>
          <button
            type="button"
            disabled={busy}
            className="sim-link"
            onClick={() => {
              setDoc(null)
              setChoices([])
              setTurns([])
            }}
          >
            إزالة الملف من المحادثة
          </button>
        </div>
      )}
      {!local && choices.length > 0 && (
        <div className="sim-actions">
          {choices.map((k) => (
            <Button
              key={k}
              size="sm"
              variant="secondary"
              disabled={busy}
              onClick={() => (doc ? go(k) : onExample(k === "process" ? "production" : k))}
            >
              {methods[k]}
            </Button>
          ))}
        </div>
      )}
      {(localError || error) && (
        <p role="alert" className="sim-error">
          {localError ||
            (error instanceof Error && error.message.startsWith("اختر")
              ? error.message
              : problem(error))}
        </p>
      )}
      <details className="naml-more">
        <summary>أدوات الملفات والمراجع</summary>
        {!local && <button className="sim-chip" type="button" disabled={busy}
          onClick={()=>{setBatch([]);setLocal(true);elevate()}}>استعادة ملفات البحث المحفوظة على الجهاز</button>}
        <Reading projectId={projectId} files={batch} useText={text => {
          if (!q.trim() || window.confirm("استبدال السؤال المكتوب بنتيجة القراءة؟")) {setQ(text);leaveSearch()}
        }} />
      <SourceFinder
        suggestion={
          current?.schema_version === 2 && current.kind === "design" ? current.search_terms : ""
        }
        disabled={busy}
        onUse={onSource}
      />
      <button
        type="button"
        className="sim-link inline-flex gap-2 items-center"
        disabled={busy || download.isPending}
        onClick={() => download.mutate()}
      >
        <FileSpreadsheet size={16} />
        تنزيل ملف تجريبي لمركز خدمة
      </button>
      </details>
      <VerificationLog/>
    </section>
  )
}

