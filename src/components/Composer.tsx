import { useRef, useState, useEffect } from "react";
import { imageDataUrl, maxImageBytes } from "../lib/imageAttachments";
import { Paperclip, Send, X } from "lucide-react";
import { Button } from "./ui/Button";
import "./Composer.css";
import { requestsSimulation } from "../simulation/handoff";
export type ResponseDetail = "auto" | "brief" | "detailed";
export interface ChatRequest { task: string; response_detail: ResponseDetail; images?: string[] }
export function Composer({
  onSend,
  busy = false,
  placeholder = "اكتب رسالتك هنا...",
  error,
  prefill,
  resetKey,
  draftKey,
  running = false,
  onInterrupt,
  onExperiment,
  savedImagePreview,
}: {
  onSend: (text: string, detail: ResponseDetail, images?: string[]) => void;
  savedImagePreview?: React.ReactNode;
  busy?: boolean;
  placeholder?: string;
  error?: string;
  prefill?: string;
  resetKey?: number;
  draftKey?: string;
  running?: boolean;
  onInterrupt?: (text: string, detail: ResponseDetail, images?: string[]) => void;
  onExperiment?: (text: string, file?: File) => void;
}) {
  const [text, setText] = useState(() => {
    try { return draftKey ? sessionStorage.getItem(draftKey) || "" : ""; } catch { return ""; }
  });
  const [pictures, setPictures] = useState<{ url: string; size: number; name: string }[]>([]);
  const [reading, setReading] = useState(false);
  const selectedImages = pictures.length ? pictures.map((p) => p.url) : undefined;
  const visual = !!selectedImages || !!savedImagePreview;
  const [documentFile, setDocumentFile] = useState<File>();
  const [dragging, setDragging] = useState(false);
  const pendingRead = useRef(false);
  const previousReset = useRef(resetKey);
  useEffect(() => {
    if (previousReset.current !== resetKey) { setText(""); setPictures([]); setDocumentFile(undefined); setFileError(""); previousReset.current = resetKey; }
  }, [resetKey]);
  useEffect(() => {
    if (draftKey) { try { sessionStorage.setItem(draftKey, text); } catch { /* Draft storage may be disabled. */ } }
  }, [text, draftKey]);
  const [detail, setDetail] = useState<ResponseDetail>("auto");
  useEffect(() => {
    if (prefill) setText(prefill);
  }, [prefill]);
  const [fileError, setFileError] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const isExperiment = (f: File) => /\.(xlsx|pdf)$/i.test(f.name);
  async function attach(files: File[], picked = false) {
    if (!files.length || busy || pendingRead.current) return;
    setFileError("");
    const photos = files.filter(f => f.type.startsWith("image/") || /\.(jpe?g|png|webp)$/i.test(f.name));
    if (photos.length && (photos.length !== files.length || documentFile)) {
      setFileError("أرفق الصور وحدها أو اختر مستندًا واحدًا."); return;
    }
    pendingRead.current = true;
    setReading(true);
    try {
      if (photos.length) {
        if (photos.some(f => !["image/jpeg", "image/png", "image/webp"].includes(f.type)))
          throw new Error("اختر صورة JPG أو PNG أو WebP.");
        const bytes = [...pictures, ...photos].reduce((n, f) => n + f.size, 0);
        if (pictures.length + photos.length > 3 || bytes > maxImageBytes)
          throw new Error("يمكن إرفاق ثلاث صور بحد إجمالي ٣ ميغابايت.");
        const additions = await Promise.all(photos.map(async f => ({url: await imageDataUrl(f), size: f.size, name: f.name})));
        setPictures(current => [...current, ...additions]);
        return;
      }
      if (files.length !== 1 || documentFile) throw new Error("اختر مستندًا واحدًا في كل مرة.");
      const f = files[0];
      if (onExperiment && isExperiment(f)) {
        if (running || visual) throw new Error("أكمل سؤال الصور أو المحادثة الجارية أولًا.");
        if (f.size > 4 * 1024 * 1024) throw new Error("حجم ملف المحاكاة يتجاوز ٤ ميغابايت.");
        if (picked) onExperiment(text.trim(), f); else setDocumentFile(f);
      } else {
        if (!/\.(txt|md|csv)$/i.test(f.name) || f.size > 60000)
          throw new Error("اختر صورة أو مستندًا مدعومًا. حد الملف النصي ٦٠ كيلوبايت.");
        if (!picked) { setDocumentFile(f); return; }
        const content = "\n\nمحتوى الملف " + f.name + ":\n" + await f.text();
        setText(previous => {
          if ((previous + content).length <= 20000) return previous + content;
          setFileError("محتوى الملف يتجاوز حد الرسالة."); return previous;
        });
      }
    } catch (error) {
      setFileError(error instanceof Error ? error.message : "تعذرت قراءة المرفق.");
    } finally { pendingRead.current = false; setReading(false); }
  }
  async function submit() {
    if (busy || pendingRead.current) return;
    let question = text.trim();
    if (documentFile) {
      if (isExperiment(documentFile) && onExperiment) { onExperiment(question, documentFile); return; }
      pendingRead.current = true;
      setReading(true);
      try { question += "\n\nمحتوى الملف " + documentFile.name + ":\n" + await documentFile.text(); }
      catch { setFileError("تعذرت قراءة الملف."); return; }
      finally { pendingRead.current = false; setReading(false); }
      if (question.length > 20000) { setFileError("محتوى الملف يتجاوز حد الرسالة."); return; }
    }
    if (!question) return;
    if (running && onInterrupt) onInterrupt(question, detail, selectedImages);
    else if (!running && !documentFile && !visual && onExperiment && requestsSimulation(question)) onExperiment(question);
    else if (!running) onSend(question, detail, selectedImages);
  }
  return (
    <form
      onSubmit={e => { e.preventDefault(); void submit(); }}
      onDragOver={e => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); setDragging(true); } }}
      onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false); }}
      onDrop={e => {
        if (!e.dataTransfer.types.includes("Files")) return;
        e.preventDefault(); setDragging(false); void attach(Array.from(e.dataTransfer.files));
      }}
      onPaste={e => {
        const files = Array.from(e.clipboardData.files);
        if (files.length) { e.preventDefault(); void attach(files); }
      }}
      className={"glass composer-panel rounded-3xl p-4 md:p-5 " + (dragging ? "ring-2 ring-sky-500" : "")}
    >
      <div className="composer-editor">
        <div className="composer-measure" aria-hidden="true">{text + "\u200b"}</div>
        <textarea
          aria-label="رسالتك"
          rows={2}
          className="composer-message"
          maxLength={20000}
          placeholder={placeholder}
          value={text}
          disabled={busy}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) {
              e.preventDefault();
              if (!e.repeat && (text.trim() || documentFile) && !busy && !running) e.currentTarget.form?.requestSubmit();
            }
          }}
        />
      </div>
      {!pictures.length && savedImagePreview}
      {documentFile && <div className="flex gap-2 items-center mb-2"><span>{documentFile.name}</span>
        <button type="button" aria-label="إزالة المستند" disabled={busy || reading} onClick={() => setDocumentFile(undefined)}><X size={16}/></button></div>}
      {pictures.length > 0 && <ul className="flex flex-wrap gap-2 mb-3">
        {pictures.map((p, i) => <li key={i} className="flex items-center gap-1 rounded-lg border border-sky-100 p-1">
          <img src={p.url} alt={p.name} className="w-16 h-12 object-contain" />
          <button type="button" aria-label={"إزالة " + p.name} disabled={busy || reading}
            onClick={() => setPictures(pictures.filter((_, n) => n !== i))}><X size={15}/></button>
        </li>)}
      </ul>}
      <div className="flex flex-wrap justify-between items-center gap-2 border-t border-sky-100 pt-3">
        <div className="flex min-w-0 flex-1 items-center gap-2 flex-wrap">
          <input
            ref={file}
            type="file"
            accept={".jpg,.jpeg,.png,.webp,.txt,.md,.csv" + (onExperiment ? ",.xlsx,.pdf" : "")}
            className="hidden"
            multiple
            onChange={e => { const files = Array.from(e.target.files || []); e.target.value = ""; void attach(files, true); }}
          />
          <Button
            type="button"
            variant="ghost"
            aria-label="إرفاق ملف"
            disabled={busy || reading}
            onClick={() => file.current?.click()}
          >
            <Paperclip size={18} />
          </Button>
          <span className="text-xs muted">
            {text.length.toLocaleString("ar")} / ٢٠٬٠٠٠
          </span>
          {onExperiment && !documentFile && !visual && !running && <button type="button" className="text-xs text-sky-800" disabled={busy} onClick={()=>onExperiment(text.trim())}>فتح كتجربة</button>}
          <select
            aria-label="تفصيل الإجابة"
            className="rounded-xl border border-sky-100 bg-white/80 px-2 py-1 text-sm"
            value={detail}
            disabled={busy}
            onChange={(e) => setDetail(e.target.value as ResponseDetail)}
          >
            <option value="auto">تفصيل مناسب للسؤال</option>
            <option value="brief">مختصر</option>
            <option value="detailed">تفصيلي</option>
          </select>
        </div>
        <Button type="submit" disabled={busy || reading || (!text.trim() && !documentFile)} isLoading={busy}>
          <Send size={17} />
          {busy ? "جارٍ الإرسال" : running ? "إيقاف وإرسال التوجيه" : "إرسال"}
        </Button>
      </div>
      <p className="text-xs muted mt-3">
        {running ? "اكتب توجيهك، ثم اضغط إيقاف وإرسال التوجيه لاستكمال الحوار به." : "Enter للإرسال · Shift+Enter لسطر جديد · اسحب المرفق هنا أو الصقه بـ Ctrl+V" + (onExperiment ? " · Excel وPDF للمحاكاة" : "")}
      </p>
      {(error || fileError) && (
        <p role="alert" className="text-red-700 text-sm mt-3">
          {error || fileError}
        </p>
      )}
    </form>
  );
}
