export const titles = {
  stations: "المحطات الحالية", cycle: "دقائق لكل وحدة", shift: "دقائق الوردية",
  rest: "استراحة الجميع بالدقائق", affected: "محطات تتعطل", down: "دقائق التعطل لكل منها",
  waste: "الهدر ٪", target: "هدف الوحدات الصالحة"
}
type Field = keyof typeof titles
export const fields = Object.keys(titles) as Field[]
export type Values = Record<Field,string>
function digits(s:string) {
  return s.replace(/[٠-٩]/g,c=>String(c.charCodeAt(0)-1632)).replace(/٫/g,".")
}
function normalize(s:string) {
  return digits(s.normalize("NFKC")).replace(/[ً-ٟـ]/g,"").replace(/[أإآ]/g,"ا").replace(/٪/g,"%").replace(/(\d)[٬,](?=\d{3}(?!\d))/g,"$1")
}
export function relevant(text:string){
  return /انتاج|تعبئ|محط|عبو/.test(normalize(text))
}
export function suggest(question:string, excerpts:string[]){
  const texts=[question,...excerpts].map(normalize)
  const values={} as Values
  const origins={} as Record<Field,string>
  function read(field:Field, regex:RegExp, fixed?:number) {
    const found=new Map<string,number>()
    texts.forEach((text,i)=>{
      for(const m of text.matchAll(regex)){
        const v=String(fixed??(Number(m[1])*(m[2]?.startsWith("ساع")?60:1)))
        if(!found.has(v)) found.set(v,i)
      }
    })
    const [v,i]=found.entries().next().value||["",0]
    values[field]=found.size===1?v:""
    origins[field]=found.size>1?"قيم متعارضة":v?(i?"المقطع "+i:"السؤال"):"يلزم تحديدها"
  }
  read("stations",/(\d+)\s*(?:عاملا?|موظفا?)\s*(?=[.،\n]|$|كل|يعمل)/g)
  read("cycle",/(?:لكل عبوة|زمن التعبئة|لكل وحدة|زمن الخدمة)[^\d\n.]{0,55}(\d+(?:\.\d+)?)\s*(?:دقائق|دقيقة)/g)
  read("shift",/(\d+(?:\.\d+)?)\s*(ساعات|ساعة)\s*(?:يوميا|عمل|في اليوم|للوردية|بالوردية)/g)
  read("rest",/استراحة[^\d.\n]{0,16}(\d+(?:\.\d+)?)\s*(دقيقة|دقائق|ساعة|ساعات)/g)
  read("waste",/هدر[^\d.\n]{0,32}(\d+(?:\.\d+)?)\s*%/g)
  read("target",/(?:المطلوب|الهدف|نستهدف|المستهدف)[^\d.\n]{0,25}(\d+)\s*(?:عبوة|وحدة)/g)
  if(/محطت[اي]ن[^.\n]{0,40}تعطل|تتعطل\s+محطت[اي]ن/.test(texts[0])) read("affected",/محطت[اي]ن/g,2)
  else read("affected",/(?:تتعطل|تعطل)\s*(\d+)\s*محط/g)
  if(/تعطل[^.\n]{0,35}ساعتين/.test(texts[0])) read("down",/ساعتين/g,120)
  else read("down",/تعطل(?:\s*\d+\s*محطات)?[^\d.\n]{0,32}(\d+(?:\.\d+)?)\s*(دقيقة|دقائق|ساعات|ساعة)/g)
  return {values,origins}
}
export function solve(values:Values){
  function number(k:Field, scale=false){
    const s=digits(values[k].trim())
    if(!(scale?/^\d{1,7}(?:\.\d{1,2})?$/:/^\d{1,7}$/).test(s))
      throw Error("راجع حقل «"+titles[k]+"» وأدخل صفرًا عند عدم وجود خسارة.")
    return Math.round(Number(s)*(scale?100:1))
  }
  const stations=number("stations"),cycle=number("cycle",true),shift=number("shift"),
    rest=number("rest"),affected=number("affected"),down=number("down"),
    waste=number("waste",true),target=number("target")
  const net=shift-rest
  if(!stations||!cycle||!target||shift>1440||net<=0||stations>100000)
    throw Error("راجع عدد المحطات والهدف وزمن الوحدة. يجب أن تتجاوز الوردية الاستراحة وألا تتخطى يومًا.")
  if(affected>stations||down>net||Boolean(affected)!==Boolean(down))
    throw Error("راجع عدد المحطات المتعطلة وزمن التعطل. عند غياب العطل أدخل صفرًا في الحقلين.")
  if(waste>10000)throw Error("الهدر يجب أن يكون بين ٠ و١٠٠٪.")
  // Complete units only. Compare exact hundredths-of-percent numerators, never rounded display values.
  const full=Math.floor(net*100/cycle),partial=Math.floor((net-down)*100/cycle)
  const normal=stations-affected, gross=normal*full+affected*partial
  const yieldRate=BigInt(10000-waste)
  const at=(added:number)=>BigInt(gross+added*full)*yieldRate
  const required=BigInt(target)*10000n, increment=BigInt(full)*yieldRate
  if(!increment)throw Error("لن يتحقق الهدف بإضافة محطات مماثلة. راجع زمن الوحدة أو نسبة الهدر.")
  const extra=at(0)>=required?0:Number((required-at(0)+increment-1n)/increment)
  if(at(extra)<required || (extra>0 && at(extra-1)>=required))throw Error("تعذر إثبات الحد الأدنى.")
  const amount=(n:number)=>Number(at(n))/10000
  return {normal,affected,full,partial,net,down,gross,extra,target,actual:amount(0),after:amount(extra),
    prior:extra?amount(extra-1):null, gap:Math.max(0,target-amount(0))}
}
