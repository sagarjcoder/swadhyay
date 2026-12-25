import { words, type Lang, type Lesson, type Stat } from "./api";
import { dateLocale } from "./languages";
import { checkStep, credit, type Evidence } from "./progress";

/** Looks up one English string in the given language. */
export type Translator = (en: string, hi: string, mix?: string) => string;
export const translator =
  (lang: Lang): Translator =>
  (en, hi, mix) =>
    words(lang, en, hi, mix);

/** Fills {name} slots after the lookup, so the locale files keep one key per sentence. */
export const fill = (text: string, values: Record<string, string | number>) =>
  text.replace(/\{(\w+)\}/g, (_, key) => String(values[key] ?? ""));

export const isDue = (stat: Stat) =>
  !!stat.due && Date.parse(stat.due) <= Date.now();

/** A short date, such as "25 Dec". */
export const day = (lang: Lang, stamp: string) =>
  new Date(stamp).toLocaleDateString(dateLocale(lang), {
    day: "numeric",
    month: "short",
  });

export type Mode = "guide" | "student" | "quick";

export const levelWord = (t: Translator, level: number | null) =>
  level === null
    ? t("Not checked", "जाँच बाकी")
    : level < 2
      ? t("Just starting", "शुरुआत", "Shuruaat")
      : level < 4
        ? t("Getting there", "आगे बढ़ रहे हैं", "Aage badh rahe hain")
        : level < 5
          ? t("Sticking", "याद है", "Yaad hai")
          : t("Can teach it", "सिखा सकते हैं", "Sikha sakte hain");

export const results = (t: Translator): Record<string, string> => ({
  pending: t("Checking in the background", "जाँच जारी है"),
  instruction: t("Preference or request", "पसंद या अनुरोध"),
  conversation: t("Conversation", "बातचीत"),
  answer: t("Response", "जवाब"),
  help: t("Help", "मदद"),
  background: t("Your starting point", "आपकी शुरुआत"),
  question: t("Clarification", "स्पष्टीकरण"),
  correct: t("Explained", "सही तर्क"),
  wrong: t("Needs review", "फिर अभ्यास"),
  partial: t("Partly there", "आंशिक"),
  prediction: t("Prediction", "अनुमान"),
  hint: t("Hint", "संकेत"),
  unclear: t("Ungraded", "अंक नहीं"),
  reveal: t("Answer shown", "उत्तर दिखाया"),
});

export const approaches = (t: Translator): Record<string, string> => ({
  auto: t("Adapt to me", "अपने आप"),
  example: t("Everyday examples", "रोज़मर्रा के उदाहरण"),
  contrast: t("Contrasting examples", "तुलना"),
  numbers: t("Technical examples", "तकनीकी उदाहरण"),
  formula: t("Formulas", "सूत्र"),
});

export const voiceStates = (t: Translator): Record<string, string> => ({
  connecting: t("Connecting", "जुड़ रहे हैं"),
  listening: t("Listening", "सुन रहे हैं"),
  speaking: t("Speaking", "बोल रहे हैं"),
  thinking: t("Thinking", "सोच रहे हैं"),
});

export const reasons = (t: Translator): Record<string, string> => ({
  start: t(
    "I’ll use what you tell me to choose examples. This first conversation doesn’t count toward a skill level.",
    "आपके अनुभव से उदाहरण चुनूँगा। इस बातचीत से आपका स्तर तय नहीं होगा।",
  ),
  placement: t(
    "This checks another part of the topic before we choose what to practice.",
    "अभ्यास से पहले विषय का दूसरा हिस्सा जाँचते हैं।",
  ),
  practice: t(
    "This skill needs more independent evidence. Try applying it in a different situation.",
    "इस कौशल के लिए और प्रमाण चाहिए। नई स्थिति में आज़माएँ।",
  ),
  gap: t(
    "Your last explanation left a gap. Let’s isolate one step.",
    "पिछले जवाब का एक हिस्सा दोबारा समझते हैं।",
  ),
  hint: t(
    "You received a clue. This attempt counts as practice.",
    "संकेत मिला है। यह प्रयास अभ्यास है।",
  ),
  reveal: t(
    "You saw the explanation. A different question checks what you can apply.",
    "जवाब देखने के बाद नया सवाल अभ्यास में मदद करेगा।",
  ),
  due: t(
    "It’s time to check what you remember without hints.",
    "अब बिना संकेत याद करके देखें।",
  ),
  focus: t("You chose this skill in your learning map.", "आपने यह कौशल चुना है।"),
  explain: t(
    "A prediction alone doesn’t show how you reached it.",
    "अनुमान के पीछे का तर्क बताइए।",
  ),
  clarify: t(
    "There wasn’t enough evidence to grade that turn.",
    "अंक देने के लिए पर्याप्त जानकारी नहीं थी।",
  ),
  simulation: t(
    "Practice only. This does not change your scores.",
    "केवल अभ्यास। अंक नहीं बदलेंगे।",
  ),
});

export function lessonStage(t: Translator, l: Lesson) {
  if (l.simulated) return t("Practice without grading", "बिना अंक अभ्यास");
  if (l.phase === "welcome") return "";
  const stage = l.placing
    ? `${t("Starting check", "शुरुआती जाँच")} · ${checkStep(l)}/${l.order.length}`
    : l.reason === "due"
      ? t("Review", "समीक्षा")
      : "";
  return [stage, l.support && t("Assisted", "मदद मिली")]
    .filter(Boolean)
    .join(" · ");
}

export function evidenceText(t: Translator, row: Evidence) {
  const status = credit(row);
  if (status === "independent")
    return t(" · Explained independently", " · खुद समझाया").replace(
      /^\s*·\s*/,
      "",
    );
  const result = results(t)[status === "pending" ? "pending" : row.result];
  const detail = row.help
    ? t("Assisted", "मदद मिली")
    : status === "practice"
      ? t("Practice", "अभ्यास")
      : status !== "pending" && row.result !== "unclear"
        ? t("Unaided", "बिना मदद")
        : "";
  return [result, detail].filter(Boolean).join(" · ");
}

export const reviewAt = (lang: Lang, stamp: string) =>
  new Date(stamp).toLocaleString(dateLocale(lang), {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
