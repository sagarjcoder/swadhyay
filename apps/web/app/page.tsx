"use client";

import { useEffect, useRef, useState } from "react";
import {
  api,
  ApiError,
  type Account,
  type Course,
  type Lang,
  type Lesson,
} from "./api";
import { AccountPage, Auth } from "./auth";
import { Classroom } from "./classroom";
import { Frame, Oops, Splash } from "./frame";
import { Home } from "./home";
import { fill, translator, type Mode } from "./labels";
import { Library } from "./library";
import { reviewTotals, shouldResume } from "./progress";
import { LiveCall } from "./live-call";
import {
  sourceLang,
  startError,
  statusWords,
  useMaterials,
  type Attached,
  type Range,
} from "./materials";
import type { Nav } from "./sidebar";
import { Source, type Removal } from "./source";
import { Upload, useDrop, useUpload } from "./upload";

/** The page behind a lesson or a call. */
type Place =
  | { at: "home" | "account" | "library" }
  | {
      at: "source";
      id: string;
      range?: Range;
      /** An upload matched this saved file. */
      known?: boolean;
      from: "home" | "library";
    };

async function openSaved(id: string) {
  const l = await api<Lesson>("courses/" + id);
  if (!shouldResume(l)) return l;
  try {
    return await api<Lesson>("turns", {
      action: "resume",
      revision: l.revision,
      course: l.id,
      request_id: crypto.randomUUID(),
    });
  } catch (error) {
    // Concurrent opens may have already selected the due task.
    if (error instanceof ApiError && error.status === 409)
      return api<Lesson>("courses/" + id);
    throw error;
  }
}

