import { Appearance } from "../components/Appearance"
import { AntMark } from "../components/AntMark";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAuthStore } from "../store/authStore";
import { apiClient } from "../api/client";
import { endpoints } from "../api/endpoints";
import { Button } from "../components/ui/Button";
import { Input } from "../components/ui/Input";
import { Card, CardContent } from "../components/ui/Card";
import { motion } from "motion/react";
import { githubAuthMessage } from "../lib/githubAuth";

export function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [activate,setActivate]=useState(false)
  const [replacement,setReplacement]=useState("")
  const [confirm,setConfirm]=useState("")
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const { login } = useAuthStore();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const providers = useQuery({queryKey: ["auth-providers"], queryFn: async () => (await apiClient.get("/auth/providers")).data});

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if(activate && replacement!==confirm){setError("كلمتا المرور مختلفتان");return}
    setIsLoading(true);

    try {
      const response = await apiClient.post(endpoints.auth.login, {
        username,
        password,
        replacement:activate?replacement:undefined,
      });

      if(response.data.change_required){setActivate(true);return}
      const token = response.data.access_token || response.data.token;
      const user = response.data.user || {
        id: response.data.id || "unknown-id",
        username: response.data.username,
        role: response.data.role,
      };

      if (!token || !user.username) {
        throw new Error("استجابة غير صالحة من الخادم");
      }

      login(token, user);

      navigate(response.data.reviewer?"/research":"/");
    } catch (err: any) {

      let errMsg = "فشل تسجيل الدخول. تأكد من صحة البيانات.";
      if (err.response?.data?.detail?.error) {
        errMsg = err.response.data.detail.error;
      } else if (
        err.response?.data?.detail &&
        typeof err.response.data.detail === "string"
      ) {
        errMsg = err.response.data.detail;
      } else if (
        err.message &&
        err.message !== "Request failed with status code 401"
      ) {
        errMsg = err.message;
      }
      setError(errMsg);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div
      className="min-h-screen bg-[#eaf4fa] flex items-center justify-center p-4 pt-16"
      dir="rtl"
    >
      <div className="absolute top-4 left-4"><Appearance /></div>
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="w-full max-w-md"
      >
        <div className="text-center mb-8">
          <AntMark className="w-16 h-16 mx-auto mb-4 text-sky-700" />
          <h1 className="text-4xl font-bold text-slate-800 mb-2 tracking-tight">
            نمل <span className="text-[#617991] font-normal mx-2">|</span> NAML
          </h1>
          <p className="text-[#617991] text-lg font-medium">
            قوة التفكير الجماعي
          </p>
        </div>

        <motion.div
          animate={error ? { x: [-10, 10, -10, 10, 0] } : {}}
          transition={{ duration: 0.4 }}
        >
          <Card className="border-[#cbddea]">
            <CardContent className="pt-6">
              <form onSubmit={handleLogin} className="space-y-4">
                <div className="space-y-2">
                  <Input
                    type="text"
                    placeholder="اسم المستخدم"
                    value={username}
                    autoComplete="username" onChange={(e) => {setActivate(false);setUsername(e.target.value)}}
                    required
                  />
                </div>
                <div className="space-y-2">
                  <Input
                    type="password"
                    placeholder="كلمة المرور"
                    value={password}
                    autoComplete="current-password" onChange={(e) => {setActivate(false);setPassword(e.target.value)}}
                    required
                  />
                </div>

                {activate && <div className="space-y-3">
                  <p>أول دخول للحساب. اختر كلمة مرور شخصية مختلفة من 12 إلى 128 حرفًا.</p>
                  <Input type="password" autoComplete="new-password" minLength={12} maxLength={128} required placeholder="كلمة المرور الجديدة" value={replacement} onChange={e=>setReplacement(e.target.value)}/>
                  <Input type="password" autoComplete="new-password" required placeholder="تأكيد كلمة المرور" value={confirm} onChange={e=>setConfirm(e.target.value)}/>
                </div>}
                <p className="text-sm leading-6 text-slate-600">نمل في مرحلة التجربة. يستطيع المدير الأعلى مراجعة المحادثات والجلسات ونتائجها وسجل التحقق. تجنّب مشاركة بيانات المرضى أو الأسرار.</p>
                {error && (
                  <div className="text-red-500 text-sm text-center bg-red-500/10 p-2 rounded">
                    {error}
                  </div>
                )}
                {params.get("github_error") && <p role="alert" className="text-red-700 text-sm leading-7">{githubAuthMessage(params.get("github_error"))}</p>}

                <Button
                  type="submit"
                  className="w-full"
                  size="lg"
                  isLoading={isLoading}
                >
                  {activate?"حفظ كلمة المرور والدخول":"تسجيل الدخول"}
                </Button>

                <div className="relative py-4 flex items-center justify-center">
                  <div className="absolute inset-0 flex items-center">
                    <div className="w-full border-t border-[#cbddea]"></div>
                  </div>
                  <div className="relative bg-[#f7fbfe] px-4 text-sm text-[#617991]">
                    أو
                  </div>
                </div>

                <div className="space-y-2">
                  <Button
                    type="button"
                    variant="outline"
                    className="w-full relative opacity-50 cursor-not-allowed"
                    disabled
                  >
                    تسجيل الدخول عبر Google
                    <span className="absolute left-2 top-1/2 -translate-y-1/2 bg-[#cbddea] text-xs px-2 py-0.5 rounded">
                      قريباً
                    </span>
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    className="w-full"
                    disabled={!providers.data?.github?.enabled}
                    onClick={() => window.location.assign("/api/auth/github/start")}
                  >
                    تسجيل الدخول عبر GitHub
                  </Button>
                  {!providers.data?.github?.enabled && <p className="text-xs muted text-center">{providers.isError ? "تعذر التحقق من إعداد GitHub." : "الدخول عبر GitHub غير مفعّل على الخادم بعد."}</p>}
                </div>
              </form>
            </CardContent>
          </Card>
        </motion.div>
      </motion.div>
    </div>
  );
}
