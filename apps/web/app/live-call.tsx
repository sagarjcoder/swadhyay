import { Confidence } from "./insights";
import type { Rating } from "./api";
import { languages, spokenLanguages } from "./languages";
import { useEffect, useRef, useState } from "react";
import {
  Captions,
  Mic,
  MicOff,
  Phone,
  PhoneOff,
  RotateCcw,
  X,
  Volume2,
  ArrowUp,
} from "lucide-react";
import { api, ApiError, Lang, Lesson, words } from "./api";
import { htmlLang, isTall, Splash, useWide } from "./frame";
import { Orb } from "./spark";
import { Cites, SourceLinks, Viewer, type Spot } from "./viewer";
import { useVoice } from "./voice";
import { lessonStage } from "./labels";
import { mergeGrades } from "./progress";
import { useGrades } from "./use-grades";

type Props = {
  initial?: Lesson;
  language: Lang;
  greetingStyle?: { prefix?: string; suffix?: string };
  mode: string;
  /** The language of the file, when the lesson is about one. */
  source?: string;
  saving?: (lesson: Lesson, text: string) => void;
  finish: (lesson: Lesson | null, draft: string) => void;
};

function clock(n: number) {
  return [Math.floor(n / 60), n % 60]
    .map((v) => String(v).padStart(2, "0"))
    .join(":");
}

function languageCommand(input: string): Lang | undefined {
  const text = input
    .toLowerCase()
    .replace(/[.,!?।]/g, "")
    .trim();
  const native = spokenLanguages.find(
    (code) => languages[code].toLowerCase() === text,
  );
  if (native) return native;
  if (
    /^(?:(?:please |can (?:you|we) )?(?:(?:switch|change|speak|talk|explain|continue|reply)(?: to| in)? )?)(?:hindi|हिंदी|हिन्दी)(?: please| (?:में|में ही|mein|me)(?: बात| baat)?(?: करो| करें| करिए| बताओ| बोलो| बोलिए| समझाओ| karo| bol[o]| samjhao)?)?$/.test(
      text,
    )
  )
    return "hi";
  if (
    /^(?:(?:please )?(?:switch to |speak in |talk in |continue in )?)(?:english|अंग्रेज़ी|अंग्रेजी|इंग्लिश)(?: please| (?:में|mein)(?: बात| baat)?(?: करो| बोलो| बोलिए| बताओ| karo)?)?$/.test(
      text,
    )
  )
    return "en";
  if (
    /^(?:switch to |speak in )?(?:hinglish|हिंग्लिश)(?: में(?: बात करो| बोलो)?)?$/.test(
      text,
    )
  )
    return "mix";
}

function spokenLanguage(text: string, detected?: string): Lang {
  const language = spokenLanguages.find((code) => code === detected);
  if (language && language !== "en") return language;
  return hindiSpeech(text, detected) ? "hi" : "en";
}

function hindiSpeech(text: string, detected?: string) {
  return (
    detected === "hi" ||
    /[अ-ह]/u.test(text) ||
    /\b(?:mujhe|niyam|teesra|batao|samjhao|kyun|kya hai|kaise|jaanta|mere ko|nahi+n? pata|pata nahi+n?|samajh nahi|hindi mein)\b/i.test(
      text,
    )
  );
}

