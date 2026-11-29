// Arabic adaptations of Google DeepMind's public HFE family 308, CC BY 4.0.
export const directionsSource = "https://www.kaggle.com/datasets/deepmind/hfe-public"

export interface TrialQuestion {
  id: string
  title: string
  prompt: string
  image?: string
  format?: "number" | "colors"
  reference: string
}

export const directionQuestions: TrialQuestion[] = [
  {
    id: "9b19d78d37b2cb55",
    title: "دوّارة الرياح",
    prompt: "أشارت دوّارة رياح بالترتيب إلى الشمال، ثم الشرق، ثم الجنوب، ثم الغرب، ثم الشمال، ثم الغرب، ثم الجنوب. عند كل انتقال ربع دورة مع عقارب الساعة اكتب C، وعند كل انتقال ربع دورة عكسها اكتب A. تجاهل أي انتقال آخر. أعطِ سلسلة الحروف وحدها بلا فواصل.",
    reference: "CCCCAA",
  },
  {
    id: "49a4c0d17ec01447",
    title: "قرص الخزنة",
    prompt: "بدأ مؤشر قرص خزنة عند الساعة ١٢، ثم انتقل بالترتيب إلى الساعة ٣، ثم ١٢، ثم ٣، ثم ٥، ثم ٦، ثم ٩. سجّل C لكل انتقال مقداره ثلاث ساعات مع عقارب الساعة، وA لكل انتقال مقداره ثلاث ساعات عكسها. تجاهل أي انتقال آخر. أجب بسلسلة الحروف وحدها بلا فواصل.",
    reference: "CACC",
  },
  {
    id: "5aeaa87d1344a498",
    title: "أزرار الاتجاهات",
    prompt: "ضغط لاعب أولًا زر اليمين، ثم أعلى، ثم يمين، ثم أعلى، ثم يسار، ثم أعلى، ثم يمين، ثم يمين، ثم أسفل، ثم يسار، ثم أعلى، ثم أعلى، ثم يسار، ثم أسفل. قارن كل ضغطة بسابقتها. اكتب C إذا دار الاتجاه ٩٠ درجة مع عقارب الساعة، وA إذا دار ٩٠ درجة عكسها، وT إذا تكرر الاتجاه. أعطِ الرموز فقط وافصل بينها بفواصل.",
    reference: "A,C,A,A,C,C,T,C,C,C,T,A,A",
  },
  {
    id: "9f5f13a715af1bc6",
    title: "المكنسة الروبوتية",
    prompt: "كانت اتجاهات مكنسة روبوتية بالدرجات على التوالي ٠، ٩٠، ١٨٠، ٢٧٠، ٠، ٢٧٠، ١٨٠، ٠، ٩٠، ٢٧٠، ١٨٠، ٠، ٩٠. اكتب C لكل دوران ٩٠ درجة مع عقارب الساعة، وA لكل دوران ٩٠ درجة عكسها، والرقم 6 لكل دوران ١٨٠ درجة. أعطِ الرموز فقط وافصل بينها بفواصل.",
    reference: "C,C,C,C,A,A,6,C,6,A,6,C",
  },
]

export function matchesDirectionAnswer(answer: string, question: TrialQuestion) {
  if (question.format === "number") {
    const digits = answer.trim().replace(/[٠-٩۰-۹]/g, (d) => String(d.charCodeAt(0) % 16))
    return digits === question.reference
  }
  if (question.format === "colors") {
    return answer.trim().toLowerCase().split(/[;؛]/).map((c) => c.trim()).join("; ") === question.reference
  }
  const normalized = answer.trim().replace(/[٦۶]/g, "6").replace(/\s*[,،]\s*/g, ",")
  return normalized === question.reference
}
