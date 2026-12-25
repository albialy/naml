import { conversationPage } from "../../api/conversations";
import { PageSkeleton } from "../ui/PageSkeleton";
import { AntMark } from "../AntMark";
import { Appearance } from "../Appearance";
import { useState } from "react";
import {
  Outlet,
  Navigate,
  NavLink,
  Link,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Plus, History, PanelRight,
  MessageSquare,
  FolderOpen,
  Settings,
  LogOut,
  Menu,
  X,
  Shield,
  Home,
  Globe,
  FlaskConical, BookOpen,
} from "lucide-react";
import { useAuthStore } from "../../store/authStore";
import { apiClient } from "../../api/client";
import { ConversationSummary } from "../../types";
import { Button } from "../ui/Button";
export function AppLayout() {
  const { isAuthenticated, user, logout } = useAuthStore();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const cache = useQueryClient();
  const { data: page, isLoading } = useQuery(conversationPage(user?.id));
  const {data:teams}=useQuery({queryKey:["research",user?.id],enabled:!!user?.id,
    queryFn:async()=>(await apiClient.get("/research")).data})
  const chats = page?.items || [];
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  const nav = [
    { to: "/", label: "الرئيسية", icon: Home },
    { to: "/history", label: "المحادثات", icon: MessageSquare },
    { to: "/projects", label: "المشاريع", icon: FolderOpen },
    { to: "/simulation", label: "المحاكاة", icon: FlaskConical },
    ...(teams?.length || user?.role==="super_admin" ? [{to:"/research",label:"مراجعة الأبحاث",icon:BookOpen}]:[]),
    { to: "/browser", label: "المتصفح", icon: Globe },
    { to: "/settings", label: "الإعدادات", icon: Settings },
  ];
  return (
    <div dir="rtl" className="naml-shell min-h-screen font-sans" onKeyDown={e=>{if(e.key==="Escape")setOpen(false)}}>
      <header className="naml-top">
        <div className="flex items-center gap-3">
          <button type="button" className="soft-icon lg:hidden" aria-label={open?"إغلاق القائمة":"فتح القائمة"} aria-expanded={open} onClick={()=>setOpen(!open)}>
            {open?<X size={20}/>:<Menu size={20}/>}
          </button>
          <Link to="/" className="naml-brand" onClick={()=>setOpen(false)}><AntMark className="w-12 h-9"/>نمل</Link>
        </div>
        <div className="flex gap-3">
          <Link className="soft-icon" to="/history" title="المحادثات الأخيرة" aria-label="المحادثات الأخيرة" onClick={()=>setOpen(false)}><History size={20}/></Link>
          <Appearance/>
        </div>
      </header>
      <nav aria-label="التنقل السريع" className="naml-rail hidden lg:flex">
        <button type="button" className="soft-icon" aria-expanded={open} title="القائمة" aria-label="القائمة" onClick={()=>setOpen(!open)}><PanelRight size={20}/></button>
        {nav.map(({to,label,icon:Icon})=>
          <NavLink key={to} to={to} end={to==="/"} title={label} aria-label={label} className="soft-icon"><Icon size={21}/></NavLink>)}
        {user?.role==="super_admin" && <Link className="soft-icon" to="/admin" aria-label="إدارة النظام" title="إدارة النظام"><Shield size={20}/></Link>}
      </nav>
      {open && (
        <button
          aria-label="إغلاق القائمة"
          onClick={() => setOpen(false)}
          className="fixed inset-0 bg-slate-900/20 z-30"
        />
      )}
      <aside
        className={`glass naml-menu rounded-[28px] w-64 flex flex-col overflow-y-auto fixed top-16 bottom-3 right-3 lg:top-4 lg:right-4 lg:bottom-5 z-40 p-5 ${open ? "flex" : "hidden"}`}
      >
        <button className="soft-icon self-end" aria-label="طي القائمة" onClick={()=>setOpen(false)}><X size={17}/></button>
        <Link
          to="/"
          onClick={() => setOpen(false)}
          className="flex items-center gap-3 px-3 pt-3 pb-7"
        >
          <AntMark />
          <div>
            <strong className="text-3xl">نمل</strong>
            <p className="text-xs muted mt-1">أفكار أوضح، معًا</p>
          </div>
        </Link>
        <Link
          to="/"
          onClick={() => {
            setOpen(false);
            navigate("/");
          }}
          className="naml-new flex items-center justify-center gap-2 bg-sky-200/70 hover:bg-sky-200 rounded-2xl p-3 font-bold mb-5"
        >
          <Plus size={19} />
          محادثة جديدة
        </Link>
        <nav className="space-y-1">
          {nav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-4 py-3 rounded-xl text-sm ${isActive ? "bg-white/85 text-sky-800 font-bold shadow-sm" : "muted hover:bg-white/60"}`
              }
            >
              <item.icon size={19} />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-sky-200/60 mt-5 pt-4 flex-1 min-h-0 overflow-auto">
          <p className="muted text-xs mb-3 px-3">المحادثات الأخيرة</p>
          {chats.slice(0, 8).map((c) => (
            <Link
              onClick={() => setOpen(false)}
              key={c.conversation_id}
              to={`/conversation/${c.conversation_id}`}
              className={`block text-sm truncate rounded-xl px-3 py-3 mb-1 ${location.pathname.includes(c.conversation_id) ? "bg-sky-100" : "hover:bg-white/60"}`}
            >
              {c.title}
            </Link>
          ))}
          {isLoading && <PageSkeleton rows={2} />}
          {!isLoading && !chats.length && (
            <p className="text-xs muted px-3 leading-6">
              ستجد محادثاتك هنا بعد البدء.
            </p>
          )}
        </div>
        {user?.role === "super_admin" && (
          <Link
            to="/admin"
            className="flex gap-2 items-center text-xs muted py-3"
          >
            <Shield size={15} />
            إدارة النظام
          </Link>
        )}
        <div className="border-t border-sky-200/60 pt-4 flex items-center justify-between">
          <div>
            <p className="font-bold text-sm">{user?.username}</p>
            <p className="text-xs muted">مساحتك الشخصية</p>
          </div>
          <Button
            aria-label="تسجيل الخروج"
            variant="ghost"
            onClick={async () => {
              try {
                await apiClient.post("/auth/logout");
              } finally {
                cache.clear();
                logout();
                navigate("/login");
              }
            }}
          >
            <LogOut size={17} />
          </Button>
        </div>
      </aside>
      <main className="naml-main min-w-0">
        <div className="naml-content">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
