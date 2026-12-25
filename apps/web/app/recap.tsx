import { ChevronDown } from "lucide-react";
import type { ReactNode } from "react";
import type { Lesson } from "./api";
import { fill, isDue, levelWord, reviewAt, translator } from "./labels";
import { explained, hasPendingGrades } from "./progress";
import { Spark } from "./spark";
import { Cites } from "./viewer";

/** Shown in place of the thread after a lesson ends. The conversation stays readable below. */
export function Recap({
  l,
  busy,
  resume,
  home,
  children,
}: {
  l: Lesson;
  busy: boolean;
  resume: () => void;
  home: () => void;
  children: ReactNode;
}) {
  const t = translator(l.language);
  const waiting = hasPendingGrades(l);
  const own = l.order.filter((k) => explained(l.stats[k]));
  const due = l.order.some((k) => isDue(l.stats[k]));
  return (
    <div className="recap">
      <Spark levels={l.order.map((k) => l.stats[k].level)} size={156} />
      <h1>
        {waiting
          ? t("Checking your explanation…", "आपका उत्तर जाँचा जा रहा है…")
          : l.notice ||
            (own.length
              ? fill(
                  t(
                    "You explained {n} of {total} ideas on your own",
                    "आपने {total} में से {n} बातें खुद समझाईं",
                    "Aapne {total} mein se {n} ideas khud samjhaye",
                  ),
                  { n: own.length, total: l.order.length },
                )
              : t("Here’s where you left off.", "आप यहाँ तक पहुँचे।"))}
      </h1>
      <ul className="found">
        {l.order.map((k) => {
          const s = l.stats[k];
          return (
            <li key={k}>
              <span>
                <b>{l.titles[k]}</b>
                <small>
                  {levelWord(t, s.level)}
                  {own.includes(k) &&
                    t(" · Explained independently", " · खुद समझाया")}
                  {s.needs_help && t(" · More practice", " · फिर अभ्यास")}
                </small>
                <Cites list={[l.skill_sources?.[k]]} />
              </span>
              {s.due && (
                <small>
                  {isDue(s)
                    ? t("Review due", "दोहराने का समय")
                    : t("Review", "समीक्षा")}
                  <br />
                  <time dateTime={s.due}>{reviewAt(l.language, s.due)}</time>
                </small>
              )}
            </li>
          );
        })}
      </ul>
      {!waiting && !l.notice && !due && (
        <section className="block">
          <h3>{t("Next", "अगला")}</h3>
          <p className="say">{l.question.split(/\n{2,}/).at(-1)}</p>
        </section>
      )}
      <button className="btn wide" disabled={busy} onClick={resume}>
        {due
          ? t("Review due", "दोहराने का समय")
          : t("Resume lesson", "पाठ जारी रखें")}
      </button>
      <button className="text" disabled={busy} onClick={home}>
        {t("All lessons", "सभी पाठ")}
      </button>
      {!!l.turns.length && (
        <details className="block">
          <summary>
            {t("Conversation", "बातचीत")}
            <ChevronDown size={20} />
          </summary>
          {children}
        </details>
      )}
    </div>
  );
}
