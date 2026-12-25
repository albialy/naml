import { useState } from "react"
import { Moon, Sun } from "lucide-react"

export function Appearance() {
  const [dark,setDark] = useState(() => document.documentElement.dataset.naml === "dark")
  const title = dark ? "المظهر الفاتح" : "المظهر الداكن"
  function switchMode() {
    const mode = dark ? "light" : "dark"
    document.documentElement.dataset.naml = mode
    setDark(!dark)
    try { localStorage.setItem("naml.appearance", mode) } catch { /* session only */ }
  }
  return <button type="button" className="soft-icon" onClick={switchMode} title={title} aria-label={title}>
    {dark ? <Sun size={21}/> : <Moon size={21}/>}
  </button>
}
