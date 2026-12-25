import { useEffect, useRef, useState } from "react";
import {
  Phone,
  ArrowUp,
  ArrowLeft,
  ChartNoAxesColumn,
  CircleHelp,
  Lightbulb,
  Mic,
  MicOff,
  Pencil,
  RotateCcw,
  Volume2,
  X,
  LoaderCircle,
  Check,
  BookOpen,
} from "lucide-react";
import { api, ApiError, Lesson, words } from "./api";
import { Language } from "./auth";
import { Collision } from "./illustration";
import { LiveCall } from "./live-call";
import { useVoice } from "./voice";

export function Classroom({
  initial,
  initialDraft = "",
  back,
}: {
  initial: Lesson;
  initialDraft?: string;
  back: () => void;
}) {
  const [l, set] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState(initialDraft);
  const [calling, setCalling] = useState(false);
  const [edit, setEdit] = useState(false);
  const [panel, setPanel] = useState(false);
  const [error, setError] = useState("");
  const [why, setWhy] = useState(false);
  const [voiceConsent, setVoiceConsent] = useState(false);
  const [pending, setPending] = useState("");
  const lock = useRef(false);
  const follow = useRef(true);
  const [unread, setUnread] = useState(false);
  const mapButton = useRef<HTMLButtonElement>(null);
  const details = useRef<HTMLDivElement>(null);
  const [queuedEnd, setQueuedEnd] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const t = (a: string, b: string) => words(l.language, a, b);
  const voice = useVoice((text) => {
    if (
      /^(stop|stop lesson|end lesson|रुको|बंद करो|बस|पाठ बंद करो)[.!?।]*$/i.test(
        text.trim(),
      )
    ) {
      voice.stop();
      if (lock.current) setQueuedEnd(true);
      else void act("end");
      return;
    }
    if (lock.current || draft || edit) {
      voice.listen();
      setDraft((old) => (old + " " + text).trim());
      return;
    }
    void act("answer", { text, channel: "voice" });
  });
  const live = voice.state !== "off";
  const last = l.turns.at(-1);
  const waiting = l.turns.some((t) => t.assessment === "pending");
  const welcome = l.phase === "welcome";
  useEffect(() => {
    if (!waiting || busy || calling) return;
    let cancelled = false;
    let timer: number;
    async function syncEvidence() {
      try {
        const next = await api<Lesson>("courses/" + l.id);
        if (cancelled || lock.current || next.revision !== l.revision) return;
        set((current) =>
          current.id === next.id && current.revision === next.revision
            ? { ...current, stats: next.stats, turns: next.turns }
            : current,
        );
        if (!next.turns.some((t) => t.assessment === "pending")) return;
      } catch {
        /* Keep the current transcript on a temporary disconnect. */
      }
      if (!cancelled) timer = window.setTimeout(syncEvidence, 2200);
    }
    timer = window.setTimeout(syncEvidence, 1400);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [waiting, l.id, l.revision, busy, calling]);

  const labels: Record<string, string> = {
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
    connecting: t("Connecting", "जुड़ रहे हैं"),
    listening: t("Listening", "सुन रहे हैं"),
    speaking: t("Speaking", "बोल रहे हैं"),
    thinking: t("Thinking", "सोच रहे हैं"),
    example: t("Everyday examples", "रोज़मर्रा के उदाहरण"),
    contrast: t("Contrasting examples", "तुलना"),
    numbers: t("Technical examples", "तकनीकी उदाहरण"),
    formula: t("Formulas", "सूत्र"),
  };
  const reasons: Record<string, string> = {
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
    focus: t(
      "You chose this skill in your learning map.",
      "आपने यह कौशल चुना है।",
    ),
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
  };
  const score = l.placement.filter(
    (p) => p.result === "correct" && !p.help,
  ).length;
  async function act(action: string, data: Record<string, unknown> = {}) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    setWhy(false);
    const typed = action === "answer" || action === "correct";
    const body = {
      course: l.id,
      revision: l.revision,
      action,
      request_id: crypto.randomUUID(),
      ...data,
    };
    if (typed)
      setPending(String(data.text || l.choices[Number(data.choice)] || ""));
    voice.interrupt();
    const gen = voice.generation.current;
    if (action === "end" || action === "reset") voice.stop();
    try {
      let next: Lesson;
      try {
        next = await api<Lesson>("turns", body);
      } catch (e) {
        if (e instanceof ApiError) throw e;
        next = await api<Lesson>("turns", body);
      }
      set(next);
      setPanel(false);
      setEdit(false);
      if (typed)
        setDraft((old) => {
          const sent = String(data.text || "");
          if (old.trim() === sent) return "";
          if (sent && old.trim().startsWith(sent + " "))
            return old.trim().slice(sent.length).trimStart();
          return old;
        });
      if (action === "reset") setDraft("");
      if (next.ended) voice.stop();
      else if (live && gen === voice.generation.current)
        voice.speak(next.revision, data.channel === "voice");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        back();
        return;
      }
      if (err instanceof ApiError && err.status === 409) {
        set(await api<Lesson>("courses/" + l.id));
        setError(
          t(
            "Updated from another tab. Check your reply.",
            "दूसरे टैब से अपडेट हुआ। उत्तर जाँचें।",
          ),
        );
      } else
        setError(
          t(
            "Couldn’t save this change. Please try again.",
            "बदलाव नहीं सहेजा गया। फिर कोशिश करें।",
          ),
        );
      if (live && gen === voice.generation.current) voice.listen();
      if (data.channel === "voice")
        setDraft((old) => [data.text, old].filter(Boolean).join(" "));
    } finally {
      lock.current = false;
      setBusy(false);
      setPending("");
    }
  }
  useEffect(() => {
    if (queuedEnd && !busy) {
      setQueuedEnd(false);
      if (!l.ended) void act("end");
    }
  }, [queuedEnd, busy, l.ended]);
  function jump() {
    const el = scroller.current;
    if (el) {
      follow.current = true;
      el.scrollTop = el.scrollHeight;
      setUnread(false);
    }
  }
  useEffect(() => {
    if (!follow.current && !l.ended) {
      if (!pending) setUnread(true);
      return;
    }
    const frame = requestAnimationFrame(jump);
    return () => cancelAnimationFrame(frame);
  }, [l.revision, pending, why, voiceConsent]);
  useEffect(() => {
    const viewport = window.visualViewport;
    function resize() {
      if (!viewport || viewport.scale !== 1) return;
      document.documentElement.style.setProperty(
        "--lesson-height",
        viewport.height + "px",
      );
      if (follow.current) requestAnimationFrame(jump);
      if (input.current === document.activeElement)
        input.current?.scrollIntoView({ block: "nearest" });
    }
    resize();
    viewport?.addEventListener("resize", resize);
    return () => {
      viewport?.removeEventListener("resize", resize);
      document.documentElement.style.removeProperty("--lesson-height");
    };
  }, []);
  useEffect(() => {
    if (!panel) return;
    const query = matchMedia("(min-width:1024px)");
    const close = () => setPanel(false);
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
    };
    details.current?.querySelector("button")?.focus();
    document.addEventListener("keydown", escape);
    query.addEventListener("change", close);
    return () => {
      document.removeEventListener("keydown", escape);
      query.removeEventListener("change", close);
      mapButton.current?.focus();
    };
  }, [panel]);
  const date = (stamp: string) =>
    new Date(stamp).toLocaleDateString(
      l.language === "hi" ? "hi-IN" : "en-IN",
      { day: "numeric", month: "short" },
    );
  const current = l.stats[l.skill];
  const nextDate = Object.values(l.stats)
    .map((s) => s.due)
    .filter((s): s is string => !!s)
    .sort()[0];
  function submit() {
    if (!draft.trim() || busy) return;
    void act(edit ? "correct" : "answer", { text: draft.trim() });
  }
  const button = (key: string, name: string) => (
    <button
      disabled={busy}
      aria-pressed={l.mode === key}
      onClick={() => act("settings", { mode: key })}
    >
      {name}
    </button>
  );
  const evidence = [...l.turns]
    .reverse()
    .find((turn) => turn.skill === l.skill && !turn.simulated);
  const map = (
    <aside className="map" aria-label={t("Learning map", "सीखने का नक्शा")}>
      <div className="spread">
        <h2>{t("Learning map", "सीखने का नक्शा")}</h2>
        <button
          className="mobile"
          onClick={() => setPanel(false)}
          aria-label={t("Close", "बंद करें")}
        >
          <X size={20} />
        </button>
      </div>
      {l.agent ? (
        <p>
          {waiting
            ? t("Checking your explanation…", "आपका उत्तर जाँचा जा रहा है…")
            : t("Topics explored", "देखे गए विषय") +
              " · " +
              (l.explored ?? 0) +
              " / " +
              l.order.length}
        </p>
      ) : (
        <>
          {" "}
          <p>
            {l.placing
              ? t("Initial assessment", "शुरुआती जाँच")
              : t("Initial result", "शुरुआती अंक")}{" "}
            · {l.placing ? l.placement.length : score} /{" "}
            {l.placing ? 4 : l.placement.length || "—"}{" "}
            {l.placing ? t("checked", "जाँचे") : t("unaided", "बिना मदद")}
          </p>
        </>
      )}
      {l.order.map((k, i) => {
        const s = l.stats[k];
        return (
          <button
            className="skill"
            key={k}
            disabled={busy}
            aria-current={l.skill === k}
            onClick={() => act("focus", { skill: k })}
          >
            <span className="spread">
              <span>
                {i + 1}. {l.titles[k]}
              </span>
              <small>{s.level === null ? "—" : s.level + "/5"}</small>
            </span>
            <span className="meter">
              {[1, 2, 3, 4, 5].map((j) => (
                <i key={j} className={j <= (s.level || 0) ? "filled" : ""} />
              ))}
            </span>
            {s.due && (
              <small>
                {t("Review", "समीक्षा")} ·{" "}
                {new Date(s.due).toLocaleDateString(
                  l.language === "hi" ? "hi-IN" : "en-IN",
                  { day: "numeric", month: "short" },
                )}
              </small>
            )}
          </button>
        );
      })}
      <small>
        {t(
          "Levels 1–3 are provisional. Level 4 needs independent recall after a delay.",
          "स्तर 1–3 अनुमान हैं। स्तर 4 के लिए बाद में बिना संकेत जवाब चाहिए।",
        )}
      </small>
      {(voice.latency || voice.interruption) && (
        <details className="voiceStats">
          <summary>{t("Voice timing", "आवाज़ का समय")}</summary>
          {voice.latency && (
            <p>
              {t("Replies", "जवाब")} ({voice.latency.count}) ·{" "}
              {t("Median", "मध्यिका")} {voice.latency.median} ms · p95{" "}
              {voice.latency.p95} ms
            </p>
          )}
          {voice.interruption && (
            <p>
              {t("Interruptions", "बीच में रोकना")} ({voice.interruption.count}) ·
              p95 {voice.interruption.p95} ms
            </p>
          )}
          <small>
            {t(
              "Estimates from speech activity and playback in this tab. No audio is kept.",
              "इस टैब में बोलने और आवाज़ चलने के समय का अनुमान। ऑडियो सहेजा नहीं जाता।",
            )}
          </small>
        </details>
      )}
      <div className="memory">
        <strong>{l.titles[l.skill]}</strong>
        <p>
          {current.last ? (
            <>
              {t("Latest evidence", "पिछला प्रमाण")} · {date(current.last.at)}
              <br />
              {labels[current.last.result]}
              {current.last.help
                ? " · " + t("Assisted", "मदद मिली")
                : " · " + t("Unaided", "बिना मदद")}
            </>
          ) : (
            t("No graded explanation yet", "अभी जाँच बाकी है")
          )}
        </p>
        {nextDate && (
          <p>
            {t("Next review", "अगली समीक्षा")} · {date(nextDate)}
          </p>
        )}
        <label>
          {t("Example style", "उदाहरण शैली")}
          <select
            value={l.approach || "auto"}
            disabled={busy}
            onChange={(e) => act("settings", { approach: e.target.value })}
          >
            <option value="auto">{t("Adapt to me", "अपने आप")}</option>
            {["example", "contrast", "numbers", "formula"].map((k) => (
              <option value={k} key={k}>
                {labels[k]}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("Difficulty", "कठिनाई")}
          <select
            value={l.level}
            disabled={busy}
            onChange={(e) => act("settings", { level: e.target.value })}
          >
            <option value="starter">{t("Everyday", "सरल")}</option>
            <option value="regular">{t("Standard", "सामान्य")}</option>
            <option value="advanced">{t("Advanced", "उन्नत")}</option>
          </select>
        </label>
        <br />
        <strong>{t("Your learning plan", "आपकी योजना")}</strong>
        <p>{l.purpose || reasons[l.reason]}</p>
        <small>
          {t("Approach", "तरीका")} · {labels[l.strategy]}
        </small>
        {l.stats[l.skill].preferred && (
          <button
            className="link"
            disabled={busy}
            onClick={() => act("forget")}
          >
            {t("Forget saved approach", "तरीका भूलें")}
          </button>
        )}
      </div>
      {(!!l.preferences?.length ||
        l.decoration?.prefix ||
        l.decoration?.suffix) && (
        <section className="savedPreferences">
          <strong>{t("Saved preferences", "सहेजी गई पसंद")}</strong>
          {l.preferences?.map((x) => (
            <p key={x}>{x}</p>
          ))}
          {(l.decoration?.prefix || l.decoration?.suffix) && (
            <p>
              {[l.decoration.prefix, "…", l.decoration.suffix]
                .filter(Boolean)
                .join(" ")}
            </p>
          )}
          <button
            className="link"
            disabled={busy}
            onClick={() => act("clear_preferences")}
          >
            {t("Clear saved preferences", "सहेजी गई पसंद हटाएँ")}
          </button>
        </section>
      )}
      <div className="row wrap">
        {l.simulated ? (
          <button
            className="link"
            disabled={busy}
            onClick={() => act("finish_review")}
          >
            {t("Return to lesson", "पाठ में लौटें")}
          </button>
        ) : (
          <button
            className="link"
            disabled={busy}
            onClick={() => act("review")}
          >
            {t("Practice without grading", "बिना अंक अभ्यास")}
          </button>
        )}
        <button
          className="link danger"
          disabled={busy}
          onClick={() => {
            if (
              confirm(
                t(
                  "Reset this topic and all its progress?",
                  "इस विषय की प्रगति हटाएँ?",
                ),
              )
            )
              void act("reset");
          }}
        >
          {t("Reset", "रीसेट")}
        </button>
      </div>
    </aside>
  );
  return (
    <main className="room" lang={l.language}>
      {calling && (
        <LiveCall
          initial={l}
          mode={l.mode}
          language={l.language}
          finish={(next, remaining) => {
            if (next) set(next);
            if (remaining)
              setDraft((previous) =>
                [previous, remaining].filter(Boolean).join(" "),
              );
            setCalling(false);
          }}
        />
      )}
      <header className="spread" inert={panel}>
        <button
          className="row back"
          aria-label={t("Lessons", "पाठ")}
          onClick={() => {
            voice.stop();
            back();
          }}
          disabled={busy}
        >
          <ArrowLeft size={19} />
          <span>{t("Lessons", "पाठ")}</span>
        </button>
        <b className="truncate">{l.title}</b>
        <div className="row">
          {!l.ended && !live && (
            <button
              className="callLink"
              aria-label={t("Live call", "लाइव कॉल")}
              disabled={busy || edit || !l.ai}
              onClick={() => {
                setVoiceConsent(false);
                setCalling(true);
              }}
            >
              <Phone size={17} />
              <span>{t("Live call", "लाइव कॉल")}</span>
            </button>
          )}
          <Language
            disabled={busy}
            value={l.language}
            change={(language) => act("settings", { language })}
          />
          <button
            className="mobile"
            aria-label={t("Learning map", "नक्शा")}
            onClick={() => setPanel(true)}
          >
            <ChartNoAxesColumn size={22} />
          </button>
        </div>
      </header>
      <section className="workspace">
        <article className="conversation" inert={panel}>
          <button
            ref={mapButton}
            className="mobile progressLine"
            aria-expanded={panel}
            onClick={() => setPanel(true)}
          >
            <b className="truncate">{l.titles[l.skill]}</b>
            <span>
              {current.level === null
                ? t("Unchecked", "जाँच बाकी")
                : current.level + "/5"}
            </span>
            {nextDate && (
              <span>
                {t("Review", "समीक्षा")} {date(nextDate)}
              </span>
            )}
          </button>
          {!l.ended && (
            <div className="spread toolbar">
              <div className="tabs">
                {button("guide", t("Guide me", "सिखाओ"))}
                {button("student", t("I’ll teach you", "मैं सिखाऊँगा"))}
              </div>
              <button
                className="link"
                disabled={queuedEnd}
                onClick={() => {
                  voice.stop();
                  if (busy) setQueuedEnd(true);
                  else void act("end");
                }}
              >
                {t("End lesson", "समाप्त करें")}
              </button>
            </div>
          )}
          <div
            className="story"
            ref={scroller}
            onScroll={(e) => {
              const el = e.currentTarget;
              follow.current =
                el.scrollHeight - el.scrollTop - el.clientHeight < 38;
              if (follow.current) setUnread(false);
            }}
          >
            {l.turns.map((turn) => (
              <div key={turn.id} className="exchange">
                <p>{turn.question}</p>
                <div className="bubble">{turn.text}</div>
                <small className="row wrap">
                  {turn.simulated
                    ? t("Simulation", "नमूना")
                    : !l.agent && labels[turn.result]}
                  {!l.agent && turn.help && " · " + t("Assisted", "मदद मिली")}
                  {turn.id === last?.id && l.editable && !l.ended && (
                    <button
                      className="link"
                      disabled={busy}
                      onClick={() => {
                        voice.stop();
                        setDraft(turn.text);
                        setEdit(true);
                        input.current?.focus();
                      }}
                    >
                      <Pencil size={13} />
                      {t("Correct", "सुधारें")}
                    </button>
                  )}
                </small>
                {turn.note && <p className="note">{turn.note}</p>}
              </div>
            ))}
            {pending ? (
              <div className="bubble">{pending}</div>
            ) : l.ended ? (
              <section className="current">
                <span className="eyebrow">{t("Saved recap", "सारांश")}</span>
                <h2>
                  {l.notice ||
                    t("Here’s where you left off.", "आप यहाँ तक पहुँचे।")}
                </h2>
                {l.order.map((k) => (
                  <p key={k}>
                    <b>{l.titles[k]}</b> ·{" "}
                    {l.stats[k].level === null
                      ? t("Not checked", "जाँच बाकी")
                      : l.stats[k].level + "/5"}{" "}
                    {(l.stats[k].level || 0) >= 3 &&
                      !l.stats[k].needs_help &&
                      t(" · Explained independently", " · खुद समझाया")}
                    {l.stats[k].due && (
                      <>
                        {" "}
                        · {t("Review", "समीक्षा")} {date(l.stats[k].due!)}
                      </>
                    )}
                    {l.stats[k].needs_help &&
                      t(" · More practice", " · फिर अभ्यास")}
                  </p>
                ))}
                {!l.notice && (
                  <p>
                    {t("Next", "अगला")} · {l.question}
                  </p>
                )}
                <button
                  className="primary top"
                  disabled={busy}
                  onClick={() => act("resume")}
                >
                  {t("Resume lesson", "पाठ जारी रखें")}
                </button>
              </section>
            ) : (
              <section className="current" aria-live="polite">
                <div className="eyebrow">
                  {welcome
                    ? t("Let’s get started", "शुरुआत करें")
                    : l.simulated
                      ? t("Simulation · no score", "नमूना · अंक नहीं")
                      : l.placing
                        ? t("Starting check", "शुरुआती जाँच") +
                          " " +
                          (l.placement.length + (l.skipped?.length || 0) + 1) +
                          "/4"
                        : t("Practice", "अभ्यास")}{" "}
                  {!welcome && <> · {l.titles[l.skill]}</>}
                </div>
                {l.invite && (
                  <div className="note">
                    <p>
                      {t(
                        "I switched to guide mode to explain that step. Ready to teach it back?",
                        "इस चरण को समझाने के लिए अब मैं शिक्षक हूँ। अब आप समझाएँगे?",
                      )}
                    </p>
                    <button
                      className="link"
                      disabled={busy}
                      onClick={() => act("settings", { mode: "student" })}
                    >
                      {t("Resume teaching", "फिर से सिखाएँ")}
                    </button>
                  </div>
                )}
                {l.simulated && (
                  <button
                    className="link"
                    disabled={busy}
                    onClick={() => act("finish_review")}
                  >
                    {t("Return to lesson", "पाठ में लौटें")}
                  </button>
                )}
                {l.notice && <p className="welcomeNote">{l.notice}</p>}
                {l.opening && !l.notice && (
                  <p className="welcomeNote">{l.opening}</p>
                )}
                {l.quick && <p className="note">{l.quick}</p>}
                {l.agent ? (
                  <p className="tutorReply">{l.question}</p>
                ) : (
                  <h2>{l.question}</h2>
                )}
                {!welcome &&
                  l.scenario === "collision" &&
                  l.skill === "force" &&
                  !l.turns.some((x) => x.result !== "background") && (
                    <Collision />
                  )}
                <div className="row wrap answers">
                  {welcome && (
                    <button
                      className="outline"
                      disabled={busy || edit}
                      onClick={() =>
                        act("answer", {
                          text: t("I’m new to this", "मुझे कुछ नहीं पता"),
                        })
                      }
                    >
                      {t("I’m new to this", "मुझे कुछ नहीं पता")}
                    </button>
                  )}
                  {l.choices.map((c, i) => (
                    <button
                      className="outline"
                      key={c}
                      disabled={busy || edit}
                      onClick={() => act("answer", { choice: i })}
                    >
                      {c}
                    </button>
                  ))}
                </div>
                <div className="row wrap">
                  <button className="link" onClick={() => setWhy(!why)}>
                    <CircleHelp size={15} />
                    {l.agent
                      ? t("Learning focus", "अभी क्या सीख रहे हैं")
                      : t("Why this question?", "यह सवाल क्यों?")}
                  </button>
                  <button
                    className="link"
                    disabled={busy}
                    onClick={() => act("next")}
                  >
                    {welcome
                      ? t("Go to the questions", "सवाल शुरू करें")
                      : t("Skip", "छोड़ें")}
                  </button>
                </div>
                {why && (
                  <div className="note">
                    <p>{l.purpose || reasons[l.reason]}</p>
                    {evidence && (
                      <p>
                        {t("Latest evidence", "पिछला प्रमाण")} ·{" "}
                        {l.titles[l.skill]} · {labels[evidence.result]}
                        {evidence.help && " · " + t("Assisted", "मदद मिली")}
                      </p>
                    )}
                    {l.stats[l.skill].preferred && (
                      <p>
                        {t("Worked again after a delay", "बाद में भी काम आया")} ·{" "}
                        {labels[l.stats[l.skill].preferred!]}
                      </p>
                    )}
                  </div>
                )}
              </section>
            )}
            {busy && (
              <small className="row" role="status">
                <LoaderCircle size={15} className="spin" />
                {labels.thinking}…
              </small>
            )}
          </div>
          {unread && (
            <button className="link jump" onClick={jump}>
              {t("Latest reply ↓", "नया जवाब ↓")}
            </button>
          )}
          {error && <p role="alert">{error}</p>}
          {!l.ended && (
            <div className="composer">
              {voiceConsent && (
                <div className="consent">
                  <p>
                    {t(
                      "Your microphone streams to Sarvam for live transcription. Your answers are saved as text. This app does not record audio.",
                      "आवाज़ लाइव लिप्यंतरण के लिए Sarvam को जाती है। जवाब टेक्स्ट में सहेजे जाते हैं। ऑडियो सहेजा नहीं जाता।",
                    )}
                  </p>
                  <button
                    className="link"
                    onClick={() => {
                      setVoiceConsent(false);
                      void voice.start(l.id, l.revision);
                    }}
                  >
                    <Check size={16} />
                    {t("Allow microphone", "माइक चालू करें")}
                  </button>{" "}
                  <button
                    className="link"
                    onClick={() => setVoiceConsent(false)}
                  >
                    {t("Cancel", "रद्द")}
                  </button>
                </div>
              )}
              {voice.failed && (
                <small role="alert">
                  {t(
                    "Audio unavailable. Continue by text or retry.",
                    "आवाज़ उपलब्ध नहीं। लिखकर जारी रखें।",
                  )}
                </small>
              )}
              {live && (
                <div className="spread wrap">
                  <small>
                    {voice.muted ? t("Muted", "म्यूट") : labels[voice.state]} ·{" "}
                    {voice.caption}
                  </small>
                  <div className="row">
                    <button
                      onClick={voice.mute}
                      aria-label={
                        voice.muted
                          ? t("Unmute", "माइक चालू करें")
                          : t("Mute", "माइक म्यूट करें")
                      }
                      aria-pressed={voice.muted}
                    >
                      {voice.muted ? <MicOff size={18} /> : <Mic size={18} />}
                    </button>
                    <button
                      onClick={() => voice.speak(l.revision)}
                      aria-label={t("Repeat", "दोहराएँ")}
                      disabled={busy}
                    >
                      <Volume2 size={18} />
                    </button>
                    <button onClick={voice.stop} className="danger link">
                      {t("Stop voice", "आवाज़ बंद")}
                    </button>
                  </div>
                </div>
              )}
              <div className="row wrap tools">
                {!live && (
                  <button
                    className="link"
                    disabled={busy || !l.ai || edit}
                    onClick={() => setVoiceConsent(true)}
                  >
                    <Mic size={16} />
                    {t("Start voice", "बोलें")}
                  </button>
                )}
                <button
                  className="link"
                  disabled={busy || edit}
                  onClick={() => act("hint")}
                >
                  <Lightbulb size={16} />
                  {t("Hint", "संकेत")}
                </button>
                <button
                  className="link"
                  disabled={busy || edit}
                  onClick={() => act("reveal")}
                >
                  <BookOpen size={16} />
                  {t("Show answer", "उत्तर देखें")}
                </button>
                {edit && (
                  <button
                    className="link"
                    onClick={() => {
                      setDraft("");
                      setEdit(false);
                    }}
                  >
                    <RotateCcw size={16} />
                    {t("Cancel edit", "रद्द")}
                  </button>
                )}
              </div>
              <div className="row write">
                <textarea
                  rows={2}
                  maxLength={1200}
                  ref={input}
                  value={draft}
                  placeholder={
                    edit
                      ? t("Correct your answer", "सुधारें")
                      : welcome
                        ? t(
                            "Tell me what feels familiar…",
                            "आप पहले से क्या जानते हैं…",
                          )
                        : t("Explain in your own words…", "अपने शब्दों में समझाएँ…")
                  }
                  aria-label={t("Your answer", "उत्तर")}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (
                      e.key === "Enter" &&
                      !e.shiftKey &&
                      !e.nativeEvent.isComposing
                    ) {
                      e.preventDefault();
                      submit();
                    }
                  }}
                />
                <button
                  className="send"
                  aria-label={t("Send", "भेजें")}
                  disabled={!draft.trim() || busy}
                  onClick={submit}
                >
                  <ArrowUp size={20} />
                </button>
              </div>
            </div>
          )}
        </article>
        {panel && (
          <div
            className="shade"
            onClick={() => setPanel(false)}
            aria-hidden="true"
          />
        )}
        <div
          ref={details}
          className={"side " + (panel ? "shown" : "")}
          role={panel ? "dialog" : undefined}
          aria-label={panel ? t("Learning map", "सीखने का नक्शा") : undefined}
          aria-modal={panel || undefined}
        >
          {map}
        </div>
      </section>
    </main>
  );
}
