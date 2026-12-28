import { Evolution } from "./insights";
import { useRef, useState } from "react";
import {
  ArrowLeft,
  Check,
  ChevronDown,
  CircleHelp,
  Lightbulb,
  Pencil,
  RotateCcw,
  SkipForward,
  X,
} from "lucide-react";
import type { Lesson } from "./api";
import {
  checkStep,
  credit,
  dueSkill,
  isAttempt,
  latestEvidence,
  reviewTotals,
} from "./progress";
import { Confirm, Grab, htmlLang, useTrap } from "./frame";
import {
  approaches,
  evidenceText,
  isDue,
  levelWord,
  reasons,
  reviewAt,
  translator,
  type Translator,
} from "./labels";
import { Spark } from "./spark";
import { Cites } from "./viewer";
import type { useVoice } from "./voice";

const helped = (t: Translator, help: string) =>
  help ? t("Assisted", "मदद मिली") : t("Unaided", "बिना मदद");

/** The mark and the words of one idea during the starting check. */
function step(t: Translator, l: Lesson, k: string, i: number) {
  const row = l.placement.find((p) => p.skill === k);
  if (l.skipped?.includes(k))
    return {
      look: "skip",
      mark: <SkipForward size={15} />,
      words: t("Skipped", "छोड़ा गया", "Skip kiya"),
    };
  if (!row) {
    // The welcome is not a step.
    const here = l.phase !== "welcome" && l.skill === k;
    return {
      look: here ? "here" : "",
      mark: i + 1,
      words: here && l.support ? helped(t, l.support) : levelWord(t, null),
      here,
    };
  }
  const attempt = row.id && l.turns.find((turn) => turn.id === row.id);
  const words = evidenceText(t, attempt || row);
  if (row.result === "pending") return { look: "wait", mark: i + 1, words };
  if (attempt && credit(attempt) === "practice")
    return { look: "mid", mark: <RotateCcw size={16} />, words };
  if (row.result === "correct")
    return row.help
      ? { look: "help", mark: <Lightbulb size={16} />, words }
      : { look: "ok", mark: <Check size={16} />, words };
  return row.result === "unclear"
    ? { look: "", mark: <CircleHelp size={16} />, words }
    : { look: "mid", mark: <RotateCcw size={16} />, words };
}

/** One idea. During the starting check, the ideas are its numbered steps. */
function SkillRow({
  l,
  k,
  i,
  busy,
  choose,
  date,
}: {
  l: Lesson;
  k: string;
  i: number;
  busy: boolean;
  choose: () => void;
  date: (stamp: string) => string;
}) {
  const t = translator(l.language);
  const s = l.stats[k];
  const level = s.level ?? 0;
  const now = l.placing ? step(t, l, k, i) : null;
  return (
    <li>
      <button
        className="skill"
        disabled={busy || l.simulated}
        aria-current={now ? !!now.here : l.skill === k}
        onClick={choose}
      >
        {now && (
          <span className={"mark " + now.look} aria-hidden="true">
            {now.mark}
          </span>
        )}
        <b>{l.titles[k]}</b>
        <span
          className={"ticks" + (level > 3 ? " lasting" : "")}
          aria-hidden="true"
        >
          {[1, 2, 3, 4, 5].map((j) => (
            <i key={j} className={j <= level ? "on" : ""} />
          ))}
        </span>
        {now ? (
          <small>{now.words}</small>
        ) : (
          <>
            <small>{levelWord(t, s.level)}</small>
            <small>
              {s.due &&
                (isDue(s)
                  ? t("Review due", "दोहराने का समय")
                  : t("Review", "समीक्षा") + " · " + date(s.due))}
            </small>
          </>
        )}
      </button>
      {l.skill_sources?.[k] && (
        <div className="skill-src">
          <Cites list={[l.skill_sources[k]]} quote />
        </div>
      )}
    </li>
  );
}

