import {useState, type PointerEvent} from "react"
import {Ellipsis} from "lucide-react"
import {solve, type Values} from "./capacity"

function numeric(v:string) {
  return Number(v.replace(/[٠-٩]/g,c=>String(c.charCodeAt(0)-1632)))
}
export function Duration({values,change}:{values:Values;change:(v:string)=>void}) {
  const [dial,setDial]=useState(()=>{
    try{return localStorage.getItem("naml.duration")==="dial"}catch{return false}
  })
  const [options,show]=useState(false)
  const net=numeric(values.shift)-numeric(values.rest)
  const max=Number.isInteger(net)&&net>0&&net<=1440?net:1440
  const value=Math.min(max,Math.max(0,numeric(values.down)||0))
  const ratio=value/max
  function rotate(e:PointerEvent<HTMLDivElement>) {
    if(!e.currentTarget.hasPointerCapture(e.pointerId))return
    const r=e.currentTarget.getBoundingClientRect()
    const x=e.clientX-r.left-r.width/2,y=e.clientY-r.top-r.height/2
    if(Math.hypot(x,y)<10)return
    const degrees=Math.atan2(x,-y)*180/Math.PI
    if(Math.abs(degrees)>150)return
    change(String(Math.round(max*Math.max(0,Math.min(1,(degrees+135)/270)))))
  }
  let out: ReturnType<typeof solve>|undefined
  try {out=solve(values)} catch { /* Validation messages belong to the submit action. */ }
  return <div className="duration">
    <div className="sim-bar">
      <strong>مدة التوقف</strong>
      <label><input aria-label="مدة التوقف بالدقائق" value={values.down} inputMode="numeric"
        maxLength={7} dir="ltr" onChange={e=>change(e.target.value)}/> دقيقة</label>
      <button className="soft-icon" type="button" title="طريقة التحكم" aria-label="طريقة التحكم"
        aria-expanded={options} onClick={()=>show(!options)}><Ellipsis/></button>
    </div>
    {options && <div className="sim-actions">
      {["شريط منزلق","قرص دوار"].map((label,i)=><button type="button" key={label}
        className="sim-chip" aria-pressed={dial===!!i} onClick={()=>{
          setDial(!!i);show(false)
          try{localStorage.setItem("naml.duration",i?"dial":"slider")}catch{}
        }}>{label}</button>)}
    </div>}
    {dial ? <div className="naml-dial" role="slider" tabIndex={0} aria-label="زمن التوقف"
      aria-valuemin={0} aria-valuemax={max} aria-valuenow={value}
      style={{background:"conic-gradient(from -135deg,var(--lit) "+ratio*270+"deg,var(--line) 0 270deg,transparent 0)"}}
      onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);rotate(e)}}
      onPointerMove={rotate}
      onKeyDown={e=>{
        const v:Record<string,number>={Home:0,End:max,ArrowUp:value+1,ArrowRight:value+1,ArrowDown:value-1,ArrowLeft:value-1}
        if(Object.prototype.hasOwnProperty.call(v,e.key)){e.preventDefault();change(String(Math.max(0,Math.min(max,v[e.key]))))}
      }}><b>{value}</b></div> :
      <input className="naml-slider" aria-label="زمن التوقف" type="range" min={0} max={max}
        value={value} dir="rtl" onChange={e=>change(e.target.value)}
        style={{background:"linear-gradient(to left,var(--end),var(--lit) "+ratio*100+"%,var(--well) 0)"}}/>}
    <div className="sim-bar"><small>٠ دقيقة</small><small>{max} دقيقة</small></div>
    {out && <div className="sim-bar naml-result" aria-live="polite">
      <div>الإنتاج المتوقع بعد الهدر<br/><strong>{out.actual.toLocaleString("en-US",{maximumFractionDigits:4})}</strong> وحدة</div>
      <div className="naml-bars" aria-label="إنتاج المحطات قبل الهدر" role="img">
        {Array.from({length:Math.min(30,out.normal+out.affected)},(_,i)=>{
          const loss=i>=Math.round(out.normal*Math.min(30,out.normal+out.affected)/(out.normal+out.affected))
          return <i key={i} style={{height:(loss?out.partial/out.full*100:100)+"%",background:loss?"var(--end)":"var(--bar)"}}/>
        })}
      </div>
    </div>}
  </div>
}
