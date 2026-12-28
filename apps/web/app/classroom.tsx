import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  BookOpen,
  Check,
  CircleHelp,
  Lightbulb,
  Mic,
  MicOff,
  Pencil,
  SkipForward,
  Volume2,
  X,
  Zap,
} from "lucide-react";
import { api, ApiError, type Lesson, type Turn } from "./api";
import { Basis, Confidence } from "./insights";
import type { Rating } from "./api";
import { Composer } from "./composer";
import { Oops, useWide } from "./frame";
import { Collision } from "./illustration";
import {
  approaches,
  day,
  evidenceText,
  lessonStage,
  levelWord,
  reasons,
  translator,
  voiceStates,
  type Mode,
} from "./labels";
import { hasVoice } from "./languages";
import { LearningMap } from "./learning-map";
import { LiveCall } from "./live-call";
import { sourceLang } from "./materials";
import { Recap } from "./recap";
import { MenuButton, Shell, useDrawer, type Nav } from "./sidebar";
import { FULL, Spark } from "./spark";
import { Cites, SourceBar, SourceLinks, Viewer, type Spot } from "./viewer";
import { useVoice } from "./voice";
import { credit, isAttempt, latestEvidence, mergeGrades } from "./progress";
import { useGrades } from "./use-grades";

/** Tutor text in the reading font. A blank line starts a new paragraph. */
function Say({ children }: { children: string }) {
  return (
    <div className="say">
      {children.split(/\n{2,}/).map((part, i) => (
        <p key={i}>{part}</p>
      ))}
    </div>
  );
}

function Main({
  blocked,
  children,
}: {
  blocked: boolean;
  children: React.ReactNode;
}) {
  const drawer = useDrawer();
  return (
    <main className="main" inert={blocked || drawer}>
      {children}
    </main>
  );
}

