import type { TrialQuestion } from "./directions";
import cups from "./hfe-images/coffee-cups.jpg";
import sundaes from "./hfe-images/ice-cream.jpg";
import sign from "./hfe-images/neon-sign.webp";

// Google DeepMind, HFE public split, CC BY 4.0. Original images; Arabic prompts.
export const visualQuestions: TrialQuestion[] = [
  { id: "cca1dffec9bdde2d", title: "أكواب القهوة", image: cups, format: "number",
    prompt: "كم كوب قهوة في مقدمة الصورة لا يتصاعد منه بخار؟ أجب بالعدد فقط.", reference: "4" },
  { id: "1de0ffd868b95310", title: "كؤوس الآيس كريم", image: sundaes, format: "number",
    prompt: "كم كأس آيس كريم لا توجد فوقه حبّة كرز؟ أجب بالعدد فقط.", reference: "3" },
  { id: "f35d8beae7fb3875", title: "حروف اللافتة", image: sign, format: "colors",
    prompt: "اقرأ كلمات لافتة النيون بالترتيب. اكتب لون الحرف الثالث من كل كلمة بالإنجليزية، وافصل الألوان بفاصلة منقوطة.",
    reference: "green; yellow; white; blue; blue" },
];