export default function Page() {
  const [me, setMe] = useState<Account | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [unloaded, setUnloaded] = useState(false);
  const [place, setPlace] = useState<Place>({ at: "home" });
  const [calling, setCalling] = useState(false);
  const [callDraft, setCallDraft] = useState("");
  const [lesson, setLesson] = useState<Lesson | null>(null);
  // "new" while a lesson is made, or the id of the lesson that is opening.
  const [busy, setBusy] = useState("");
  const [mode, setMode] = useState<Mode>("guide");
  const [topic, setTopic] = useState("");
  const [attached, setAttached] = useState<Attached | null>(null);
  const [news, setNews] = useState("");
  const [returning, setReturning] = useState<"" | "plain" | "kept">("");
  /** The email of the last learner, so that another learner does not get this one's work. */
  const owner = useRef("");
  const focusComposer = useRef(false);
  const [folded, setFolded] = useState(false);
  // The composer can change the language for new lessons. The profile keeps the default.
  const [chosen, setChosen] = useState<Lang | null>(null);
  const lang = chosen ?? me?.profile.language ?? "en";
  const t = translator(lang);

  const files = useMaterials(me?.profile.email, expired, (m) =>
    setNews(m.name + ": " + statusWords(t, m)),
  );
  const file = files.list?.find((m) => m.id === attached?.id);
  const up = useUpload({
    done(m) {
      files.put(m);
      setNews(m.name + ": " + statusWords(t, m));
      if (place.at === "home") attach(m.id);
      else
        go({
          at: "source",
          id: m.id,
          known: m.status === "ready",
          from: "library",
        });
    },
    expired,
    cancelled: () => void files.load(),
  });
  useEffect(() => {
    // Another tab removed the attached file.
    if (!attached || !files.list || file) return;
    setAttached(null);
    setError(startError(t, 404, true));
  }, [attached, files.list, file]);
  useDrop(!!me && !lesson && !calling && !busy && place.at !== "account", (f) => {
    if (me?.ai) up.pick(f);
  });

  /** Leaves the lesson or the call. The question and the attached file stay. */
  function go(next: Place) {
    setCalling(false);
    setCallDraft("");
    setLesson(null);
    setError("");
    setPlace(next);
    history.replaceState(null, "", "/");
  }
  /** The question and the file were used, or belong to another learner. */
  function used() {
    setTopic("");
    setAttached(null);
    setMode("guide");
  }
  function forget() {
    used();
    files.forget();
    up.close();
    go({ at: "home" });
    owner.current = "";
  }
  function attach(id: string, range?: Range) {
    setAttached({ id, range });
    go({ at: "home" });
    focusComposer.current = true;
  }
  /** Any 401. After a new sign-in, the learner comes back to the same place. */
  function expired() {
    setChosen(lang);
    setMe(null);
    setUnloaded(false);
    // On the first load, a lesson in the address must open after the sign-in.
    if (!owner.current) return;
    setReturning(
      topic.trim() || attached || up.draft?.file ? "kept" : "plain",
    );
    go(place);
  }
  async function load(first = false) {
    try {
      const account = await api<Account>("me");
      const { email } = account.profile;
      if (owner.current && owner.current !== email) forget();
      owner.current = email;
      setReturning("");
      setMe(account);
      const id = new URLSearchParams(location.search).get("lesson");
      if (first && id && account.courses.some((c) => c.id === id))
        setLesson(await openSaved(id));
      setUnloaded(false);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) expired();
      else {
        setUnloaded(true);
        setError(
          t(
            "Couldn’t load your lessons. Please retry.",
            "पाठ लोड नहीं हुए। फिर कोशिश करें।",
          ),
        );
      }
    }
  }
  async function refresh() {
    setLoading(true);
    setError("");
    await load(true);
    setLoading(false);
  }
  useEffect(() => {
    void refresh();
  }, []);
  function home() {
    go({ at: "home" });
    void load();
  }
  /** Keep the course list current even when a grade arrives between turns. */
  function keep(l: Lesson) {
    setMe((old) => {
      if (!old) return old;
      const before = old.courses.find((c) => c.id === l.id);
      const course: Course = {
        id: l.id,
        title: l.title,
        stats: l.stats,
        mode: l.mode,
        ended: l.ended,
        placing: l.placing,
        material: l.material,
        metrics: reviewTotals(l.stats),
      };
      return {
        ...old,
        courses: before
          ? old.courses.map((c) => (c.id === l.id ? course : c))
          : [course, ...old.courses],
      };
    });
  }
  function enter(l: Lesson) {
    history.replaceState(null, "", "/?lesson=" + l.id);
    setLesson(l);
    setPlace({ at: "home" });
    setError("");
    setNews("");
    keep(l);
  }
  async function open(course?: Course, call = false) {
    // An attached file must never be left out of a new lesson.
    if (busy || (!course && attached && !file)) return;
    setBusy(course?.id ?? "new");
    setError("");
    try {
      const l = course
        ? await openSaved(course.id)
        : await api<Lesson>("courses", {
            topic: topic.trim(),
            mode,
            language: lang,
            ...(file && {
              material_id: file.id,
              first_page: attached?.range?.first,
              last_page: attached?.range?.last,
            }),
          });
      setCallDraft("");
      if (!course) used();
      enter(l);
      if (call) setCalling(true);
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0;
      if (status === 401) expired();
      else if (!course && file) {
        setError(startError(t, status, me?.profile.band === "18+"));
        if (status === 404) {
          files.drop(file.id);
          setAttached(null);
        }
      } else if (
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
      setBusy("");
    }
  }
  async function remove(course: Course) {
    try {
      await api("courses/" + course.id, undefined, "DELETE");
    } catch {
      return t("Couldn’t delete this lesson.", "पाठ नहीं हटा।");
    }
    setMe(
      (old) =>
        old && {
          ...old,
          courses: old.courses.filter((c) => c.id !== course.id),
        },
    );
    if (lesson?.id === course.id) go({ at: "home" });
  }
  async function removeFile(id: string, withLessons: boolean): Promise<Removal> {
    const name = files.list?.find((m) => m.id === id)?.name ?? "";
    try {
      await api(
        "materials/" + id,
        withLessons ? { delete_lessons: true } : undefined,
        "DELETE",
      );
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0;
      if (status === 409) return "linked";
      if (status === 401) expired();
      // 404 means that another tab removed it.
      if (status !== 404) return "failed";
    }
    if (attached?.id === id) setAttached(null);
    files.drop(id);
    go({ at: "library" });
    setNews(
      fill(t("{file} was removed.", "{file} हटा दी गई।", "{file} hata di gayi."), {
        file: name,
      }),
    );
    if (withLessons) await load();
    return "gone";
  }

  if (loading || busy === "new")
    return (
      <Frame lang={lang}>
        <Splash>
          {busy && (
            <p>{t("Preparing your lesson…", "पाठ तैयार हो रहा है…")}</p>
          )}
        </Splash>
      </Frame>
    );
  if (!me)
    return unloaded ? (
      <Frame lang={lang}>
        <div className="splash">
          <Oops>{error}</Oops>
          <button className="btn" onClick={() => void refresh()}>
            {t("Try again", "फिर कोशिश करें", "Phir try karein")}
          </button>
        </div>
      </Frame>
    ) : (
      <Auth
        key={returning}
        language={lang}
        returning={returning}
        done={() => {
          setChosen(null);
          void refresh();
        }}
      />
    );
  if (calling)
    return (
      <Frame lang={lang}>
        <LiveCall
          greetingStyle={me.profile.reply_style}
          language={lang}
          source={sourceLang(
            files.list?.find((m) => m.id === lesson?.material?.id),
          )}
          initial={lesson ?? undefined}
          mode={mode}
          finish={(completed, draft) => {
            setCalling(false);
            if (completed) {
              setCallDraft(draft);
              used();
              enter(completed);
            } else if (draft) setTopic(draft);
          }}
        />
      </Frame>
    );
  const nav: Nav = {
    me,
    busy,
    error,
    dismiss: () => setError(""),
    folded,
    fold: () => setFolded(!folded),
    open: (course) => void open(course),
    remove,
    home,
    account: () => go({ at: "account" }),
    materials: files.list,
    library: () => {
      setNews("");
      go({ at: "library" });
    },
    inLibrary: !lesson && (place.at === "library" || place.at === "source"),
    news,
    sheet: up.draft && <Upload lang={lang} up={up} />,
  };
  if (!lesson && place.at === "account")
    return (
      <AccountPage
        nav={nav}
        language={lang}
        saved={() => {
          setChosen(null);
          return load();
        }}
        leave={() => {
          setChosen(lang);
          forget();
          setMe(null);
        }}
      />
    );
  if (lesson)
    return (
      <Classroom
        key={lesson.id}
        nav={nav}
        initial={lesson}
        initialDraft={callDraft}
        changed={keep}
        back={home}
      />
    );
  const shown = place.at === "source" ? place : null;
  const opened = files.list?.find((m) => m.id === shown?.id);
  if (shown && opened)
    return (
      <Source
        nav={nav}
        lang={lang}
        m={opened}
        range={shown.range}
        setRange={(range) => setPlace({ ...shown, range })}
        known={!!shown.known}
        back={() => go({ at: shown.from })}
        use={() => attach(opened.id, shown.range)}
        add={(camera) => (camera ? up.choose(true) : up.open())}
        remove={(withLessons) => removeFile(opened.id, withLessons)}
        refresh={() => load()}
        expired={expired}
      />
    );
  if (place.at === "library" || shown)
    return (
      <Library
        nav={nav}
        lang={lang}
        failed={files.failed}
        retry={() => void files.load()}
        add={up.open}
        show={(id) => go({ at: "source", id, from: "library" })}
      />
    );
  return (
    <Home
      nav={nav}
      lang={lang}
      setLang={setChosen}
      mode={mode}
      setMode={setMode}
      topic={topic}
      setTopic={setTopic}
      start={() => void open()}
      call={() =>
        topic.trim() || file ? void open(undefined, true) : setCalling(true)
      }
      retry={unloaded ? () => void refresh() : undefined}
      up={up}
      file={file}
      attached={attached}
      attach={attach}
      detach={() => {
        setAttached(null);
        setError("");
        focusComposer.current = true;
      }}
      openFile={() =>
        attached &&
        go({
          at: "source",
          id: attached.id,
          range: attached.range,
          from: "home",
        })
      }
      wanted={focusComposer}
    />
  );
}