export function Classroom({
  nav,
  initial,
  initialDraft = "",
  changed,
  back,
}: {
  nav: Nav;
  initial: Lesson;
  initialDraft?: string;
  changed: (lesson: Lesson) => void;
  back: () => void;
}) {
  const [l, set] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState(initialDraft);
  const [calling, setCalling] = useState(false);
  const [rating, rate] = useState<Rating>();
  const [edit, setEdit] = useState(false);
  const beforeEdit = useRef("");
  const [panel, setPanel] = useState(false);
  // The page of the source that is open.
  const [spot, setSpot] = useState<Spot | null>(null);
  // The turn that the learner chose in the learning map.
  const [target, setTarget] = useState("");
  const [error, setError] = useState("");
  const [why, setWhy] = useState(false);
  const [voiceConsent, setVoiceConsent] = useState(false);
  const [pending, setPending] = useState("");
  // The learner's new answer replaces the last turn while the server checks it.
  const [fixing, setFixing] = useState(false);
  const lock = useRef(false);
  const follow = useRef(true);
  const [unread, setUnread] = useState(false);
  const [queuedEnd, setQueuedEnd] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const consent = useRef<HTMLDivElement>(null);
  const fixedMap = useWide(1024);
  const t = translator(l.language);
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
  const correcting = edit || fixing ? last : undefined;
  const waiting = useGrades(l, busy || calling, lock, (next) =>
    set((current) => mergeGrades(current, next)),
  );
  const welcome = l.phase === "welcome";
  const speaks = hasVoice(l.language);
  useEffect(() => changed(l), [l]);

  async function act(action: string, data: Record<string, unknown> = {}) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    setWhy(false);
    setPanel(false);
    const typed = action === "answer" || action === "correct";
    // Text from the box or the microphone goes back to the box if the request fails.
    const own =
      typed && (data.channel === "voice" || data.text === draft.trim());
    const body = {
      course: l.id,
      revision: l.revision,
      action,
      request_id: crypto.randomUUID(),
      self_rating:
        typed && data.choice === undefined && !l.simulated ? rating : undefined,
      ...data,
    };
    if (typed) {
      setPending(String(data.text || l.choices[Number(data.choice)] || ""));
      setFixing(action === "correct");
      follow.current = true;
    }
    if (own) setDraft("");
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
      rate(undefined);
      if (action === "correct") {
        const prior = beforeEdit.current;
        setDraft((current) => [prior, current].filter(Boolean).join(" "));
        beforeEdit.current = "";
      }
      setEdit(false);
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
        const fresh = await api<Lesson>("courses/" + l.id).catch(() => null);
        if (fresh) {
          set(fresh);
          rate(undefined);
          // A correction must never target another tab's most recent answer.
          setEdit(false);
        }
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
      if (own) setDraft((old) => [data.text, old].filter(Boolean).join(" "));
    } finally {
      lock.current = false;
      setBusy(false);
      setPending("");
      setFixing(false);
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
      el.scrollTop = l.ended ? 0 : el.scrollHeight;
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
  }, [l.revision, l.ended, pending, edit, why, voiceConsent]);
  useEffect(() => {
    // <Frame> follows the keyboard's height. The thread keeps its newest line in view.
    const viewport = window.visualViewport;
    function resize() {
      if (viewport?.scale !== 1) return;
      if (follow.current) requestAnimationFrame(jump);
      if (input.current === document.activeElement)
        input.current?.scrollIntoView({ block: "nearest" });
    }
    viewport?.addEventListener("resize", resize);
    return () => viewport?.removeEventListener("resize", resize);
  }, []);
  useEffect(() => {
    if (fixedMap) setPanel(false);
  }, [fixedMap]);
  useEffect(() => {
    if (voiceConsent) consent.current?.querySelector("button")?.focus();
  }, [voiceConsent]);
  useEffect(() => {
    const turn = target && document.getElementById("turn-" + target);
    if (!turn || !scroller.current) return;
    setTarget("");
    // After the end, the conversation is a closed section of the recap.
    const fold = turn.closest("details");
    if (fold) fold.open = true;
    scroller.current.scrollTop +=
      turn.getBoundingClientRect().top -
      scroller.current.getBoundingClientRect().top -
      12;
    turn.focus({ preventScroll: true });
  }, [target]);
  /** Closes the map on a phone, then shows the turn. */
  function find(turn: string) {
    follow.current = false;
    setPanel(false);
    setTarget(turn);
  }
  const date = (stamp: string) => day(l.language, stamp);
  const styles = approaches(t);
  const current = l.stats[l.skill];
  const evidence = latestEvidence(l, l.skill);
  function submit() {
    if (!draft.trim() || busy) return;
    void act(edit ? "correct" : "answer", { text: draft.trim() });
  }
  function end() {
    voice.stop();
    if (busy) setQueuedEnd(true);
    else void act("end");
  }
  /** Turns the voice off before a move to another screen. */
  function leaving<A extends unknown[]>(go: (...args: A) => void) {
    return (...args: A) => {
      voice.stop();
      go(...args);
    };
  }
  const here: Nav = {
    ...nav,
    busy: nav.busy || (busy || edit ? "turn" : ""),
    home: leaving(nav.home),
    open: leaving(nav.open),
    account: leaving(nav.account),
    library: leaving(nav.library),
  };
  const problem = error || nav.error;
  const warning = problem && (
    <Oops
      label={t("Close", "बंद करें")}
      dismiss={() => {
        setError("");
        nav.dismiss();
      }}
    >
      {problem}
    </Oops>
  );
  const row = (turn: Turn) => {
    const tone =
      credit(turn) === "independent"
        ? "ok"
        : ["partial", "wrong"].includes(turn.result)
          ? "mid"
          : "";
    const label = turn.simulated
      ? t("Ungraded", "अंक नहीं")
      : isAttempt(turn)
        ? evidenceText(t, turn)
        : "";
    const editable =
      turn.id === last?.id && l.editable && !l.ended && !busy && !edit;
    return (
      <li key={turn.id} id={"turn-" + turn.id} className="turn" tabIndex={-1}>
        <Say>{turn.question}</Say>
        <Cites list={turn.citations} />
        <div className="bubble">{turn.text}</div>
        {(label || editable) && (
          <div className="meta">
            {label && (
              <span className={turn.simulated ? "" : tone}>
                {tone === "ok" && !turn.simulated && <Check size={16} />}
                {label}
              </span>
            )}
            {editable && (
              <button
                className="text"
                onClick={() => {
                  voice.stop();
                  setVoiceConsent(false);
                  follow.current = true;
                  beforeEdit.current = draft;
                  setDraft(turn.text);
                  rate(turn.self_rating);
                  setEdit(true);
                  input.current?.focus();
                }}
              >
                <Pencil size={14} />
                {t("Edit answer", "जवाब सुधारें", "Jawab sudhaarein")}
              </button>
            )}
          </div>
        )}
        {turn.note && <p className="note">{turn.note}</p>}
      </li>
    );
  };
  const where = lessonStage(t, l);
  const lead = l.notice || l.opening;
  const now = (
    <section className="now" key={l.revision} aria-live="polite">
      {where && <p className="where">{where}</p>}
      {l.invite && (
        <div className="panel">
          <p>
            {t(
              "I switched to guide mode to explain that step. Ready to teach it back?",
              "इस चरण को समझाने के लिए अब मैं शिक्षक हूँ। अब आप समझाएँगे?",
            )}
          </p>
          <button
            className="btn"
            disabled={busy}
            onClick={() => act("settings", { mode: "student" })}
          >
            {t("Resume teaching", "फिर से सिखाएँ")}
          </button>
        </div>
      )}
      {l.quick && (
        <div className="panel">
          <h3>
            <Zap size={16} />
            {t("Quick answer", "सीधा जवाब")}
          </h3>
          <Say>{l.quick}</Say>
          <Cites list={l.citations} />
        </div>
      )}
      {lead && <Say>{lead}</Say>}
      <Say>{l.question}</Say>
      {!l.quick && <Cites list={l.citations} />}
      {!welcome &&
        l.scenario === "collision" &&
        l.skill === "force" &&
        !l.turns.some((x) => x.result !== "background") && (
          <div className="scene">
            <Collision />
          </div>
        )}
      {(welcome || !!l.choices.length) && (
        <div className="choices">
          {welcome && (
            <button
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
          {l.choices.map((choice, i) => (
            <button
              key={choice}
              disabled={busy || edit}
              onClick={() => act("answer", { choice: i })}
            >
              {choice}
            </button>
          ))}
        </div>
      )}
      <div>
        <button
          className="text"
          aria-expanded={why}
          onClick={() => setWhy(!why)}
        >
          <CircleHelp size={16} />
          {t("Why this question?", "यह सवाल क्यों?")}
        </button>
        {why && (
          <div className="why">
            <Basis l={l} />
            <p>
              {l.simulated
                ? reasons(t).simulation
                : reasons(t)[l.support] || l.purpose || reasons(t)[l.reason]}
            </p>
            <p>
              {t("Approach", "तरीका")}: {styles[l.strategy]}
            </p>
            {evidence && (
              <p>
                {t("Latest evidence", "पिछला प्रमाण")}:{" "}
                {evidenceText(t, evidence)}
              </p>
            )}
            {current.preferred && (
              <p>
                {t("Worked again after a delay", "बाद में भी काम आया")}:{" "}
                {styles[current.preferred]}
              </p>
            )}
          </div>
        )}
      </div>
      {l.simulated && (
        <button
          className="text brand"
          disabled={busy}
          onClick={() => act("finish_review")}
        >
          <ArrowLeft size={16} />
          {t("Return to lesson", "पाठ में लौटें")}
        </button>
      )}
    </section>
  );
  const title = (
    <>
      <Spark
        levels={l.order.map((k) => l.stats[k].level)}
        size={36}
        busy={waiting}
      />
      <span>
        <b className="cut">{l.title}</b>
        <small className="cut">
          {waiting
            ? t("Checking your explanation…", "आपका उत्तर जाँचा जा रहा है…")
            : l.ended
              ? t("Saved recap", "सारांश")
              : welcome
                ? t("Let’s get started", "शुरुआत करें")
                : `${l.titles[l.skill]} · ${levelWord(t, current.level)}`}
        </small>
      </span>
    </>
  );
  const source = sourceLang(
    nav.materials?.find((m) => m.id === l.material?.id),
  );
  return (
    <SourceLinks
      value={l.material ? { lang: l.language, source, show: setSpot } : null}
    >
      <Shell nav={here} lang={l.language} current={l.id} map>
        {calling && (
          <LiveCall
            initial={l}
            source={source}
            mode={l.mode}
            language={l.language}
            saving={(current, text) => {
              lock.current = true;
              follow.current = true;
              setBusy(true);
              setPending(text);
              set(current);
            }}
            finish={(next, remaining) => {
              lock.current = false;
              setBusy(false);
              setPending("");
              if (next) set(next);
              rate(undefined);
              if (remaining)
                setDraft((previous) =>
                  [previous, remaining].filter(Boolean).join(" "),
                );
              setCalling(false);
            }}
          />
        )}
        <Main blocked={panel || (!!spot && !fixedMap)}>
          <header className="head">
            <MenuButton lang={l.language} />
            {fixedMap ? (
              <div className="lesson-id">{title}</div>
            ) : (
              <button
                className="lesson-id"
                aria-expanded={panel}
                aria-label={l.title + ". " + t("Learning map", "सीखने का नक्शा")}
                onClick={() => setPanel(true)}
              >
                {title}
              </button>
            )}
            {!l.ended && (
              <button
                className="end"
                disabled={queuedEnd || edit}
                onClick={end}
              >
                {t("End", "समाप्त", "End")}
              </button>
            )}
          </header>
          {l.material && <SourceBar material={l.material} />}
          <div
            className="thread"
            ref={scroller}
            onScroll={(e) => {
              const el = e.currentTarget;
              follow.current =
                el.scrollHeight - el.scrollTop - el.clientHeight < 38;
              if (follow.current) setUnread(false);
            }}
          >
            <div className="col">
              {l.ended ? (
                <>
                  {warning}
                  <Recap
                    l={l}
                    busy={busy || !!nav.busy}
                    home={here.home}
                    resume={() => void act("resume")}
                  >
                    <ol>{l.turns.map(row)}</ol>
                  </Recap>
                </>
              ) : (
                <>
                  <ol>
                    {(correcting ? l.turns.slice(0, -1) : l.turns).map(row)}
                  </ol>
                  {pending || correcting ? (
                    <div
                      id={correcting ? "turn-" + correcting.id : undefined}
                      tabIndex={-1}
                    >
                      <Say>{correcting?.question || l.question}</Say>
                      <Cites
                        list={correcting ? correcting.citations : l.citations}
                      />
                      {pending && <div className="bubble">{pending}</div>}
                    </div>
                  ) : (
                    now
                  )}
                  {busy && (
                    <p className="thinking" role="status">
                      <Spark levels={FULL} size={26} busy />
                      {t("Thinking…", "सोच रहा हूँ…")}
                    </p>
                  )}
                </>
              )}
            </div>
          </div>
          {!l.ended && (
            <div className="dock-wrap">
              {unread && (
                <button className="jump" onClick={jump}>
                  {t("Latest reply ↓", "नया जवाब ↓")}
                </button>
              )}
              <div className="dock col">
                {warning}
                {voice.failed && (
                  <Oops>
                    {t(
                      "Audio unavailable. Continue by text or retry.",
                      "आवाज़ उपलब्ध नहीं। लिखकर जारी रखें।",
                    )}
                  </Oops>
                )}
                {voiceConsent && speaks ? (
                  <div className="consent" ref={consent}>
                    <p>
                      {t(
                        "Your microphone streams to Sarvam for live transcription. Your answers are saved as text. This app does not record audio.",
                        "आवाज़ लाइव लिप्यंतरण के लिए Sarvam को जाती है। जवाब टेक्स्ट में सहेजे जाते हैं। ऑडियो सहेजा नहीं जाता।",
                      )}
                    </p>
                    <div className="acts">
                      <button
                        className="btn"
                        onClick={() => {
                          setVoiceConsent(false);
                          void voice.start(l.id, l.revision);
                        }}
                      >
                        <Mic size={18} />
                        {t("Allow microphone", "माइक चालू करें")}
                      </button>
                      <button
                        className="btn calm"
                        onClick={() => {
                          setVoiceConsent(false);
                          input.current?.focus();
                        }}
                      >
                        {t("Cancel", "रद्द")}
                      </button>
                    </div>
                  </div>
                ) : (
                  !edit && (
                    <div className="chips">
                      {!welcome && (
                        <>
                          <button
                            className="chip"
                            disabled={busy}
                            onClick={() => act("hint")}
                          >
                            <Lightbulb size={17} />
                            {t("Hint", "संकेत")}
                          </button>
                          <button
                            className="chip"
                            disabled={busy}
                            onClick={() => act("reveal")}
                          >
                            <BookOpen size={17} />
                            {t("Show answer", "उत्तर देखें")}
                          </button>
                        </>
                      )}
                      <button
                        className="chip"
                        disabled={busy}
                        onClick={() => act("next")}
                      >
                        <SkipForward size={17} />
                        {welcome
                          ? t("Go to the questions", "सवाल शुरू करें")
                          : t("Skip", "छोड़ें")}
                      </button>
                    </div>
                  )
                )}
                {!welcome &&
                  !l.simulated &&
                  !voiceConsent &&
                  (edit || !l.support) && (
                    <Confidence
                      t={t}
                      value={rating}
                      change={rate}
                      disabled={busy}
                    />
                  )}
                <Composer
                  inLesson
                  lang={l.language}
                  setLang={(language) => void act("settings", { language })}
                  mode={l.mode as Mode}
                  modes={["guide", "student"]}
                  setMode={(mode) => void act("settings", { mode })}
                  value={draft}
                  change={setDraft}
                  submit={submit}
                  busy={busy}
                  editing={edit}
                  limit={1200}
                  label={t("Your answer", "उत्तर")}
                  placeholder={
                    edit
                      ? t("Correct your answer", "सुधारें")
                      : welcome
                        ? t(
                            "Tell me what feels familiar…",
                            "आप पहले से क्या जानते हैं…",
                            "Aap pehle se kya jaante hain…",
                          )
                        : t(
                            "Explain in your own words…",
                            "अपने शब्दों में समझाएँ…",
                            "Apne shabdon mein samjhayein…",
                          )
                  }
                  send={t("Send", "भेजें")}
                  input={input}
                  live={live}
                  speak={
                    l.ai && !busy && !edit
                      ? () => setVoiceConsent(true)
                      : undefined
                  }
                  call={
                    l.ai && !busy && !edit
                      ? () => {
                          setVoiceConsent(false);
                          setSpot(null);
                          setCalling(true);
                        }
                      : undefined
                  }
                >
                  {edit && !busy && (
                    <div className="editing">
                      <span>
                        {t("Edit answer", "जवाब सुधारें", "Jawab sudhaarein")}
                      </span>
                      <button
                        type="button"
                        className="text brand"
                        onClick={() => {
                          setDraft(beforeEdit.current);
                          beforeEdit.current = "";
                          rate(undefined);
                          setEdit(false);
                        }}
                      >
                        {t("Cancel edit", "रद्द")}
                      </button>
                    </div>
                  )}
                  {live && (
                    <div className="voicebar">
                      <p role="status">
                        <b>
                          {voice.muted
                            ? t("Muted", "म्यूट")
                            : voiceStates(t)[voice.state]}
                        </b>{" "}
                        {voice.caption}
                      </p>
                      <button
                        type="button"
                        className="icon"
                        onClick={voice.mute}
                        aria-pressed={voice.muted}
                        aria-label={
                          voice.muted
                            ? t("Unmute", "माइक चालू करें")
                            : t("Mute", "माइक म्यूट करें")
                        }
                      >
                        {voice.muted ? <MicOff size={20} /> : <Mic size={20} />}
                      </button>
                      <button
                        type="button"
                        className="icon"
                        disabled={busy}
                        onClick={() => voice.speak(l.revision)}
                        aria-label={t("Repeat", "दोहराएँ")}
                      >
                        <Volume2 size={20} />
                      </button>
                      <button
                        type="button"
                        className="icon"
                        onClick={voice.stop}
                        aria-label={t("Stop voice", "आवाज़ बंद")}
                      >
                        <X size={20} />
                      </button>
                    </div>
                  )}
                </Composer>
              </div>
            </div>
          )}
        </Main>
        <LearningMap
          l={l}
          busy={busy || edit || !!nav.busy}
          checking={waiting}
          open={panel}
          covered={!!spot}
          close={() => setPanel(false)}
          find={find}
          act={act}
          date={date}
          voice={voice}
        />
        <div
          className={"scrim" + (panel ? " on" : "")}
          onClick={() => setPanel(false)}
        />
        {spot && l.material && (
          <Viewer
            material={l.material}
            spot={spot}
            lang={l.language}
            source={source}
            close={() => setSpot(null)}
            expired={leaving(back)}
          />
        )}
      </Shell>
    </SourceLinks>
  );
}
