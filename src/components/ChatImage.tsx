import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "../api/client";
import { useAuthStore } from "../store/authStore";

export function ChatImage({ conversationId, digest, index, compact = false }: { conversationId: string; digest: string; index: number; compact?: boolean }) {
  const user = useAuthStore(s => s.user);
  const container = useRef<HTMLSpanElement>(null);
  const [visible, setVisible] = useState(false);
  const [src, setSrc] = useState("");
  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) { setVisible(true); observer.disconnect(); }
    }, { rootMargin: "200px" });
    if (container.current) observer.observe(container.current);
    return () => observer.disconnect();
  }, []);
  const query = useQuery({
    queryKey: ["chat-image", user?.id, conversationId, digest],
    queryFn: async ({ signal }) => (await apiClient.get<Blob>("/conversations/" + encodeURIComponent(conversationId) + "/images/" + digest, { responseType: "blob", signal })).data,
    enabled: visible && !!user,
    staleTime: Infinity,
    gcTime: 60_000,
  });
  useEffect(() => {
    if (!query.data) { setSrc(""); return; }
    const url = URL.createObjectURL(query.data);
    setSrc(url);
    return () => URL.revokeObjectURL(url);
  }, [query.data]);
  return <span ref={container} className={compact ? "inline-flex w-12 min-h-10" : "inline-flex min-w-24 min-h-20"}>
    {src ? <a href={src} target="_blank" rel="noopener noreferrer"><img src={src} decoding="async" loading="lazy" alt={"الصورة المرفقة " + (index + 1)} className={compact ? "w-12 h-10 rounded object-contain" : "max-w-40 max-h-28 rounded-lg object-contain"}/></a>
      : <span className="text-xs muted">{query.isError ? "تعذر عرض الصورة" : "جارٍ تحميل الصورة…"}</span>}
  </span>;
}
