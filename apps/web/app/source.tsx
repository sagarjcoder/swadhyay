import { useRef, useState } from "react";
import {
  ArrowLeft,
  Camera,
  Check,
  CircleAlert,
  Trash2,
  Upload,
} from "lucide-react";
import type { Lang, Material } from "./api";
import { Confirm, Oops, useMedia } from "./frame";
import { day, fill, translator, type Translator } from "./labels";
import { FileIcon, Offline, useArrival } from "./library";
import {
  countPages,
  failure,
  isPhoto,
  isReading,
  lessonsOf,
  sourceLang,
  sourceName,
  statusWords,
  usePageText,
  type Range,
} from "./materials";
import { LessonRow, Shell, useDrawer, type Nav } from "./sidebar";
import { CAMERA } from "./upload";
import { Lines, Pager, Paper } from "./viewer";

/** What happened when the learner removed a file. */
export type Removal = "gone" | "linked" | "failed";

type Props = {
  nav: Nav;
  lang: Lang;
  m: Material;
  /** Undefined means the whole file. */
  range?: Range;
  setRange: (range?: Range) => void;
  /** This upload matched a file that was already here. */
  known: boolean;
  back: () => void;
  use: () => void;
  add: (camera?: boolean) => void;
  remove: (withLessons: boolean) => Promise<Removal>;
  /** Reloads the lessons, so the learner sees all that a removal deletes. */
  refresh: () => Promise<void>;
  expired: () => void;
};

export function Source(props: Props) {
  return (
    <Shell nav={props.nav} lang={props.lang}>
      <Detail key={props.m.id} {...props} />
    </Shell>
  );
}

