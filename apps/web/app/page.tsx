"use client";

import { useState } from "react";
import { getQuestion } from "./actions";
import { Collision } from "./illustration";

const copy = {
  en: {
    topic: "Physics · Newton’s third law",
    question: "A truck and a bicycle collide. Which one feels a greater force?",
    choices: { bike: "The bicycle", truck: "The truck", equal: "Both feel the same force" },
    prompt: "Choose your prediction",
    next: "Explain your reasoning out loud",
    reset: "Try another prediction",
    loading: "Getting your next question…",
    error: "Couldn’t load the question. Please try again.",
  },
  hi: {
    topic: "भौतिकी · न्यूटन का तीसरा नियम",
    question: "एक ट्रक और साइकिल की टक्कर होती है। किस पर ज़्यादा बल लगता है?",
    choices: { bike: "साइकिल पर", truck: "ट्रक पर", equal: "दोनों पर बराबर बल लगता है" },
    prompt: "अपना अनुमान चुनें",
    next: "अपनी सोच बोलकर समझाएँ",
    reset: "दूसरा जवाब आज़माएँ",
    loading: "अगला सवाल आ रहा है…",
    error: "सवाल लोड नहीं हुआ। कृपया फिर कोशिश करें।",
  },
};

export default function Home() {
  const [language, setLanguage] = useState<keyof typeof copy>("en");
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const text = copy[language];

  function reset() {
    setQuestion("");
    setFailed(false);
  }

  async function predict(answer: string) {
    setFailed(false);
    setLoading(true);
    try {
      setQuestion(await getQuestion(language, answer));
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div lang={language} className="mx-auto max-w-5xl px-5 sm:px-10">
      <header className="flex items-center justify-between border-b border-black/10 py-5">
        <div className="flex items-center gap-2 font-serif text-2xl font-bold tracking-tight">
          <svg width="28" height="28" viewBox="0 0 28 28" fill="#d75424" aria-hidden="true">
            <path d="M1 4Q9 4 13 9V26Q9 21 1 21ZM27 4Q19 4 15 9V26Q19 21 27 21Z" />
            <circle cx="14" cy="3" r="3" />
          </svg>
          Swadhyay
        </div>
        <div className="flex rounded-full border border-black/15 p-1 text-sm">
          {(["en", "hi"] as const).map((code) => (
            <button key={code} lang={code} disabled={loading} aria-pressed={code === language}
              className="rounded-full px-3 py-2 aria-pressed:bg-[#203848] aria-pressed:text-white"
              onClick={() => { if (code !== language) { reset(); setLanguage(code); } }}>
              {code === "en" ? "English" : "हिन्दी"}
            </button>
          ))}
        </div>
      </header>

      <main className="mx-auto flex max-w-xl flex-col items-center gap-6 py-9 text-center sm:py-14">
        <p className="text-sm font-semibold tracking-wide text-[#ae441b]">{text.topic}</p>
        <div aria-live="polite">
          <h1 className="font-serif text-[1.8rem] leading-tight tracking-tight sm:text-[2.5rem]">
            {question || text.question}
          </h1>
        </div>
        <Collision />
        <div className="w-full max-w-md space-y-3">
          <p role="status" className="pb-1 text-sm text-slate-600">
            {loading ? text.loading : question ? text.next : text.prompt}
          </p>
          {question ? (
            <button onClick={reset} className="rounded-full bg-[#203848] px-6 py-3 text-white">
              {text.reset}
            </button>
          ) : Object.entries(text.choices).map(([id, label], i) => (
            <button key={id} disabled={loading} onClick={() => predict(id)}
              className="flex w-full items-center gap-4 rounded-2xl border border-black/15 bg-white px-4 py-3 text-left font-medium transition-colors hover:border-[#db5c24] hover:bg-orange-50">
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-[#f3f0e9] text-sm">
                {String.fromCharCode(65 + i)}
              </span>
              {label}
            </button>
          ))}
          {failed && <p role="alert" className="text-red-800">{text.error}</p>}
        </div>
      </main>
    </div>
  );
}
