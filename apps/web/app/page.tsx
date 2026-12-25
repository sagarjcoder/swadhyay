"use client";

import { useState, useEffect, type FormEvent } from "react";
import {
  Phone,
  ArrowUpRight,
  ArrowRight,
  BookOpen,
  LoaderCircle,
  Plus,
  Trash2,
  Clock3,
  ChevronLeft,
  RefreshCcw,
} from "lucide-react";
import {
  api,
  type Account,
  type Lesson,
  type Course,
  ApiError,
  words,
} from "./api";
import { Brand } from "./art";
import { ProfileForm } from "./auth";
import { LiveCall } from "./live-call";
import { Classroom } from "./classroom";

export default function Home() {
  const [me, setMe] = useState<Account | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [profile, setProfile] = useState(false);
  const [calling, setCalling] = useState(false);
  const [callDraft, setCallDraft] = useState("");
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState("guide");
  const [topic, setTopic] = useState("");
  const lang = me?.profile.language || "en";
  const t = (en: string, hi: string) => words(lang, en, hi);
  const suggestions = [
    "Newton’s third law",
    "How do skills differ from normal instructions to an LLM?",
    t("How does compound interest work?", "चक्रवृद्धि ब्याज कैसे काम करता है?"),
  ];

  function clear() {
    setCalling(false);
    setCallDraft("");
    setLesson(null);
    setProfile(false);
    setError("");
    setTopic("");
    setMode("guide");
    history.replaceState(null, "", "/");
  }
  async function refresh(first = false) {
    setLoading(true);
    setError("");
    try {
      const account = await api<Account>("me");
      setMe(account);
      const id = new URLSearchParams(location.search).get("lesson");
      if (first && id && account.courses.some((c) => c.id === id)) {
        setLesson(await api<Lesson>("courses/" + id));
      } else clear();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        setMe(null);
        clear();
      } else
        setError(
          t(
            "Couldn’t load your lessons. Please retry.",
            "पाठ लोड नहीं हुए। फिर कोशिश करें।",
          ),
        );
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    void refresh(true);
  }, []);
  function enter(l: Lesson) {
    history.replaceState(null, "", "/?lesson=" + l.id);
    setLesson(l);
    setError("");
  }
  async function open(course?: Course, call = false) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const l = course
        ? await api<Lesson>("courses/" + course.id)
        : await api<Lesson>("courses", { topic: topic.trim(), mode });
      const due = Object.values(l.stats).some(
        (r) => r.due && Date.parse(r.due) <= Date.now(),
      );
      if (
        course &&
        due &&
        !l.simulated &&
        !l.ended &&
        l.reason !== "due" &&
        !l.support
      )
        enter(
          await api<Lesson>("turns", {
            action: "resume",
            revision: l.revision,
            course: l.id,
            request_id: crypto.randomUUID(),
          }),
        );
      else enter(l);
      if (call) setCalling(true);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) await refresh();
      else if (
        e instanceof ApiError &&
        e.status === 422 &&
        me?.profile.band !== "18+"
      )
        setError(
          t(
            "We couldn’t check this lesson for supervised study. Try a different topic or the built-in physics lesson.",
            "इस पाठ की उपयुक्तता जाँच नहीं पाए। दूसरा विषय या न्यूटन का पाठ चुनें।",
          ),
        );
      else
        setError(
          t(
            "Couldn’t start that lesson. Try a more specific topic or the built-in Newton lesson.",
            "पाठ शुरू नहीं हुआ। कोई स्पष्ट विषय या न्यूटन का पाठ चुनें।",
          ),
        );
    } finally {
      setBusy(false);
    }
  }
  async function remove(course: Course) {
    if (
      !confirm(
        t("Delete this course and its history?", "पाठ और उसका इतिहास हटाएँ?"),
      )
    )
      return;
    try {
      await api("courses/" + course.id, undefined, "DELETE");
      await refresh();
    } catch {
      setError(t("Couldn’t delete this lesson.", "पाठ नहीं हटा।"));
    }
  }
  if (loading)
    return (
      <div className="splash">
        <Brand />
        <LoaderCircle className="spin" />
      </div>
    );
  if (calling && me)
    return (
      <LiveCall
        greetingStyle={me.profile.reply_style}
        language={lang}
        initial={lesson ?? undefined}
        mode={mode}
        finish={(completed, draft) => {
          setCalling(false);
          if (completed) {
            setCallDraft(draft);
            enter(completed);
          } else if (draft) setTopic(draft);
        }}
      />
    );
  if (lesson && me)
    return (
      <Classroom
        initial={lesson}
        initialDraft={callDraft}
        back={() => void refresh()}
      />
    );
  return (
    <div className="shell" lang={lang}>
      <header className="mast spread">
        <button
          onClick={() => {
            if (profile) clear();
          }}
        >
          <Brand />
        </button>
        {me ? (
          profile ? (
            <button className="link" onClick={clear}>
              <ChevronLeft size={18} />
              {t("All lessons", "सभी पाठ")}
            </button>
          ) : (
            <button className="row user" onClick={() => setProfile(true)}>
              <span className="avatar">{me.profile.name[0]}</span>
              {me.profile.name}
            </button>
          )
        ) : (
          <small className="team">INVOKERS</small>
        )}
      </header>
      {error && (
        <div className="alert row" role="alert">
          {error}
          <button onClick={() => refresh()} aria-label="Retry">
            <RefreshCcw size={16} />
          </button>
        </div>
      )}
      {!me || profile ? (
        <ProfileForm
          key={me ? "account" : "welcome"}
          profile={me?.profile}
          language={lang}
          done={() => void refresh()}
          leave={() => {
            clear();
            setMe(null);
          }}
        />
      ) : (
        <main className="desk">
          <div className="eyebrow">
            {t("Welcome", "स्वागत है")}, {me.profile.name}
          </div>
          <h1>
            {t("What are you ", "आज क्या ")}
            <em>{t("curious about?", "सीखना है?")}</em>
          </h1>
          <form
            className="topicBox"
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void open();
            }}
          >
            <textarea
              aria-label={t("Topic", "विषय")}
              required
              minLength={2}
              maxLength={500}
              placeholder={t(
                "Ask a question or type a topic…",
                "सवाल या विषय लिखें…",
              )}
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
            />
            <div className="spread wrap">
              <div className="tabs">
                {["guide", "student", "quick"].map((m, i) => (
                  <button
                    type="button"
                    key={m}
                    aria-pressed={mode === m}
                    onClick={() => setMode(m)}
                  >
                    {
                      [
                        t("Guide me", "सिखाओ"),
                        t("I’ll teach you", "मैं सिखाऊँगा"),
                        t("Quick answer", "सीधा जवाब"),
                      ][i]
                    }
                  </button>
                ))}
              </div>
              <div className="callLaunch">
                <button
                  type="button"
                  className="callLink"
                  disabled={!me.ai || busy || topic.trim().length === 1}
                  onClick={() =>
                    topic.trim() ? void open(undefined, true) : setCalling(true)
                  }
                >
                  <Phone size={17} />
                  {t("Live call", "लाइव कॉल")}
                </button>
                <button
                  disabled={busy || topic.trim().length < 2}
                  className="primary"
                >
                  {busy ? (
                    <>
                      <LoaderCircle size={18} className="spin" />
                      {t("Preparing…", "तैयारी…")}
                    </>
                  ) : (
                    <>
                      {t("Start", "शुरू करें")}
                      <ArrowRight size={17} />
                    </>
                  )}
                </button>
              </div>
            </div>
          </form>
          <p className="description">
            {mode === "guide"
              ? t(
                  "Tell me what you know. I’ll ask a few questions, then you’ll teach it back.",
                  "पहले बताइए कि आपको क्या आता है। कुछ सवालों के बाद आप मुझे समझाएँगे।",
                )
              : mode === "student"
                ? t(
                    "You explain the idea. Your AI student asks about gaps.",
                    "आप समझाएँ। विद्यार्थी की तरह AI सवाल पूछेगा।",
                  )
                : t(
                    "Get a direct explanation, then practice if you like.",
                    "सीधा जवाब पाएँ और चाहें तो अभ्यास करें।",
                  )}
          </p>
          <div className="row wrap examples">
            {suggestions.map((x, i) => (
              <button key={x} disabled={busy} onClick={() => setTopic(x)}>
                <Plus size={14} />
                {i === 1
                  ? t("LLM skills vs. prompts", "LLM स्किल और प्रॉम्प्ट")
                  : i === 0
                    ? t(x, "न्यूटन का तीसरा नियम")
                    : x}
              </button>
            ))}
          </div>
          {!me.ai && (
            <p role="alert">
              {t(
                "Offline practice only. New topics, voice and free-text grading need a Sarvam key.",
                "ऑफ़लाइन अभ्यास। नए विषय, आवाज़ और जाँच के लिए Sarvam कुंजी चाहिए।",
              )}
            </p>
          )}
          <section className="shelf">
            <h2>{t("Your lessons", "आपके पाठ")}</h2>
            {!me.courses.length ? (
              <div className="empty row">
                <BookOpen />
                {t(
                  "Your first lesson and review dates will appear here.",
                  "यहाँ आपके पाठ और दोहराने की तारीखें दिखेंगी।",
                )}
              </div>
            ) : (
              me.courses.map((c) => {
                const due = Object.values(c.stats).filter(
                  (r) => r.due && Date.parse(r.due) <= Date.now(),
                ).length;
                return (
                  <div key={c.id} className="lessonRow row">
                    <button
                      className="spread"
                      disabled={busy}
                      onClick={() => open(c)}
                    >
                      <span>
                        <b>{c.title}</b>
                        <small className="row">
                          <Clock3 size={14} />
                          {due
                            ? t("Review due", "दोहराने का समय")
                            : c.ended
                              ? t("View recap", "सारांश देखें")
                              : c.placing
                                ? t("Assessment", "स्तर जाँच")
                                : t("Practice", "अभ्यास")}
                        </small>
                        {!!c.metrics?.due && (
                          <small className="reviewData">
                            {t("Retained in 24h", "24 घंटे में याद")}{" "}
                            {c.metrics.retained}/{c.metrics.due}
                            {" · "}
                            {t("Participation", "भागीदारी")}{" "}
                            {c.metrics.attempts}/{c.metrics.due}
                            {" · "}
                            {t("Accuracy", "सटीकता")}{" "}
                            {c.metrics.attempts
                              ? c.metrics.correct + "/" + c.metrics.attempts
                              : "—"}
                          </small>
                        )}
                      </span>
                      <ArrowUpRight size={22} />
                    </button>
                    <button
                      disabled={busy}
                      onClick={() => remove(c)}
                      aria-label={t("Delete lesson", "पाठ हटाएँ")}
                    >
                      <Trash2 size={17} />
                    </button>
                  </div>
                );
              })
            )}
          </section>
        </main>
      )}
    </div>
  );
}