export function LiveCall({
  initial,
  language,
  mode,
  saving,
  finish,
  greetingStyle,
  source,
}: Props) {
  const [lesson, save] = useState<Lesson | null>(initial ?? null);
  const [started, setStarted] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [captions, setCaptions] = useState(true);
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [closing, setClosing] = useState(false);
  const [spot, setSpot] = useState<Spot | null>(null);
  const wide = useWide(1024);
  const locked = useRef(false);
  const leaving = useRef(false);
  const captionBox = useRef<HTMLDivElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const orb = useRef<HTMLButtonElement>(null);
  const began = useRef<number | null>(null);
  const [preference, setPreference] = useState<Lang>(language);
  const [rating, rate] = useState<Rating>();
  const pinned = useRef(false);
  const lang = lesson?.language ?? preference;
  const t = (en: string, hi: string, mix?: string) => words(lang, en, hi, mix);
  const waiting = useGrades(lesson, busy || closing, locked, (next) =>
    save((current) => current && mergeGrades(current, next)),
  );
  const stage = lesson && lessonStage(t, lesson);
  const topic = lesson?.title || t("New lesson", "नया पाठ", "Naya lesson");
  const role =
    (lesson?.mode ?? mode) === "student"
      ? t("AI student", "AI विद्यार्थी")
      : t("AI tutor", "AI शिक्षक");
  const voice = useVoice((text, detected) => {
    const clean = text.trim().replace(/[.!?।]+$/, "");
    if (
      /^(?:stop|end call|hang up|disconnect|bye|goodbye|कॉल बंद करो|कॉल खत्म करो|कॉल समाप्त करो|कॉल काटो|फोन रखो|hangup|end the call|stop call|stop the call|call काटो|end कॉल|रुको|बस|बंद करो|call band karo)$/i.test(
        clean,
      )
    ) {
      hangUp();
      return;
    }
    if (leaving.current) return;
    const requested = !lesson ? languageCommand(clean) : undefined;
    if (requested && !locked.current) {
      void changeLanguage(requested);
      return;
    }
    if (
      !lesson &&
      !locked.current &&
      /^(?:hi|hello|hey|hello there|नमस्ते|हेलो|हैलो|repeat|दोहराओ)$/i.test(clean)
    ) {
      const next =
        !pinned.current && lang === "en"
          ? spokenLanguage(clean, detected)
          : lang;
      setPreference(next);
      voice.speak(0, false, next);
      return;
    }
    if (locked.current || draft) {
      voice.listen();
      if (!locked.current && /^(?:send|भेजो|bhejo)$/i.test(clean)) {
        void submit(draft);
        return;
      }
      setDraft((old) => (old + " " + text).trim());
      return;
    }
    void submit(text, detected);
  });
  function hangUp() {
    if (leaving.current) return;
    leaving.current = true;
    voice.stop();
    // Release the microphone immediately. Keep this owner of the in-flight
    // request mounted until it can hand back the committed revision or draft.
    if (locked.current && lesson) saving?.(lesson, said);
    setClosing(true);
  }
  useEffect(() => {
    const el = dialog.current!;
    if (closing) return;
    el.showModal();
    el.querySelector<HTMLElement>(".btn")?.focus();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      el.close();
      document.body.style.overflow = overflow;
    };
  }, [closing]);
  useEffect(() => {
    if (closing && !busy) finish(lesson, draft);
  }, [closing, busy, lesson, draft, finish]);
  useEffect(() => {
    if (!voice.connected || closing) return;
    began.current ??= Date.now();
    const tick = () =>
      setElapsed(Math.floor((Date.now() - began.current!) / 1000));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [voice.connected, closing]);
  useEffect(() => {
    if (!voice.connected) return;
    let frame = 0;
    function paint() {
      orb.current?.style.setProperty(
        "--level",
        voice.muted ? "0" : String(voice.meter.current),
      );
      frame = requestAnimationFrame(paint);
    }
    paint();
    return () => cancelAnimationFrame(frame);
  }, [voice.connected, voice.muted, voice.meter]);
  useEffect(() => {
    const el = captionBox.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [voice.caption, lesson?.revision, busy, captions]);
  function start() {
    setError("");
    setStarted(true);
    void voice.start(lesson?.id ?? "", lesson?.revision ?? 0, true, lang);
  }
  async function changeLanguage(next: Lang) {
    if (locked.current || leaving.current) return;
    pinned.current = true;
    if (!lesson) {
      setPreference(next);
      if (voice.connected) voice.speak(0, false, next);
      return;
    }
    if (next === lang) {
      if (voice.connected) voice.speak(lesson.revision);
      return;
    }
    locked.current = true;
    setBusy(true);
    setError("");
    setSaid("");
    voice.interrupt();
    const gen = voice.generation.current;
    try {
      const changed = await api<Lesson>("turns", {
        action: "settings",
        channel: "voice",
        language: next,
        course: lesson.id,
        revision: lesson.revision,
        request_id: crypto.randomUUID(),
      });
      save(changed);
      rate(undefined);
      if (
        voice.connected &&
        gen === voice.generation.current &&
        !leaving.current
      )
        voice.speak(changed.revision);
    } catch {
      pinned.current = false;
      setError(
        t(
          "Couldn’t switch languages. Please try again.",
          "भाषा नहीं बदली। फिर कोशिश करें।",
        ),
      );
      if (voice.connected && !leaving.current) voice.listen();
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }
  async function submit(text: string, detected?: string) {
    if (locked.current || leaving.current || !text.trim()) return;
    locked.current = true;
    setBusy(true);
    setError("");
    setSaid(text);
    setDraft("");
    voice.interrupt();
    const generation = voice.generation.current;
    try {
      const replyLanguage =
        !pinned.current && lang === "en"
          ? spokenLanguage(text, detected)
          : lang;
      if (!lesson) {
        setPreference(replyLanguage);
        const next = await api<Lesson>("courses", {
          topic: text.trim(),
          mode,
          language: replyLanguage,
        });
        save(next);
        if (!leaving.current) voice.join(next.id, next.revision);
        return;
      }
      const event = {
        course: lesson.id,
        revision: lesson.revision,
        request_id: crypto.randomUUID(),
        channel: "voice",
        language: replyLanguage,
        action: "answer",
        self_rating: rating,
        text,
      };
      let next: Lesson;
      try {
        next = await api<Lesson>("turns", event);
      } catch (err) {
        if (err instanceof ApiError) throw err;
        next = await api<Lesson>("turns", event);
      }
      save(next);
      rate(undefined);
      if (next.ended) {
        hangUp();
        return;
      }
      if (!leaving.current && voice.generation.current === generation)
        voice.speak(next.revision, true);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        hangUp();
        return;
      }
      if (lesson && e instanceof ApiError && e.status === 409) {
        const fresh = await api<Lesson>("courses/" + lesson.id).catch(
          () => null,
        );
        if (fresh) save(fresh);
        rate(undefined);
        if (fresh?.ended) hangUp();
      }
      setError(
        lesson
          ? t("Check your reply and try again.", "जवाब जाँचें और फिर कोशिश करें।")
          : t(
              "I couldn’t start that lesson. Try another topic.",
              "पाठ शुरू नहीं हुआ। दूसरा विषय आज़माएँ।",
            ),
      );
      setDraft((old) => [text, old].filter(Boolean).join(" "));
      setSaid("");
      if (!leaving.current && voice.connected) voice.listen();
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }
  if (closing) {
    if (saving || !busy) return null;
    return <Splash>{t("Preparing your lesson…", "पाठ तैयार हो रहा है…")}</Splash>;
  }
  const stopped = started && voice.state === "off";
  const connecting = voice.state === "connecting";
  const speaking = voice.state === "speaking";
  const thinking = busy || voice.state === "thinking";
  const status = closing
    ? t("Ending call", "कॉल बंद हो रही है")
    : stopped
      ? t("Call paused", "कॉल रुकी है")
      : connecting
        ? t("Connecting…", "जुड़ रहे हैं…")
        : speaking
          ? t(
              "Speaking. Tap the star to interrupt.",
              "बोल रहा हूँ। रोकने के लिए तारे को छुएँ।",
              "Bol raha hoon. Rokne ke liye star ko chhuein.",
            )
          : thinking
            ? !lesson
              ? t("Preparing your lesson…", "पाठ तैयार हो रहा है…")
              : t("Thinking…", "सोच रहा हूँ…")
            : voice.muted
              ? t("Muted", "माइक बंद")
              : t("Listening", "सुन रहा हूँ");
  const last = lesson?.turns.at(-1);
  const note =
    lesson?.notice ||
    lesson?.opening ||
    lesson?.quick ||
    (last?.language && last.language !== lang
      ? ""
      : (last?.spoken_note ?? last?.note));
  const clueOnly = last?.result === "hint" && note?.endsWith("?");
  const intro = t(
    "What would you like to learn today?",
    "आज आप क्या सीखना चाहते हैं?",
    "Aaj aap kya seekhna chahte hain?",
  );
  const greeting =
    [greetingStyle?.prefix, intro.slice(0, -1), greetingStyle?.suffix]
      .filter(Boolean)
      .join(" ") + "?";
  const muteLabel = voice.muted
    ? t("Unmute", "माइक खोलें")
    : t("Mute", "माइक बंद");
  const canInterrupt = speaking || (!busy && voice.state === "thinking");
  const reply = [note, clueOnly ? "" : (lesson?.question ?? greeting)]
    .filter(Boolean)
    .join(" ");
  const heard = voice.caption || said;
  return (
    <dialog
      ref={dialog}
      aria-label={t("Live call", "लाइव कॉल")}
      lang={htmlLang(lang)}
      className={"call" + (isTall(lang) ? " tall" : "")}
      onCancel={(e) => {
        e.preventDefault();
        // Back or Escape closes the source first.
        if (spot) setSpot(null);
        else hangUp();
      }}
    >
      <SourceLinks value={{ lang, source, show: setSpot }}>
        <div className="call-main" inert={!!spot && !wide}>
          <div className="call-top">
            <span className="grow-1">
              <b className="cut">{topic}</b>
              <small>
                {role}
                {started && (
                  <>
                    {" · "}
                    <span className="clock">{clock(elapsed)}</span>
                  </>
                )}
              </small>
            </span>
            <select
              aria-label={t("Language", "भाषा")}
              disabled={busy || connecting || closing}
              value={lang}
              onChange={(e) => void changeLanguage(e.target.value as Lang)}
            >
              {spokenLanguages.map((code) => (
                <option key={code} value={code} lang={htmlLang(code)}>
                  {languages[code]}
                </option>
              ))}
            </select>
            {!started && (
              <button
                className="icon"
                onClick={hangUp}
                aria-label={t("Close", "बंद करें")}
              >
                <X size={22} />
              </button>
            )}
          </div>
          <section className="stage">
            <button
              ref={orb}
              type="button"
              className="orb"
              data-phase={
                speaking
                  ? "speaking"
                  : thinking || connecting
                    ? "thinking"
                    : voice.muted || stopped
                      ? "paused"
                      : "listening"
              }
              aria-label={t("Interrupt", "बीच में रोकें")}
              disabled={!canInterrupt}
              onClick={() => {
                voice.interrupt();
                voice.listen();
              }}
            >
              <Orb />
            </button>
            {!started ? (
              <>
                <h1>{t("Talk with Swadhyay", "स्वाध्याय से बात करें")}</h1>
                <p className="you">
                  {lesson
                    ? t(
                        "Continue from this question. Speak naturally and interrupt anytime.",
                        "इसी सवाल से जारी रखें। आप बीच में भी बोल सकते हैं।",
                      )
                    : t(
                        "Say what you’d like to learn. You can interrupt anytime.",
                        "बताएँ कि आप क्या सीखना चाहते हैं। आप बीच में भी बोल सकते हैं।",
                      )}
                </p>
                {error && (
                  <p role="alert" className="you">
                    {error}
                  </p>
                )}
                <p className="fine">
                  {t(
                    "Your microphone streams to Sarvam. Swadhyay saves lesson text and progress. It doesn’t store audio.",
                    "आवाज़ Sarvam को भेजी जाती है। स्वाध्याय पाठ का टेक्स्ट और प्रगति सहेजता है। ऑडियो सहेजा नहीं जाता।",
                  )}
                </p>
              </>
            ) : (
              <>
                <p role="status" className="state">
                  {status}
                </p>
                {started && !stopped && (stage || waiting) && (
                  <p className="fine">
                    {[
                      stage,
                      waiting && t("Checking in the background", "जाँच जारी है"),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                )}
                {stopped ? (
                  <p className="you">
                    {voice.failed
                      ? t(
                          "Check microphone access and your connection, or return to text.",
                          "माइक और कनेक्शन जाँचें या लिखकर जारी रखें।",
                        )
                      : t("Your microphone is off.", "आपका माइक बंद है।")}
                  </p>
                ) : (
                  <>
                    {voice.failed && (
                      <p role="alert" className="you">
                        {t(
                          "Audio unavailable. Try Repeat.",
                          "ऑडियो उपलब्ध नहीं। फिर सुनें।",
                        )}
                      </p>
                    )}
                    {error && (
                      <p role="alert" className="you">
                        {error}
                      </p>
                    )}
                    {captions ? (
                      <div
                        className={
                          "captions" + (reply.length > 180 ? " long" : "")
                        }
                        ref={captionBox}
                      >
                        {heard && (
                          <p className="you">
                            {t("You", "आप")}: {heard}
                          </p>
                        )}
                        {!busy && !voice.caption && !connecting && (
                          <>
                            <p className="cap" aria-live="polite">
                              {reply}
                            </p>
                            {lesson?.material && (
                              <Cites list={lesson.citations} />
                            )}
                          </>
                        )}
                      </div>
                    ) : (
                      <p className="you">
                        {t("Speak whenever you’re ready.", "जब चाहें बोलें।")}
                      </p>
                    )}
                  </>
                )}
              </>
            )}
          </section>
          {started &&
            !stopped &&
            lesson &&
            lesson.phase !== "welcome" &&
            !lesson.simulated &&
            !lesson.support && (
              <Confidence
                t={t}
                value={rating}
                change={rate}
                disabled={busy || closing}
              />
            )}
          {started && !stopped && draft && (
            <form
              className="overlap"
              onSubmit={(e) => {
                e.preventDefault();
                void submit(draft);
              }}
            >
              <label htmlFor="overlap">
                {t(
                  "You spoke while I was replying. Check this, or say “send”.",
                  "साथ में बोली गई बात जाँचें या “भेजो” कहें",
                )}
              </label>
              <div>
                <textarea
                  id="overlap"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  rows={2}
                />
                <button
                  type="button"
                  className="icon"
                  onClick={() => setDraft("")}
                  aria-label={t("Discard", "हटाएँ")}
                >
                  <X size={20} />
                </button>
                <button
                  className="icon send"
                  disabled={busy || !draft.trim()}
                  aria-label={t("Send", "भेजें")}
                >
                  <ArrowUp size={20} />
                </button>
              </div>
            </form>
          )}
          {!started ? (
            <button
              className="btn wide"
              disabled={busy || closing}
              onClick={start}
            >
              <Phone size={20} />
              {t("Start call", "कॉल शुरू करें")}
            </button>
          ) : (
            <footer className="controls">
              {stopped ? (
                <button onClick={start} disabled={busy || closing}>
                  <span>
                    <RotateCcw size={24} />
                  </span>
                  {t("Reconnect", "फिर जुड़ें")}
                </button>
              ) : (
                <>
                  <button
                    onClick={voice.mute}
                    disabled={!voice.connected}
                    aria-pressed={voice.muted}
                  >
                    <span>
                      {voice.muted ? <MicOff size={24} /> : <Mic size={24} />}
                    </span>
                    {muteLabel}
                  </button>
                  <button
                    onClick={() => setCaptions(!captions)}
                    aria-pressed={captions}
                  >
                    <span>
                      <Captions size={24} />
                    </span>
                    {t("Captions", "कैप्शन")}
                  </button>
                  <button
                    onClick={() => voice.speak(lesson?.revision ?? 0)}
                    disabled={busy || !voice.connected}
                  >
                    <span>
                      <Volume2 size={24} />
                    </span>
                    {t("Repeat", "दोहराएँ")}
                  </button>
                </>
              )}
              <button onClick={hangUp} className="hang" disabled={closing}>
                <span>
                  <PhoneOff size={24} />
                </span>
                {t("End call", "कॉल बंद")}
              </button>
            </footer>
          )}
        </div>
        {spot && lesson?.material && (
          // A modal dialog makes everything outside it inert, so the page opens inside.
          <Viewer
            material={lesson.material}
            spot={spot}
            lang={lang}
            source={source}
            close={() => setSpot(null)}
            expired={hangUp}
          />
        )}
      </SourceLinks>
    </dialog>
  );
}
