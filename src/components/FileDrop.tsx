import {useEffect, useState} from "react"
import {createPortal} from "react-dom"
import {UploadCloud} from "lucide-react"

export function FileDrop({disabled,onFiles}:{disabled:boolean;onFiles:(files:File[])=>void}){
  const [active,setActive]=useState(false)
  useEffect(()=>{
    let timer:number
    function clear(){window.clearTimeout(timer);setActive(false)}
    function over(e:DragEvent){
      if(!e.dataTransfer?.types.includes("Files"))return
      e.preventDefault()
      e.dataTransfer.dropEffect=disabled?"none":"copy"
      window.clearTimeout(timer)
      timer=window.setTimeout(clear,1200)
      setActive(!disabled)
    }
    function drop(e:DragEvent){
      clear()
      if(!e.dataTransfer?.types.includes("Files"))return
      e.preventDefault()
      if(!disabled)onFiles(Array.from(e.dataTransfer.files))
    }
    function leave(e:DragEvent){if(!e.relatedTarget)clear()}
    window.addEventListener("dragover",over)
    window.addEventListener("dragenter",over)
    window.addEventListener("drop",drop)
    window.addEventListener("dragend",clear)
    window.addEventListener("dragleave",leave)
    window.addEventListener("blur",clear)
    return ()=>{
      window.clearTimeout(timer)
      window.removeEventListener("dragover",over)
      window.removeEventListener("dragenter",over)
      window.removeEventListener("drop",drop)
      window.removeEventListener("dragend",clear)
      window.removeEventListener("dragleave",leave)
      window.removeEventListener("blur",clear)
    }
  },[disabled,onFiles])
  return active?createPortal(<div className="naml-drop" role="status" dir="rtl">
    <UploadCloud size={64}/><strong>أفلت ملفاتك هنا</strong>
  </div>,document.body):null
}
