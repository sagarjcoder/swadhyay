import bnLabels from "./locales/bn.json";
import guLabels from "./locales/gu.json";
import knLabels from "./locales/kn.json";
import mlLabels from "./locales/ml.json";
import mrLabels from "./locales/mr.json";
import orLabels from "./locales/or.json";
import paLabels from "./locales/pa.json";
import taLabels from "./locales/ta.json";
import teLabels from "./locales/te.json";
import asLabels from "./locales/as.json";

export const languages = {
  en: "English",
  hi: "हिन्दी",
  mix: "Hinglish",
  bn: "বাংলা",
  gu: "ગુજરાતી",
  kn: "ಕನ್ನಡ",
  ml: "മലയാളം",
  mr: "मराठी",
  or: "ଓଡ଼ିଆ",
  pa: "ਪੰਜਾਬੀ",
  ta: "தமிழ்",
  te: "తెలుగు",
  as: "অসমীয়া",
} as const;
export type Lang = keyof typeof languages;
export const languageCodes = Object.keys(languages) as Lang[];
export const hasVoice = (code: Lang) => code !== "as";
export const spokenLanguages = languageCodes.filter(hasVoice);
export const dateLocale = (code: Lang) =>
  code === "mix" ? "hi-Latn-IN" : code + "-IN";
const localized: Partial<Record<Lang, Record<string, string>>> = {
  bn: bnLabels,
  gu: guLabels,
  kn: knLabels,
  ml: mlLabels,
  mr: mrLabels,
  or: orLabels,
  pa: paLabels,
  ta: taLabels,
  te: teLabels,
  as: asLabels,
};
export function words(code: Lang, en: string, hi: string, mix?: string) {
  if (code === "hi") return hi;
  if (code === "mix") return mix ?? en;
  return localized[code]?.[en] ?? en;
}
