export {}
type Piece = { name: string; line: number; end: number; body: string; words: string }
let pieces: Piece[] = []
const skip = new Set("ما من في الي علي عن هو هي كم كيف اين هل الذي التي بين هذا هذه يريد اريد what how the are and for with".split(" "))
function normalize(text:string) {
  return text.normalize("NFKC").toLowerCase().replace(/[أإآٱ]/g,"ا").replace(/ى/g,"ي")
    .replace(/[ًٌٍَُِّْـ]/g,"").replace(/[٠-٩]/g,n=>String(n.charCodeAt(0)-1632))
    .replace(/[^\p{L}\p{N}_]+/gu," ").trim()
}
function index(name:string, text:string, target:Piece[]) {
  let at=0, line=1
  while (at<text.length) {
    let stop=Math.min(at+720,text.length)
    if(stop<text.length) {
      const cut=text.lastIndexOf("\n",stop-1)
      if(cut>at+320) stop=cut+1
      else if(/[\uD800-\uDBFF]/.test(text[stop-1])) stop--
    }
    const body=text.slice(at,stop)
    const end=line+(body.match(/\n/g)?.length||0)-(body.endsWith("\n")?1:0)
    if(body.trim()) target.push({name,line,end,body,words:" "+normalize(body)+" "})
    if(stop===text.length) break
    let next=stop-96
    const nl=text.indexOf("\n",next)
    if(nl>=next && nl<stop-1) next=nl+1
    if(/[\uDC00-\uDFFF]/.test(text[next])) next--
    line+=text.slice(at,next).match(/\n/g)?.length||0
    at=next
  }
}
function search(q:string) {
  const terms=Array.from(new Set(normalize(q).split(" ").filter(t=>t && !skip.has(t)))).slice(0,32)
  if(!terms.length) return []
  const counts=terms.map(()=>0)
  const hits:{p:Piece; ids:number[]; exact:number}[]=[]
  for(const p of pieces){
    let exact=0
    const ids:number[]=[]
    terms.forEach((t,i)=>{
      const literal=p.words.includes(" "+t+" ")
      const stem=t.replace(/^(وال|ال)(?=.{3})/,"")
      if(literal || (stem.length>=3 && !/^\d+$/.test(t) && p.words.includes(stem))) {
        ids.push(i); counts[i]++
        if(literal) exact++
      }
    })
    if(ids.length) hits.push({p,ids,exact})
  }
  const weights=counts.map(c=>1+Math.log((pieces.length+1)/(c+1)))
  const covered=new Set<number>(), names=new Set<string>(), seen=new Set<string>()
  const results=[]
  for(let k=0;k<6;k++){
    let best=0, winner:typeof hits[number]|undefined
    for(const h of hits){
      if(seen.has(h.p.body)) continue
      const score=(h.ids.reduce((s,i)=>s+weights[i]*(covered.has(i)?.32:1),0)+h.exact*.35)
        *(names.has(h.p.name)?.68:1)
      if(score>best){winner=h;best=score}
    }
    if(!winner) break
    const {name,line,end,body}=winner.p
    seen.add(body);names.add(name);winner.ids.forEach(i=>covered.add(i))
    results.push({name,line,end,body})
  }
  return results
}
self.onmessage=async ({data})=>{
  try {
    if(data.query!==undefined) { self.postMessage({hits:search(data.query)});return }
    const files:File[]=data.files
    if(!files.length || files.length>40 || files.reduce((n,f)=>n+f.size,0)>32*1024**2)
      throw Error("اختر حتى ٤٠ ملفًا بإجمالي ٣٢ ميبيبايت.")
    if(new Set(files.map(f=>f.name)).size!==files.length) throw Error("اختر ملفات بأسماء مختلفة.")
    const target:Piece[]=[]
    for(const f of files){
      if(!/\.(txt|md|mdx|rst|tex|csv|tsv|jsonl|ndjson|geojson|json|py|ts|tsx|js|jsx|log|xml|html|sql|css|scss|yaml|yml|ini|toml|r|c|cpp|h|hpp|cs|java|go|rust|rs|sh|rb|php|vue|svelte|kt|swift|dart|mjs|cjs|srt|vtt|bib|ris|htm|svg|ipynb|graphql|lua|pl|scala|matlab|m|jl|ps1)$/i.test(f.name))
        throw Error("صيغة غير مدعومة في البحث المحلي. اختر ملفات نصية أو أكواد.")
      const text=new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer())
      if(text.includes("\0") || !text.trim()) throw Error("ملف فارغ أو غير نصي: "+f.name)
      index(f.name,text.replace(/\r\n?/g,"\n"),target)
    }
    pieces=target
    self.postMessage({count:pieces.length})
  } catch(e){ self.postMessage({error:e instanceof TypeError?"تأكد من ترميز UTF-8 للملفات.":String(e)}) }
}