/** One file: its text, the pages to study, and the lessons that use it. */
function Detail(props: Props) {
  const { nav, lang, m, known, back, add, remove, refresh } = props;
  const t = translator(lang);
  const top = useRef<HTMLButtonElement>(null);
  useArrival(top);
  const [asking, setAsking] = useState<"file" | "linked" | null>(null);
  const lessons = lessonsOf(m.id, nav.me.courses);
  const ready = m.status === "ready";
  const facts = [
    // A failed file shows its reason below.
    ready
      ? countPages(t, m.page_count!)
      : m.status !== "failed" && statusWords(t, m),
    sourceName(m),
    fill(t("Added {date}", "{date} को जोड़ा गया", "Added {date}"), {
      date: day(lang, m.created),
    }),
  ];
  async function run(withLessons: boolean) {
    const result = await remove(withLessons);
    if (result === "linked") {
      await refresh();
      setAsking("linked");
    } else if (result === "failed")
      return t(
        "Couldn’t remove this file. Please try again.",
        "यह फ़ाइल नहीं हटी। फिर कोशिश करें।",
        "Yeh file nahi hati. Phir try karein.",
      );
  }
  return (
    <main className="main" inert={useDrawer()}>
      <header className="head">
        <button
          ref={top}
          className="icon"
          onClick={back}
          aria-label={t("Back", "पीछे")}
        >
          <ArrowLeft size={22} />
        </button>
        <span className="grow-1" />
      </header>
      <div className="page">
        <div className={"col source" + (ready ? "" : " solo")}>
          <div className="src-head">
            <div className="src-top">
              <span className="file">
                <FileIcon mime={m.mime} />
              </span>
              <div className="grow-1">
                <h1>{m.name}</h1>
                <p className="soft small">{facts.filter(Boolean).join(" · ")}</p>
              </div>
            </div>
            {known && (
              <p className="tick" role="status">
                <Check size={20} />
                {t(
                  "You already added this file, so here is your saved copy.",
                  "यह फ़ाइल आप पहले ही जोड़ चुके हैं, इसलिए सहेजी हुई कॉपी खोली है।",
                  "Yeh file aap pehle hi add kar chuke hain, isliye saved copy kholi hai.",
                )}
              </p>
            )}
            <div className="alerts">
              {!nav.me.ai && <Offline lang={lang} />}
              {nav.error && (
                <Oops dismiss={nav.dismiss} label={t("Close", "बंद करें")}>
                  {nav.error}
                </Oops>
              )}
            </div>
          </div>
          {ready ? <Ready {...props} t={t} /> : <Waiting {...{ t, m, add }} ai={nav.me.ai} />}
          <section className="links">
            {!!lessons.length && (
              <>
                <h2>
                  {t("Lessons from this file", "इस फ़ाइल के पाठ", "Is file ke lessons")}
                </h2>
                {lessons.map((course) => (
                  <LessonRow
                    key={course.id}
                    course={course}
                    nav={nav}
                    lang={lang}
                  />
                ))}
              </>
            )}
            <div className="rows">
              {ready && (
                <button disabled={!nav.me.ai} onClick={() => add()}>
                  <Upload size={20} />
                  <span>
                    {t(
                      "Text wrong or missing? Upload a clearer copy",
                      "टेक्स्ट ग़लत या अधूरा है? साफ़ कॉपी अपलोड करें",
                      "Text galat ya adhoora hai? Saaf copy upload karein",
                    )}
                  </span>
                </button>
              )}
              {!isReading(m) && (
                <button
                  className="risk"
                  onClick={() => {
                    setAsking(lessons.length ? "linked" : "file");
                    void refresh();
                  }}
                >
                  <Trash2 size={20} />
                  {t(
                    "Remove from library",
                    "लाइब्रेरी से हटाएँ",
                    "Library se hatayein",
                  )}
                </button>
              )}
            </div>
          </section>
        </div>
      </div>
      {asking === "file" && (
        <Confirm
          key="file"
          lang={lang}
          title={t("Remove this file?", "यह फ़ाइल हटाएँ?", "Yeh file hatayein?")}
          body={fill(
            t(
              "{file} and its extracted text will be removed from your library.",
              "{file} और उससे निकाला गया टेक्स्ट आपकी लाइब्रेरी से हट जाएगा।",
              "{file} aur usse nikala gaya text aapki library se hat jayega.",
            ),
            { file: m.name },
          )}
          yes={t("Remove file", "फ़ाइल हटाएँ", "File hatayein")}
          run={() => run(false)}
          // After a 409 the second question replaces this one.
          close={() => setAsking((now) => (now === "file" ? null : now))}
        />
      )}
      {asking === "linked" && (
        <Confirm
          key="linked"
          lang={lang}
          title={
            lessons.length === 1
              ? t(
                  "This also deletes 1 lesson",
                  "इससे 1 पाठ भी हट जाएगा",
                  "Isse 1 lesson bhi delete hoga",
                )
              : fill(
                  t(
                    "This also deletes {n} lessons",
                    "इससे {n} पाठ भी हट जाएँगे",
                    "Isse {n} lessons bhi delete honge",
                  ),
                  { n: lessons.length },
                )
          }
          body={
            <>
              <p>
                {fill(
                  t(
                    "Lessons made from {file} are deleted with their progress. You cannot undo this.",
                    "{file} से बने पाठ और उनकी प्रगति भी हट जाएगी। इसे वापस नहीं लाया जा सकता।",
                    "{file} se bane lessons aur unki progress bhi delete ho jayegi. Ise undo nahi kiya ja sakta.",
                  ),
                  { file: m.name },
                )}
              </p>
              <ul className="doomed">
                {lessons.map((course) => (
                  <li key={course.id}>{course.title}</li>
                ))}
              </ul>
            </>
          }
          yes={
            lessons.length === 1
              ? t(
                  "Delete file and 1 lesson",
                  "फ़ाइल और 1 पाठ हटाएँ",
                  "File aur 1 lesson delete karein",
                )
              : fill(
                  t(
                    "Delete file and {n} lessons",
                    "फ़ाइल और {n} पाठ हटाएँ",
                    "File aur {n} lessons delete karein",
                  ),
                  { n: lessons.length },
                )
          }
          run={() => run(true)}
          close={() => setAsking(null)}
        />
      )}
    </main>
  );
}

/** Queued, being read, or failed. */
function Waiting({
  t,
  m,
  ai,
  add,
}: {
  t: Translator;
  m: Material;
  ai: boolean;
  add: Props["add"];
}) {
  const again = useMedia(CAMERA) && isPhoto(m.mime);
  const failed = m.status === "failed";
  const [title, advice] = failed
    ? failure(t, m.error)
    : m.status === "queued"
      ? [
          statusWords(t, m),
          t(
            "Your file is uploaded and will be read next. You can leave this page and come back.",
            "आपकी फ़ाइल अपलोड हो गई है और अब पढ़ी जाएगी। आप यह पेज छोड़कर बाद में लौट सकते हैं।",
            "Aapki file upload ho gayi hai aur ab padhi jayegi. Aap yeh page chhodkar baad mein laut sakte hain.",
          ),
        ]
      : [
          t(
            "Reading the pages",
            "पेज पढ़े जा रहे हैं",
            "Pages padhe ja rahe hain",
          ),
          t(
            "Longer files take a few minutes. You can leave this page and come back.",
            "लंबी फ़ाइलों में कुछ मिनट लगते हैं। आप यह पेज छोड़कर बाद में लौट सकते हैं।",
            "Lambi files mein kuch minute lagte hain. Aap yeh page chhodkar baad mein laut sakte hain.",
          ),
        ];
  return (
    <section className="state" role="status">
      {failed ? (
        <span className="file bad">
          <CircleAlert size={24} />
        </span>
      ) : (
        <div className={"scan " + m.status}>
          <Lines />
        </div>
      )}
      <h2>{title}</h2>
      <p className="soft">{advice}</p>
      {failed && (
        <div className="acts">
          {again && (
            <button className="btn" disabled={!ai} onClick={() => add(true)}>
              <Camera size={18} />
              {t("Take another photo", "दूसरी फ़ोटो लें", "Doosri photo lein")}
            </button>
          )}
          <button
            className={"btn" + (again ? " calm" : "")}
            disabled={!ai}
            onClick={() => add()}
          >
            {t("Choose another file", "दूसरी फ़ाइल चुनें", "Doosri file chunein")}
          </button>
        </div>
      )}
    </section>
  );
}

