import { apiClient } from "./client";
import type { ConversationSummary } from "../types";
export const conversationPage = (userId?: string, search = "", offset = 0) => ({
  queryKey: ["conversations", userId, search, offset],
  queryFn: async ({ signal }: { signal: AbortSignal }) => {
    const response = await apiClient.get<ConversationSummary[]>("/conversations", { signal, params: { limit: 30, offset, search } });
    return { items: response.data, hasMore: response.headers["x-has-more"] === "true" };
  },
  enabled: !!userId,
});
