import { useRef, useState, useEffect } from "react";
import { imageDataUrl, maxImageBytes } from "../lib/imageAttachments";
import { Paperclip, Send, X } from "lucide-react";
import { Button } from "./ui/Button";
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
  usingSavedImages = false,
}: {
  onSend: (text: string, detail: ResponseDetail, images?: string[]) => void;
  usingSavedImages?: boolean;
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
  const visual = !!selectedImages || usingSavedImages;
  const previousReset = useRef(resetKey);
  useEffect(() => {
    if (previousReset.current !== resetKey) { setText(""); setPictures([]); setFileError(""); previousReset.current = resetKey; }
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
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (text.trim() && !busy && !reading) {
          if (running && onInterrupt) onInterrupt(text.trim(), detail, selectedImages);
          else if (!running && !visual && onExperiment && requestsSimulation(text)) onExperiment(text.trim());
          else if (!running) onSend(text.trim(), detail, selectedImages);
        }
      }}
      className="glass rounded-3xl p-4 md:p-5"
    >
      <textarea
        aria-label="رسالتك"
        className="w-full min-h-20 max-h-64 resize-y bg-transparent outline-none text-base leading-8"
        maxLength={20000}
        placeholder={placeholder}
        value={text}
        disabled={busy}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) {
            e.preventDefault();
            if (!e.repeat && text.trim() && !busy && !running) e.currentTarget.form?.requestSubmit();
          }
        }}
      />
      {pictures.length > 0 && <ul className="flex flex-wrap gap-2 mb-3">
        {pictures.map((p, i) => <li key={i} className="flex items-center gap-1 rounded-lg border border-sky-100 p-1">
          <img src={p.url} alt={p.name} className="w-16 h-12 object-contain" />
          <button type="button" aria-label={"إزالة " + p.name} disabled={busy || reading}
            onClick={() => setPictures(pictures.filter((_, n) => n !== i))}><X size={15}/></button>
        </li>)}
      </ul>}
      <div className="flex justify-between items-center gap-2 border-t border-sky-100 pt-3">
        <div className="flex items-center gap-2 flex-wrap">
          <input
            ref={file}
            type="file"
            accept={".jpg,.jpeg,.png,.webp,.txt,.md,.csv" + (onExperiment ? ",.xlsx,.pdf" : "")}
            className="hidden"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (!f) return;
              setFileError("");
              if (/\.(jpe?g|png|webp)$/i.test(f.name) || f.type.startsWith("image/")) {
                if (!["image/jpeg", "image/png", "image/webp"].includes(f.type)) {
                  setFileError("اختر صورة JPG أو PNG أو WebP."); return;
                }
                if (pictures.length >= 3 || pictures.reduce((n, p) => n + p.size, f.size) > maxImageBytes) {
                  setFileError("يمكن إرفاق ثلاث صور بحد إجمالي ٣ ميغابايت."); return;
                }
                setReading(true);
                try {
                  const url = await imageDataUrl(f);
                  setPictures((current) => [...current, {url, size: f.size, name: f.name}]);
                } catch { setFileError("تعذرت قراءة الصورة."); }
                finally { setReading(false); }
                return;
              }
              if (onExperiment && /\.(xlsx|pdf)$/i.test(f.name)) {
                if (f.size > 4*1024*1024) {setFileError("حجم ملف المحاكاة يتجاوز ٤ ميغابايت.");return;}
                if (visual) {setFileError("أكمل سؤال الصور أولًا، ثم افتح ملف المحاكاة.");return;}
                onExperiment(text.trim(),f);return;
              }
              if (!/\.(txt|md|csv)$/i.test(f.name) || f.size > 60000) {
                setFileError(
                  "اختر صورة JPG أو PNG أو WebP، أو ملف TXT أو MD أو CSV بحجم أقل من 60 كيلوبايت.",
                );
                return;
              }
              try {
                const content = await f.text();
                setText((previous) => {
                  const next =
                    previous + "\n\nمحتوى الملف " + f.name + ":\n" + content;
                  if (next.length > 20000) {
                    setFileError("محتوى الملف يتجاوز حد الرسالة: 20000 حرف.");
                    return previous;
                  }
                  return next;
                });
              } catch {
                setFileError("تعذرت قراءة الملف.");
              }
            }}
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
          {onExperiment && !visual && !running && <button type="button" className="text-xs text-sky-800" disabled={busy} onClick={()=>onExperiment(text.trim())}>فتح كتجربة</button>}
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
        <Button type="submit" disabled={busy || reading || !text.trim()} isLoading={busy}>
          <Send size={17} />
          {busy ? "جارٍ الإرسال" : running ? "إيقاف وإرسال التوجيه" : "إرسال"}
        </Button>
      </div>
      <p className="text-xs muted mt-3">
        {running ? "اكتب توجيهك، ثم اضغط إيقاف وإرسال التوجيه لاستكمال الحوار به." : "Enter للإرسال · Shift+Enter لسطر جديد · إرفاق صورة للسؤال عنها" + (onExperiment ? " · Excel وPDF للمحاكاة" : "")}
      </p>
      {(error || fileError) && (
        <p role="alert" className="text-red-700 text-sm mt-3">
          {error || fileError}
        </p>
      )}
    </form>
  );
}