/** The answers in the visible turns, newest first. The response is not a full history, so there is no total. */
function RecentAnswers({
  l,
  find,
  date,
}: {
  l: Lesson;
  find: (turn: string) => void;
  date: (stamp: string) => string;
}) {
  const t = translator(l.language);
  const answers = l.turns.filter(isAttempt).reverse();
  if (!answers.length) return null;
  return (
    <details className="block answers">
      <summary>
        {t("Recent answers", "हाल के जवाब", "Haal ke jawab")}
        <ChevronDown size={20} />
      </summary>
      <p className="small soft">
        {t(
          "“Explained independently” means a new question, answered without help.",
          "“खुद समझाया” यानी नए सवाल का जवाब, बिना मदद के।",
          "“Explained independently” yaani naye sawaal ka jawab, bina help ke.",
        )}
      </p>
      <ol>
        {answers.map((turn) => (
          <li key={turn.id}>
            <button className="answer" onClick={() => find(turn.id)}>
              <q lang={turn.language && htmlLang(turn.language)}>
                {turn.question.split(/\n{2,}/).at(-1)}
              </q>
              <small
                className={
                  "verdict" + (credit(turn) === "independent" ? " ok" : "")
                }
              >
                {credit(turn) === "independent" && <Check size={17} />}
                {evidenceText(t, turn)}
              </small>
              <small>
                {turn.review_due && t("Review", "समीक्षा") + " · "}
                {l.titles[turn.skill]} · {date(turn.at)}
              </small>
            </button>
          </li>
        ))}
      </ol>
    </details>
  );
}

