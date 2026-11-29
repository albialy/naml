import { useNavigate } from "react-router-dom"
import { useAuthStore } from "../store/authStore"

let pending: { key: string; user: string; file?: File; question: string } | null = null
export function peekRequest(key: string | undefined, user: string | undefined) {
  return pending && pending.key === key && pending.user === user ? pending : undefined
}
export function clearRequest(key: string | undefined) {
  if (pending?.key === key) pending = null
}
export function useStartExperiment(projectId?: string | null) {
  const navigate = useNavigate(),
    user = useAuthStore((s) => s.user?.id)
  return (question: string, file?: File) => {
    const key = crypto.randomUUID()
    pending = { key, user, file, question: question.slice(0, 6000) }
    navigate("/simulation" + (projectId ? "?project_id=" + encodeURIComponent(projectId) : ""), {
      state: { requestKey: key },
    })
  }
}
export function requestsSimulation(s: string) {
  if (/^محاكا[ةه]\s/iu.test(s.trim())) return true
  return /(?:^|\s)(?:(?:اريد|أريد|عايز|عاوز|أرغب|ممكن|اعمل|إعمل|اعمل لي|شغّل|شغل|أنشئ|انشئ|ابنِ|جهز|صمم|نفذ|نريد)\s+(?:(?:منك|ان|أن|تعمل|عمل|تجري|تقوم|بعمل|لي|لنا|تجربة|نموذج)\s+){0,5}(?:ب?محاكاة|ب?محاكاه)|حاك[يِ]?\s+|simulate\s+|run a simulation)/iu.test(
    s.trim(),
  )
}
