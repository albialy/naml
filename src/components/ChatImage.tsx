import { useEffect, useState } from "react";
import { apiClient } from "../api/client";

export function ChatImage({ conversationId, digest, index, compact = false }: { conversationId: string; digest: string; index: number; compact?: boolean }) {
  const [src, setSrc] = useState("");
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let url = "";
    setSrc("");
    setError(false);
    apiClient.get<Blob>("/conversations/" + encodeURIComponent(conversationId) + "/images/" + digest,
      { responseType: "blob", signal: controller.signal })
      .then(({ data }) => {
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(data);
        setSrc(url);
      })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [conversationId, digest]);
  if (!src) return <span className="text-xs muted">{error ? "تعذر عرض الصورة" : "جارٍ تحميل الصورة…"}</span>;
  return <a href={src} target="_blank" rel="noopener noreferrer">
    <img src={src} alt={"الصورة المرفقة " + (index + 1)} className={compact ? "w-12 h-10 rounded object-contain" : "max-w-40 max-h-28 rounded-lg object-contain"} />
  </a>;
}
