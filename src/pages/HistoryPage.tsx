import { conversationPage } from "../api/conversations";
import { useDebouncedValue } from "../hooks/useDebouncedValue";
import { PageSkeleton } from "../components/ui/PageSkeleton";
import { Button } from "../components/ui/Button";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "../api/client";
import { endpoints } from "../api/endpoints";
import { ConversationSummary } from "../types";
import { Card, CardContent } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { Input } from "../components/ui/Input";
import { Search, Clock, ChevronLeft } from "lucide-react";
import { motion } from "motion/react";
import { useAuthStore } from "../store/authStore";

export function HistoryPage() {
  const navigate = useNavigate();
  const user = useAuthStore((state) => state.user);
  const [searchTerm, setSearchTerm] = useState("");

  const search = useDebouncedValue(searchTerm);
  const [offset, setOffset] = useState(0);
  const {
    data: history,
    isLoading,
    isError,
  } = useQuery(conversationPage(user?.id, search, offset));
  const filteredHistory = history?.items || [];

  return (
    <div className="max-w-4xl mx-auto w-full pb-20">
      <div className="mb-8">
        <h1 className="text-3xl font-bold mb-6">المحادثات المحفوظة</h1>
        <div className="relative max-w-md">
          <Search className="absolute right-3 top-1/2 -translate-y-1/2 w-5 h-5 text-[#617991]" />
          <Input
            placeholder="البحث في السجل..."
            className="pr-10"
            value={searchTerm}
            maxLength={200}
            onChange={(e) => { setSearchTerm(e.target.value); setOffset(0); }}
          />
        </div>
      </div>

      {isLoading ? (
        <PageSkeleton />
      ) : isError ? (
        <p role="alert" className="text-red-700">
          تعذر تحميل المحادثات. تحقق من الاتصال ثم حدّث الصفحة.
        </p>
      ) : !filteredHistory?.length ? (
        <div className="text-center py-20 border border-dashed border-[#cbddea] rounded-xl bg-[#f7fbfe]/50">
          <Clock className="w-12 h-12 text-[#617991] mx-auto mb-4 opacity-50" />
          <h3 className="text-lg font-medium text-[#617991]">
            لا توجد محادثات محفوظة بعد
          </h3>
        </div>
      ) : (
        <div className="grid gap-4">
          {filteredHistory.map((session, index) => (
            <motion.div
              key={session.conversation_id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: Math.min(index, 5) * 0.03 }}
            >
              <Card
                className="cursor-pointer hover:border-[#168bd2]/50 transition-all hover:bg-[#edf6fc] group"
                onClick={() =>
                  navigate(`/conversation/${session.conversation_id}`)
                }
              >
                <CardContent className="p-5 flex items-center justify-between gap-4">
                  <div className="flex-1 min-w-0">
                    <p className="text-base font-medium line-clamp-1 mb-2 group-hover:text-[#168bd2] transition-colors">
                      {session.title}
                    </p>
                    <div className="flex items-center gap-4 text-xs text-[#617991]">
                      <span className="flex items-center gap-1">
                        <Clock className="w-3 h-3" />
                        {new Date(session.updated_at).toLocaleString("ar-SA")}
                      </span>
                      <Badge
                        variant={
                          session.status === "complete"
                            ? "success"
                            : session.status === "failed"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {session.message_count} رسالة
                      </Badge>
                    </div>
                  </div>
                  <ChevronLeft className="w-5 h-5 text-[#617991] group-hover:text-[#168bd2] transition-colors shrink-0" />
                </CardContent>
              </Card>
            </motion.div>
          ))}
        </div>
      )}
      <div className="flex items-center justify-center gap-4 mt-6">
        <Button disabled={offset === 0 || isLoading} onClick={() => setOffset(n => Math.max(0, n - 30))}>السابق</Button>
        <span>صفحة {Math.floor(offset / 30) + 1}</span>
        <Button disabled={!history?.hasMore || isLoading} onClick={() => setOffset(n => n + 30)}>التالي</Button>
      </div>
    </div>
  );
}
