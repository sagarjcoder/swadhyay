import { useEffect, useRef, useState } from "react";
import {
  Captions,
  Mic,
  MicOff,
  AudioLines,
  Phone,
  PhoneOff,
  RotateCcw,
  X,
  Volume2,
  ArrowUp,
} from "lucide-react";
import { api, ApiError, Lang, Lesson, words } from "./api";
import { useVoice } from "./voice";
import "./live-call.css";

type Props = {
  initial?: Lesson;
  language: Lang;
  greetingStyle?: { prefix?: string; suffix?: string };
  mode: string;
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
  finish,
  greetingStyle,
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
  const locked = useRef(false);
  const leaving = useRef(false);
  const captionBox = useRef<HTMLDivElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const orb = useRef<HTMLButtonElement>(null);
  const began = useRef<number | null>(null);
  const [preference, setPreference] = useState<Lang>(language);
  const pinned = useRef(false);
  const lang = lesson?.language ?? preference;
  const t = (en: string, hi: string, mix?: string) => words(lang, en, hi, mix);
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
        !pinned.current && lang === "en" && hindiSpeech(clean, detected)
          ? "hi"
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
    setClosing(true);
  }
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      el.close();
      document.body.style.overflow = overflow;
    };
  }, []);
  useEffect(() => {
    if (!closing) return;
    if (!busy) {
      finish(lesson, draft);
      return;
    }
    // The microphone stops synchronously. Don't trap someone in a slow course request.
    const grace = setTimeout(() => finish(lesson, draft), 1200);
    return () => clearTimeout(grace);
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
  }, [voice.caption, lesson, busy, captions]);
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
        !pinned.current && lang === "en" && hindiSpeech(text, detected)
          ? "hi"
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
      if (lesson) setDraft((old) => [text, old].filter(Boolean).join(" "));
      setSaid("");
      if (!leaving.current && voice.connected) voice.listen();
    } finally {
      locked.current = false;
      setBusy(false);
    }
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
          ? t("Speaking", "बोल रहा हूँ")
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
  return (
    <dialog
      ref={dialog}
      aria-label={t("Live call", "लाइव कॉल")}
      lang={lang === "mix" ? "hi-Latn" : lang}
      className="call"
      onCancel={(e) => {
        e.preventDefault();
        hangUp();
      }}
    >
      <div className="callInner">
        <div className="callBar">
          <span className="callBrand">
            <AudioLines size={21} /> Swadhyay
          </span>
          {started ? (
            <span className="callTime">
              <i className={voice.connected ? "ready" : ""} />
              {clock(elapsed)}
            </span>
          ) : (
            <button onClick={hangUp} aria-label={t("Close", "बंद करें")}>
              <X />
            </button>
          )}
        </div>
        <section className="callStage">
          <div className="callRole">
            {role}
            <select
              className="callLanguage"
              aria-label="Call language"
              disabled={busy || connecting || closing}
              value={lang}
              onChange={(e) => void changeLanguage(e.target.value as Lang)}
            >
              <option value="en">English</option>
              <option value="hi">हिन्दी</option>
              <option value="mix">Hinglish</option>
            </select>
          </div>
          {!started && error && <p role="alert">{error}</p>}
          <h1>{topic}</h1>
          <button
            ref={orb}
            type="button"
            className="callOrb"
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
            <span className="callBloom" />
            <span className="callBloom" />
            <span className="callBloom" />
            <span className="soundLines" aria-hidden="true">
              {[12, 23, 36, 50, 33, 20, 12].map((h, i) => (
                <i
                  key={i}
                  style={{ height: h, animationDelay: "-" + i * 0.17 + "s" }}
                />
              ))}
            </span>
          </button>
          {!started ? (
            <div className="callIntro">
              <h2>{t("Talk with Swadhyay", "स्वाध्याय से बात करें")}</h2>
              <p>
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
              <small>
                {t(
                  "Your microphone streams to Sarvam. Swadhyay saves lesson text and progress. It doesn’t store audio.",
                  "आवाज़ Sarvam को भेजी जाती है। स्वाध्याय पाठ का टेक्स्ट और प्रगति सहेजता है। ऑडियो सहेजा नहीं जाता।",
                )}
              </small>
            </div>
          ) : (
            <>
              <h2 role="status" className="callStatus">
                {status}
              </h2>
              {stopped ? (
                <p>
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
                    <p role="alert">
                      {t(
                        "Audio unavailable. Try Repeat.",
                        "ऑडियो उपलब्ध नहीं। फिर सुनें।",
                      )}
                    </p>
                  )}
                  {error && <p role="alert">{error}</p>}
                  {captions && (
                    <div className="callCaption" ref={captionBox}>
                      {(voice.caption || said) && (
                        <p className="callYou">
                          {t("You", "आप")} · {voice.caption || said}
                        </p>
                      )}
                      {!busy && !voice.caption && (
                        <p aria-live="polite">
                          {note && <span>{note} </span>}
                          {!clueOnly && (lesson?.question ?? greeting)}
                        </p>
                      )}
                    </div>
                  )}
                  {!captions && (
                    <p className="callTip">
                      {t("Speak whenever you’re ready.", "जब चाहें बोलें।")}
                    </p>
                  )}
                  {draft && (
                    <form
                      className="callDraft"
                      onSubmit={(e) => {
                        e.preventDefault();
                        void submit(draft);
                      }}
                    >
                      <label>
                        {t(
                          "Overlapping speech · review or say “send”",
                          "साथ में बोली गई बात जाँचें या “भेजो” कहें",
                        )}
                        <textarea
                          value={draft}
                          onChange={(e) => setDraft(e.target.value)}
                          rows={2}
                        />
                      </label>
                      <button
                        type="button"
                        onClick={() => setDraft("")}
                        aria-label={t("Discard", "हटाएँ")}
                      >
                        <X />
                      </button>
                      <button
                        disabled={busy || !draft.trim()}
                        aria-label={t("Send", "भेजें")}
                      >
                        <ArrowUp />
                      </button>
                    </form>
                  )}
                </>
              )}
            </>
          )}
        </section>
        {!started ? (
          <button
            className="callStart"
            disabled={busy || closing}
            onClick={start}
          >
            <Phone size={20} />
            {t("Start call", "कॉल शुरू करें")}
          </button>
        ) : (
          <footer className="callControls">
            {stopped ? (
              <button onClick={start} disabled={busy || closing}>
                <span>
                  <RotateCcw />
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
                  <span>{voice.muted ? <MicOff /> : <Mic />}</span>
                  {muteLabel}
                </button>
                <button
                  onClick={() => setCaptions(!captions)}
                  aria-pressed={captions}
                >
                  <span>
                    <Captions />
                  </span>
                  {t("Captions", "कैप्शन")}
                </button>
                <button
                  onClick={() => voice.speak(lesson?.revision ?? 0)}
                  disabled={busy || !voice.connected}
                >
                  <span>
                    <Volume2 />
                  </span>
                  {t("Repeat", "दोहराएँ")}
                </button>
              </>
            )}
            <button onClick={hangUp} className="hangUp" disabled={closing}>
              <span>
                <PhoneOff />
              </span>
              {t("End call", "कॉल बंद")}
            </button>
          </footer>
        )}
      </div>
    </dialog>
  );
}
