import assert from "node:assert/strict"
import {suggest, solve} from "../src/simulation/capacity.ts"
const q="يعمل المصنع لمدة 8 ساعات يوميًا، لكن العمال يحصلون على استراحة لمدة 45 دقيقة، وهناك نسبة هدر في الإنتاج تبلغ 7%، كما أن محطتين من محطات التعبئة تتعطلان لمدة ساعتين أثناء وقت العمل الفعلي. المطلوب إنتاج 2200 عبوة صالحة للبيع يوميًا. هل يستطيع المصنع تحقيق الهدف؟ وإذا لم يستطع، فما أقل عدد من العمال الإضافيين المطلوبين لتحقيق الهدف، بافتراض توفير محطة مستقلة لكل عامل إضافي؟ وضح حساباتك وافتراضاتك."
const excerpts=["تجربة افتراضية. عدد العمال في وردية التعبئة 15 عاملًا. يعمل كل عامل في محطة مستقلة.","تجربة افتراضية. زمن التعبئة لكل عبوة في المحطة الواحدة 3 دقائق. تعمل المحطات بالتوازي دون توقف مع توفر المواد."]
const {values}=suggest(q,excerpts)
assert.deepEqual(values,{stations:"15",cycle:"3",shift:"480",rest:"45",waste:"7",target:"2200",affected:"2",down:"120"})
const run=patch=>solve({...values,...patch})
assert.deepEqual(run({}),{normal:13,affected:2,full:145,partial:105,net:435,down:120,gross:2095,extra:2,target:2200,actual:1948.35,after:2218.05,prior:2083.2,gap:2200-1948.35})
assert.equal(run({rest:"0",affected:"0",down:"0",waste:"0"}).actual,2400)
assert.equal(run({stations:"١٥",target:"1948"}).extra,0)
assert.equal(run({target:"1949"}).extra,1)
assert.equal(run({affected:"15"}).gross,1575)
assert.equal(run({cycle:"3.5"}).gross,13*124+2*90)
assert.equal(suggest(q,[...excerpts,"20 عاملا."]).values.stations,"")
assert.equal(suggest("",[]).values.down,"")
for(const bad of [{down:""},{affected:"16"},{down:"436"},{waste:"100"},{shift:"45"},{cycle:"0"},{waste:"-1"}])assert.throws(()=>run(bad))
for(let n=1;n<=15;n++)for(let a=0;a<=n;a++){
  const r=run({stations:String(n),affected:String(a),down:a?"120":"0",waste:"7.25"})
  let k=0
  while(((n-a+k)*145+a*105)*9275<22000000)k++
  assert.equal(r.extra,k)
}
console.log("Capacity checks passed")
assert.equal(suggest("تتعطل 3 محطات لمدة 90 دقيقة",excerpts).values.down,"90")
