import {VerificationLog} from "../../components/VerificationLog"
import {useState} from "react"
import {useQuery,useQueryClient} from "@tanstack/react-query"
import {Link} from "react-router-dom"
import {apiClient} from "../../api/client"
import {useAuthStore} from "../../store/authStore"
import type {User} from "../../types"
import "../research.css"

type Account=User & {review_owner?:string;pending_password?:boolean}
export function AdminUsers(){
  const me=useAuthStore(s=>s.user?.id)
  const cache=useQueryClient()
  const [open,setOpen]=useState(false)
  const [busy,setBusy]=useState(false)
  const [notice,setNotice]=useState("")
  const {data=[],isLoading,isError}=useQuery<Account[]>({queryKey:["admin_users",me],
    queryFn:async()=>(await apiClient.get("/admin/users")).data})
  async function save(body:object,id?:string){
    setBusy(true);setNotice("")
    try{
      if(id) await apiClient.put("/admin/users/"+id,body)
      else await apiClient.post("/admin/users",body)
      setOpen(false)
      setNotice(id?"تم تحديث الصلاحيات":"تم إنشاء الحساب. يجب تغيير كلمة المرور المؤقتة عند أول دخول.")
      await Promise.all(["admin_users","research","board"].map(k=>cache.invalidateQueries({queryKey:[k]})))
    }catch{setNotice(id?"تعذر التحديث. راجع الصلاحيات.":"تعذر إنشاء الحساب. راجع البيانات وجرّب اسمًا غير مستخدم.")}
    finally{setBusy(false)}
  }
  return <div className="nr" dir="rtl">
    <header><div><small>إدارة النظام</small><h1>المستخدمون</h1></div>
    <button disabled={busy} onClick={()=>{setOpen(!open);setNotice("")}}>{open?"إلغاء":"+ إضافة مستخدم"}</button></header>
    {open&&<form className="nrbox" onSubmit={e=>{
      e.preventDefault()
      const f=new FormData(e.currentTarget)
      void save({username:f.get("name"),password:f.get("password"),role:"user",temporary:true,reviewer:f.has("review")})
    }}>
      <h2>حساب مستخدم عادي</h2>
      <label>اسم المستخدم<input name="name" required autoComplete="off" minLength={3} maxLength={60}/></label>
      <label>كلمة مرور مؤقتة · 12 حرفًا على الأقل<input name="password" type="password" autoComplete="new-password" required minLength={12} maxLength={128}/></label>
      <label><input type="checkbox" name="review"/> السماح بمراجعة الأبحاث معي</label>
      <small>الصلاحية اختيارية. لا تفتح للمستخدم مشاريعك أو محادثاتك. سلّمه كلمة المرور على قناة خاصة.</small>
      <button disabled={busy}>إنشاء الحساب</button>
    </form>}
    <p role="status">{notice||(isError?"تعذر تحميل الحسابات":isLoading?"جارٍ التحميل…":"")}</p>
    {data.map(u=><section className="nrbox" key={u.id}>
      <header><h2><bdi>{u.username}</bdi></h2><span>{u.is_active?(u.pending_password?"بانتظار أول دخول":"نشط"):"موقوف"}</span></header>
      <small>{u.role==="user"?"مستخدم عادي":u.role==="operator"?"مشغّل":"مدير أعلى"} {u.review_owner?" · مراجعة الأبحاث":""} · حد الجلسات {u.session_limit<=0?"غير محدود":u.session_limit}</small>
      <div className="nrrow">
        {u.role==="user"&&(!u.review_owner||u.review_owner===me)&&<button className="alt" disabled={busy} onClick={()=>{
          if(!u.review_owner||window.confirm("سحب صلاحية المراجعة؟ ستبقى بيانات المراجعة محفوظة عند إعادة منحها."))void save({reviewer:!u.review_owner},u.id)
        }}>{u.review_owner?"سحب صلاحية المراجعة":"منح صلاحية المراجعة"}</button>}
        {u.review_owner===me&&u.is_active&&<Link to={"/research?member="+u.id}>مساحة المراجعة</Link>}
        {u.id!==me&&u.role==="user"&&<button className="alt" disabled={busy} onClick={()=>{
          if(!u.is_active||window.confirm("إيقاف الحساب وإنهاء صلاحية جلساته؟"))void save({is_active:!u.is_active},u.id)
        }}>{u.is_active?"إيقاف الحساب":"تفعيل الحساب"}</button>}
      </div>
      <VerificationLog owner={u.id}/>
    </section>)}
  </div>
}