/** The text of the file and the pages to study. */
function Ready({ t, nav, m, range, setRange, use, expired }: Props & { t: Translator }) {
  const total = m.page_count!;
  const { first, last } = range ?? { first: 1, last: total };
  const whole = first === 1 && last === total;
  const [page, setPage] = useState(first);
  const text = usePageText(m.id, page, expired);
  const pages = Array.from({ length: total }, (_, i) => i + 1);
  const empty = pages
    .slice(first - 1, last)
    .every((n) => m.blank_pages.includes(n));
  /** Keeps the range in order, and shows the page that was chosen. */
  function choose(next: Range) {
    setRange(next.first === 1 && next.last === total ? undefined : next);
  }
  const options = pages.map((n) => (
    <option key={n} value={n}>
      {n}
    </option>
  ));
  return (
    <>
      <section className="reader">
        <Paper t={t} page={text} source={sourceLang(m)} />
        <Pager t={t} page={page} total={total} turn={setPage} />
      </section>
      {total > 1 && (
        <section className="range">
          <h2>{t("Pages to study", "पढ़ने के पेज", "Padhne ke pages")}</h2>
          <div className="pair even">
            <label className="field">
              {t("From page", "पेज से", "Page se")}
              <select
                value={first}
                onChange={(event) => {
                  const n = Number(event.target.value);
                  choose({ first: n, last: Math.max(n, last) });
                  setPage(n);
                }}
              >
                {options}
              </select>
            </label>
            <label className="field">
              {t("To page", "पेज तक", "Page tak")}
              <select
                value={last}
                onChange={(event) => {
                  const n = Number(event.target.value);
                  choose({ first: Math.min(n, first), last: n });
                  setPage(n);
                }}
              >
                {options}
              </select>
            </label>
          </div>
          <p className="hint" role="status">
            {empty ? (
              t(
                "These pages have no text. Include a page with text.",
                "इन पेजों में टेक्स्ट नहीं है। टेक्स्ट वाला पेज भी चुनें।",
                "In pages mein text nahi hai. Text wala page bhi chunein.",
              )
            ) : whole ? (
              t(
                "The whole document is selected.",
                "पूरा दस्तावेज़ चुना गया है।",
                "Poora document chuna gaya hai.",
              )
            ) : (
              <button
                type="button"
                className="text brand"
                onClick={(event) => {
                  // This button goes away. The focus moves to the first page menu.
                  event.currentTarget
                    .closest("section")
                    ?.querySelector("select")
                    ?.focus();
                  setRange(undefined);
                }}
              >
                {t(
                  "Use the whole document",
                  "पूरा दस्तावेज़ लें",
                  "Poora document lein",
                )}
              </button>
            )}
          </p>
        </section>
      )}
      <div className="go">
        <button
          className="btn wide"
          disabled={empty || !nav.me.ai || !!nav.busy}
          onClick={use}
        >
          {total === 1
            ? t(
                "Start a lesson from this page",
                "इस पेज से पाठ शुरू करें",
                "Is page se lesson shuru karein",
              )
            : whole
              ? t(
                  "Start a lesson from this file",
                  "इस फ़ाइल से पाठ शुरू करें",
                  "Is file se lesson shuru karein",
                )
              : first === last
                ? fill(
                    t(
                      "Start a lesson from page {n}",
                      "पेज {n} से पाठ शुरू करें",
                      "Page {n} se lesson shuru karein",
                    ),
                    { n: first },
                  )
                : fill(
                    t(
                      "Start a lesson from pages {first}–{last}",
                      "पेज {first}–{last} से पाठ शुरू करें",
                      "Pages {first}–{last} se lesson shuru karein",
                    ),
                    { first, last },
                  )}
        </button>
      </div>
    </>
  );
}
