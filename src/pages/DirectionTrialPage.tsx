import { postTask } from "../api/tasks";
import { isAxiosError } from "axios"
import { useQueryClient } from "@tanstack/react-query"
import { useMemo } from "react"
import { apiClient } from "../api/client"
import { useAuthStore } from "../store/authStore"
import { DirectionTrial, type TrialGateway } from "../simulation/DirectionTrial"

import { visualQuestions } from "../simulation/visualQuestions"
import { imageDataUrl } from "../lib/imageAttachments"

export function DirectionTrialPage({ visual = false }: { visual?: boolean }) {
  const user = useAuthStore((s) => s.user)
  const cache = useQueryClient()
  const gateway = useMemo<TrialGateway>(() => ({
    async ask(prompt, image) {
      let images: string[] | undefined
      if (image) {
        const response = await fetch(image)
        if (!response.ok || !response.headers.get("content-type")?.startsWith("image/")) throw new Error("تعذر تحميل الصورة")
        images = [await imageDataUrl(await response.blob())]
      }
      const { data } = await postTask({ task: prompt, response_detail: "brief", images })
      void cache.invalidateQueries({ queryKey: ["conversations", user?.id] })
      return { id: data.session_id, conversation: data.conversation_id }
    },
    async read(id, signal) {
      try {
        const { data } = await apiClient.get("/task/" + encodeURIComponent(id) + "/status", { signal })
        if (data.status === "complete") return { status: "complete", answer: data.final_synthesis || "" }
        if (data.status === "failed" || data.status === "cancelled") return { status: "failed" }
        return { status: "pending" }
      } catch (error) {
        if (isAxiosError(error) && [403, 404].includes(error.response?.status || 0)) return { status: "failed" }
        throw error
      }
    },
  }), [user?.id, cache])

  const key = (visual ? "naml.visual-trial.v1." : "naml.direction-trial.v1.") + user?.id
  return user ? <DirectionTrial key={key} storageKey={key} questions={visual ? visualQuestions : undefined} gateway={gateway} /> : null
}