/** A bottom sheet on phones, a side sheet on tablets, and a fixed column from 1024px. */
export function LearningMap({
  l,
  busy,
  checking,
  open,
  covered,
  close,
  find,
  act,
  date,
  voice,
}: {
  l: Lesson;
  busy: boolean;
  checking: boolean;
  open: boolean;
  /** A page of the source lies over the map. */
  covered: boolean;
  close: () => void;
  /** Shows a turn in the conversation. */
  find: (turn: string) => void;
  act: (action: string, data?: Record<string, unknown>) => Promise<void>;
  date: (stamp: string) => string;
  voice: Pick<ReturnType<typeof useVoice>, "latency" | "interruption">;
}) {
  const t = translator(l.language);
  const box = useRef<HTMLElement>(null);
  const [asking, setAsking] = useState(false);
  useTrap(open, box, close);
  const total = l.order.length;
  const metrics = reviewTotals(l.stats);
  const evidence = latestEvidence(l, l.skill);
  const styles = approaches(t);
  const current = l.stats[l.skill];
  const unaided = l.placement.filter(
    (p) => p.result === "correct" && !p.help,
  ).length;
  const due = dueSkill(l);
  const decoration = [l.decoration?.prefix, l.decoration?.suffix].some(Boolean)
    ? [l.decoration?.prefix, "…", l.decoration?.suffix]
        .filter(Boolean)
        .join(" ")
    : "";
  // The check comes before the topics explored, as in the header of the lesson.
  const [head, hint] = l.simulated
    ? [t("Practice without grading", "बिना अंक अभ्यास"), reasons(t).simulation]
    : l.placing
      ? [
          l.phase === "welcome"
            ? t("Let’s get started", "शुरुआत करें")
            : `${t("Starting check", "शुरुआती जाँच")} · ${checkStep(l)}/${total}`,
          t(
            "Choosing an idea ends the starting check.",
            "कोई विषय चुनने पर शुरुआती जाँच समाप्त हो जाएगी।",
            "Koi idea chunne par starting check wahin khatam ho jayega.",
          ),
        ]
      : [
          checking
            ? t("Checking your explanation…", "आपका उत्तर जाँचा जा रहा है…")
            : l.agent
              ? `${t("Topics explored", "देखे गए विषय")} · ${l.explored ?? 0}/${total}`
              : l.placement.length
                ? `${t("Initial result", "शुरुआती अंक")} · ${unaided}/${l.placement.length} ${t("unaided", "बिना मदद")}`
                : t("Practice", "अभ्यास"),
          t(
            "Tap an idea to work on it next.",
            "जिस पर काम करना हो, उसे चुनें।",
            "Jis par kaam karna ho, use chunein.",
          ),
        ];
  return (
    <aside
      ref={box}
      className={"map" + (open ? " open" : "")}
      aria-label={t("Learning map", "सीखने का नक्शा")}
      role={open ? "dialog" : undefined}
      aria-modal={open || undefined}
      inert={covered}
    >
      <Grab close={close} />
      <div className="map-top">
        <h2>{t("Learning map", "सीखने का नक्शा")}</h2>
        <button
          className="icon"
          onClick={close}
          aria-label={t("Close", "बंद करें")}
        >
          <X size={20} />
        </button>
      </div>
      <div className="map-body">
        <div className="map-hero">
          <Spark
            levels={l.order.map((k) => l.stats[k].level)}
            size={92}
            busy={checking}
          />
          <div>
            <b>{head}</b>
            <span className="soft small">{hint}</span>
          </div>
        </div>
        {due &&
          !l.simulated &&
          !l.ended &&
          !l.placing &&
          l.reason !== "due" &&
          (l.ai || !l.material) && (
            <button
              className="text brand"
              disabled={busy || checking}
              onClick={() => void act("resume")}
            >
              <RotateCcw size={16} />
              <span>
                {t("Review due", "दोहराने का समय")} · {l.titles[due]}
              </span>
            </button>
          )}
        <ol className={"steps" + (l.placing ? " check" : "")}>
          {l.order.map((k, i) => (
            <SkillRow
              key={k}
              {...{ l, k, i, busy, date }}
              choose={() => void act("focus", { skill: k })}
            />
          ))}
        </ol>
        <section className="block">
          <h3>{l.titles[l.skill]}</h3>
          <p className="soft small">
            {evidence
              ? [
                  t("Latest evidence", "पिछला प्रमाण"),
                  date(evidence.at),
                  evidenceText(t, evidence),
                ].join(" · ")
              : t("No graded explanation yet", "अभी जाँच बाकी है")}
          </p>
          {current.due && (
            <p className="soft small">
              {isDue(current)
                ? t("Review due", "दोहराने का समय")
                : t("Next review", "अगली समीक्षा")}{" "}
              ·{" "}
              <time dateTime={current.due}>
                {reviewAt(l.language, current.due)}
              </time>
            </p>
          )}
          {current.preferred && (
            <p className="soft small">
              {t("Worked again after a delay", "बाद में भी काम आया")} ·{" "}
              {styles[current.preferred]}
            </p>
          )}
          <p className="soft small">
            {l.simulated
              ? reasons(t).simulation
              : reasons(t)[l.support] || l.purpose || reasons(t)[l.reason]}
          </p>
        </section>
        <Evolution
          key={l.id + "/" + l.skill}
          l={l}
          busy={busy}
          dismiss={(idea_id) => void act("dismiss_idea", { idea_id })}
        />
        <RecentAnswers l={l} find={find} date={date} />
        <details className="block">
          <summary>
            {t("Lesson settings", "पाठ की सेटिंग", "Lesson ki settings")}
            <ChevronDown size={20} />
          </summary>
          <label className="field">
            {t("Example style", "उदाहरण शैली")}
            <select
              value={l.approach || "auto"}
              disabled={busy}
              onChange={(e) =>
                void act("settings", { approach: e.target.value })
              }
            >
              {Object.entries(styles).map(([key, name]) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            {t("Difficulty", "कठिनाई")}
            <select
              value={l.level}
              disabled={busy}
              onChange={(e) => void act("settings", { level: e.target.value })}
            >
              <option value="starter">{t("Everyday", "सरल")}</option>
              <option value="regular">{t("Standard", "सामान्य")}</option>
              <option value="advanced">{t("Advanced", "उन्नत")}</option>
            </select>
          </label>
          {current.preferred && (
            <div className="kept">
              <p className="small soft">
                {t("Approach", "तरीका")}: {styles[current.preferred]}
              </p>
              <button
                className="text brand"
                disabled={busy}
                onClick={() => void act("forget")}
              >
                {t("Forget saved approach", "तरीका भूलें")}
              </button>
            </div>
          )}
          {(!!l.preferences?.length || decoration) && (
            <div className="kept">
              <p className="small">
                <b>{t("Saved preferences", "सहेजी गई पसंद")}</b>
              </p>
              {l.preferences?.map((x) => (
                <p key={x} className="small soft">
                  {x}
                </p>
              ))}
              {decoration && <p className="small soft">{decoration}</p>}
              <button
                className="text brand"
                disabled={busy}
                onClick={() => void act("clear_preferences")}
              >
                {t("Clear saved preferences", "सहेजी गई पसंद हटाएँ")}
              </button>
            </div>
          )}
          {(voice.latency || voice.interruption) && (
            <div className="kept small soft">
              <p>
                <b>{t("Voice timing", "आवाज़ का समय")}</b>
              </p>
              {voice.latency && (
                <p>
                  {t("Replies", "जवाब")} ({voice.latency.count}) ·{" "}
                  {t("Median", "मध्यिका")} {voice.latency.median} ms · p95{" "}
                  {voice.latency.p95} ms
                </p>
              )}
              {voice.interruption && (
                <p>
                  {t("Interruptions", "बीच में रोकना")} (
                  {voice.interruption.count}) · p95 {voice.interruption.p95} ms
                </p>
              )}
              <p>
                {t(
                  "Estimates from speech activity and playback in this tab. No audio is kept.",
                  "इस टैब में बोलने और आवाज़ चलने के समय का अनुमान। ऑडियो सहेजा नहीं जाता।",
                )}
              </p>
            </div>
          )}
          <div className="rows">
            {l.simulated ? (
              <button disabled={busy} onClick={() => void act("finish_review")}>
                <ArrowLeft size={20} />
                {t("Return to lesson", "पाठ में लौटें")}
              </button>
            ) : (
              <button
                disabled={busy}
                onClick={() => void act("review", { skill: l.skill })}
              >
                <Pencil size={20} />
                {t("Practice without grading", "बिना अंक अभ्यास")}
              </button>
            )}
            <button
              className="risk"
              disabled={busy}
              onClick={() => setAsking(true)}
            >
              <RotateCcw size={20} />
              {t("Reset", "रीसेट")}
            </button>
          </div>
        </details>
        <details className="block">
          <summary>
            {t(
              "How levels work",
              "स्तर कैसे काम करते हैं",
              "Levels kaise kaam karte hain",
            )}
            <ChevronDown size={20} />
          </summary>
          <p className="small soft">
            {t(
              "Levels 1–3 are provisional. Level 4 needs independent recall after a delay.",
              "स्तर 1–3 अनुमान हैं। स्तर 4 के लिए बाद में बिना संकेत जवाब चाहिए।",
            )}{" "}
            {t(
              "At level 4, the petal turns orange. Level 5 needs you to teach the idea and handle a new case.",
              "स्तर 4 पर पंखुड़ी नारंगी हो जाती है। स्तर 5 के लिए आपको वह बात सिखानी होगी और एक नई स्थिति सुलझानी होगी।",
              "Level 4 par petal orange ho jaati hai. Level 5 ke liye aapko idea sikhana hoga aur ek nayi situation suljhani hogi.",
            )}
          </p>
          {!!metrics.due && (
            <p className="small soft">
              {t("Retained in 24h", "24 घंटे में याद")} {metrics.retained}/
              {metrics.due} · {t("Participation", "भागीदारी")}{" "}
              {metrics.attempts}/{metrics.due} · {t("Accuracy", "सटीकता")}{" "}
              {metrics.attempts
                ? metrics.correct + "/" + metrics.attempts
                : "—"}
            </p>
          )}
        </details>
      </div>
      {asking && (
        <Confirm
          lang={l.language}
          title={l.title}
          body={t(
            "Reset this topic and all its progress?",
            "इस विषय की प्रगति हटाएँ?",
          )}
          yes={t("Reset", "रीसेट")}
          run={() => void act("reset")}
          close={() => setAsking(false)}
        />
      )}
    </aside>
  );
}
