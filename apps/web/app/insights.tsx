import { useEffect, useState } from "react";
import { ChevronDown, Gauge, RefreshCw } from "lucide-react";
import { api, type Lesson, type Rating, type Outcomes } from "./api";
import {
  approaches,
  day,
  results,
  translator,
  type Translator,
} from "./labels";

function levels(t: Translator) {
  return {
    low: t("Guessing", "अंदाज़ा", "Guess"),
    medium: t("Somewhat sure", "थोड़ा भरोसा", "Thoda sure"),
    high: t("Very sure", "पूरा भरोसा", "Bilkul sure"),
  };
}

export function Confidence({
  t,
  value,
  change,
  disabled,
}: {
  t: Translator;
  value?: Rating;
  change: (rating?: Rating) => void;
  disabled: boolean;
}) {
  return (
    <label className={"certainty" + (value ? " chosen" : "")}>
      <Gauge size={16} aria-hidden />
      <select
        aria-label={t("How sure are you? Optional", "कितना भरोसा है? वैकल्पिक")}
        disabled={disabled}
        value={value ?? ""}
        onChange={(e) =>
          change((e.target.value || undefined) as Rating | undefined)
        }
      >
        <option value="">
          {t("How sure?", "कितना भरोसा?", "Kitna sure?")}
        </option>
        {Object.entries(levels(t)).map(([k, label]) => (
          <option key={k} value={k}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}

function moves(t: Translator): Record<string, string> {
  return {
    predict: t("Predict a change", "बदलाव का अनुमान"),
    reverse: t("Test the reverse", "उलटा तर्क जाँचें"),
    boundary: t("Test a limit", "सीमा जाँचें"),
    analogy: t("Try an analogy", "मिसाल दें"),
    justify: t("Explain why", "कारण बताएँ"),
    contrast: t("Compare two cases", "दो मामलों की तुलना"),
    assumption: t("Check an assumption", "मान्यता की जाँच"),
  };
}

export function Basis({ l }: { l: Lesson }) {
  const b = l.insights?.basis;
  if (!b || l.simulated) return null;
  const earlier = l.insights?.ideas.find((i) => i.id === b.idea_id);
  const t = translator(l.language);
  return (
    <div className="question-basis">
      <strong>
        {moves(t)[b.move]}{" "}
        {b.version && " · " + t("Tactic", "तरीका") + " #" + b.version}
      </strong>
      {b.reviews > 0 && (
        <p>
          {t(
            "Later reviews passed without help after this type of question",
            "इस तरह के सवाल के बाद बिना मदद सही जवाब",
          )}{" "}
          · {b.retained}/{b.reviews}
        </p>
      )}
      {earlier && (
        <p>
          {t("An earlier idea to test", "पहले का एक विचार जाँचें")} · “
          {earlier.claim}”
        </p>
      )}
      {b.rating && b.outcome && (
        <p>
          {t("Previous rated answer", "उस समय का पिछला जवाब")} ·{" "}
          {levels(t)[b.rating]} · {results(t)[b.outcome]}
        </p>
      )}
    </div>
  );
}

type Version = {
  id: number;
  created: string;
  status: string;
  attempt: number;
  reason: string | null;
  tactic: { probe: string; follow_up: string } | null;
  report: { passed?: boolean } | null;
};

function Versions({ l }: { l: Lesson }) {
  const [versions, set] = useState<Version[] | "failed" | null>(null);
  const [epoch, reload] = useState(0);
  const t = translator(l.language);
  useEffect(() => {
    let current = true;
    set(null);
    api<Version[]>(
      "courses/" + l.id + "/teaching?skill=" + encodeURIComponent(l.skill),
    )
      .then((rows) => {
        if (current) set(rows);
      })
      .catch(() => {
        if (current) set("failed");
      });
    return () => {
      current = false;
    };
  }, [l.id, l.skill, epoch, l.revision]);
  const states: Record<string, string> = {
    active: t("Active", "सक्रिय"),
    testing: t("Testing", "जाँच जारी है"),
    retrying: t("Retry scheduled", "फिर जाँच होगी"),
    rejected: t("Rejected", "अस्वीकृत"),
    rolled_back: t("Rolled back", "वापस लिया"),
    superseded: t("Replaced", "बदला गया"),
  };
  const names = moves(t);
  const reviews = l.insights?.versions ?? {};
  return (
    <section>
      <div className="evolution-title">
        <h3>{t("Teaching history", "शिक्षण का इतिहास")}</h3>
        <button
          className="icon"
          disabled={versions === null}
          aria-label={t("Refresh history", "इतिहास फिर लोड करें")}
          onClick={() => reload((i) => i + 1)}
        >
          <RefreshCw size={15} />
        </button>
      </div>
      {versions === null ? (
        <p role="status">{t("Loading…", "लोड हो रहा है…")}</p>
      ) : versions === "failed" ? (
        <p role="alert">
          {t("History unavailable. Try refreshing.", "इतिहास अभी उपलब्ध नहीं है।")}
        </p>
      ) : !versions.length ? (
        <p className="soft">
          {t(
            "No teaching experiments for this skill yet.",
            "इस कौशल पर अभी प्रयोग नहीं हुए हैं।",
          )}
        </p>
      ) : (
        <ol>
          {versions.map((v) => (
            <li key={v.id} className="release-row">
              <b>
                #{v.id} · {states[v.status] ?? v.status}
              </b>{" "}
              · {day(l.language, v.created)}
              {v.tactic && (
                <p>
                  {names[v.tactic.probe]} → {names[v.tactic.follow_up]}
                </p>
              )}
              {v.attempt > 1 && (
                <p>
                  {t("Attempt", "प्रयास")} {v.attempt}
                </p>
              )}
              {v.report?.passed === true && v.status !== "rejected" && (
                <p className="soft">
                  {t("Passed test cases", "परीक्षणों में सफल")}
                </p>
              )}
              {reviews[v.id] ? (
                <p>
                  {t("Later reviews passed without help", "बाद में बिना मदद सफल")}{" "}
                  · {reviews[v.id].retained}/{reviews[v.id].reviews}
                </p>
              ) : (
                v.status === "active" && (
                  <p className="soft">
                    {t(
                      "No linked reviews yet.",
                      "अभी इससे जुड़ी कोई समीक्षा नहीं है।",
                    )}
                  </p>
                )
              )}
              {!!v.reason && <p className="soft">{v.reason}</p>}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function Rates({
  rows,
  names,
}: {
  rows: Outcomes;
  names: Record<string, string>;
}) {
  return (
    <ul>
      {Object.entries(rows).map(([key, row]) => (
        <li className="evidence-rate" key={key}>
          <span>{names[key] ?? key}</span>
          <b>
            {row.retained}/{row.reviews}
          </b>
          <span className="rate-track" aria-hidden>
            <span style={{ width: (100 * row.retained) / row.reviews + "%" }} />
          </span>
        </li>
      ))}
    </ul>
  );
}

export function Evolution({
  l,
  busy,
  dismiss,
}: {
  l: Lesson;
  busy: boolean;
  dismiss: (id: string) => void;
}) {
  const [expanded, expand] = useState(false);
  const data = l.insights;
  if (!data || l.simulated) return null;
  const t = translator(l.language);
  const { ideas, calibration, outcomes } = data;
  const labels: Record<string, string> = {
    detected: t("Possible misconception", "संभावित गलतफ़हमी"),
    confirmed: t("Repeated claim", "दोहराया गया विचार"),
    challenged: t("Being reconsidered", "फिर से विचार"),
    resolved: t("Corrected independently", "खुद सुधार लिया"),
    revalidated: t("Confirmed on review", "दोहराने पर भी सही"),
  };
  const questions = Object.keys(outcomes.questions).length > 0;
  const strategies = Object.keys(outcomes.strategies).length > 0;
  return (
    <details
      className="block evolution"
      onToggle={(e) => expand(e.currentTarget.open)}
    >
      <summary>
        {t(
          "How your tutor adapts",
          "शिक्षक कैसे ढलता है",
          "Tutor kaise adapt karta hai",
        )}
        <ChevronDown size={20} />
      </summary>
      {expanded && (
        <div className="evolution-body">
          <p className="soft">
            {l.titles[l.skill]} ·{" "}
            {t("Recent evidence for this skill", "इस कौशल के हाल के नतीजे")}
          </p>
          {!!ideas.length && (
            <section>
              <h3>{t("Ideas to revisit", "फिर से सोचें")}</h3>
              {ideas.map((idea) => (
                <article className="idea" key={idea.id}>
                  <b>{labels[idea.status]}</b>
                  <p>“{idea.claim}”</p>
                  {idea.latest !== idea.claim && (
                    <p>
                      {t("Later", "बाद में")} · “{idea.latest}”
                    </p>
                  )}
                  <p className="soft">
                    {day(l.language, idea.updated)} ·{" "}
                    {t("Times seen", "कितनी बार")} {idea.seen}
                  </p>
                  <button
                    disabled={busy}
                    type="button"
                    className="text brand"
                    onClick={() => dismiss(idea.id)}
                  >
                    {t("Forget this inference", "यह अनुमान हटाएँ")}
                  </button>
                </article>
              ))}
            </section>
          )}
          <section>
            <h3>{t("Confidence and accuracy", "भरोसा और सटीकता")}</h3>
            {Object.keys(calibration).length ? (
              <>
                <p className="soft">
                  {t(
                    "Correct answers out of the attempts you rated without using hints.",
                    "बिना मदद के उन जवाबों में सही जिन पर आपने भरोसा बताया।",
                  )}
                </p>
                {Object.entries(calibration).map(([k, c]) => (
                  <p className="evolution-title" key={k}>
                    <span>{levels(t)[k as Rating]}</span>
                    <b>
                      {c.correct}/{c.total}
                    </b>
                  </p>
                ))}
              </>
            ) : (
              <p className="soft">
                {t(
                  "Choose how sure you are before answering without hints.",
                  "बिना संकेत के जवाब देने से पहले अपना भरोसा चुनें।",
                )}
              </p>
            )}
          </section>
          <section>
            <h3>{t("Recall after a delay", "कुछ समय बाद याद रहा")}</h3>
            {!questions && !strategies ? (
              <p className="soft">
                {t(
                  "No linked reviews yet. Try a new problem when a review is due.",
                  "दोहराने का समय होने पर नया सवाल हल करें।",
                )}
              </p>
            ) : (
              <>
                <p className="soft">
                  {t(
                    "Reviews passed without help. One review may appear in both groups.",
                    "बाद की जाँच में बिना मदद सफल प्रयास। एक जाँच दोनों जगह दिख सकती है।",
                  )}
                </p>
                {questions && (
                  <>
                    <h4>{t("Question type", "सवाल का प्रकार")}</h4>
                    <Rates rows={outcomes.questions} names={moves(t)} />
                  </>
                )}
                {strategies && (
                  <>
                    <h4>{t("Example style", "उदाहरण शैली")}</h4>
                    <Rates rows={outcomes.strategies} names={approaches(t)} />
                  </>
                )}
              </>
            )}
          </section>
          <Versions l={l} />
        </div>
      )}
    </details>
  );
}
