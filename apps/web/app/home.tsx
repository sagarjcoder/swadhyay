import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { ArrowRight } from "lucide-react";
import { api, type Lang, type Material, type Reminder } from "./api";
import { Brand } from "./art";
import { Composer } from "./composer";
import { Oops } from "./frame";
import { fill, isDue, translator, type Mode } from "./labels";
import { reminderCourse } from "./progress";
import { Offline } from "./library";
import type { Attached } from "./materials";
import { LessonRow, MenuButton, Shell, useDrawer, type Nav } from "./sidebar";
import { Spark, courseLevels } from "./spark";
import { AttachButton, Attachment, type Uploads } from "./upload";

type Props = {
  nav: Nav;
  lang: Lang;
  setLang: (lang: Lang) => void;
  mode: Mode;
  setMode: (mode: Mode) => void;
  topic: string;
  setTopic: (topic: string) => void;
  start: () => void;
  call: () => void;
  /** Set when the last load of the account failed. */
  retry?: () => void;
  up: Uploads;
  /** The attached file and the pages to study. */
  file?: Material;
  attached: Attached | null;
  attach: (id: string) => void;
  detach: () => void;
  /** Opens the attached file, where the learner picks pages. */
  openFile: () => void;
  /** True when the next paint moves the focus to the composer. */
  wanted: RefObject<boolean>;
};

export function Home(props: Props) {
  return (
    <Shell nav={props.nav} lang={props.lang}>
      <Start {...props} />
    </Shell>
  );
}

function Main({ children }: { children: ReactNode }) {
  return (
    <main className="main home" inert={useDrawer()}>
      {children}
    </main>
  );
}

function Start({
  nav,
  lang,
  setLang,
  mode,
  setMode,
  topic,
  setTopic,
  start,
  call,
  retry,
  up,
  file,
  attached,
  attach,
  detach,
  openFile,
  wanted,
}: Props) {
  const t = translator(lang);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (!wanted.current) return;
    wanted.current = false;
    input.current?.focus({ preventScroll: true });
  });
  const { me } = nav;
  const name = me.profile.name;
  const [notice, setNotice] = useState(me.reminder);
  useEffect(() => {
    setNotice(me.reminder);
    if (!me.profile.review_reminders) return;
    let active = true;
    let pending = false;
    async function refresh() {
      if (document.hidden || pending) return;
      pending = true;
      try {
        const next = await api<Reminder | null>("me/reminder");
        if (active) setNotice(next);
      } catch {
        // The regular due card still works offline.
        if (active) setNotice(null);
      } finally {
        pending = false;
      }
    }
    const timer = window.setInterval(refresh, 60_000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      active = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [me.reminder, me.profile.review_reminders]);
  const reminded = reminderCourse(me, notice);
  const due =
    reminded || me.courses.find((c) => Object.values(c.stats).some(isDue));
  const count = due ? Object.values(due.stats).filter(isDue).length : 0;
  const others = me.courses.filter((c) => c !== due).slice(0, 3);
  // The second idea has a short label, but it sends the full question.
  const skills = t(
    "How do skills differ from normal instructions to an LLM?",
    "How do skills differ from normal instructions to an LLM?",
  );
  const ideas: { label: string; topic?: string }[] = file
    ? [
        {
          label: t(
            "Explain the main ideas",
            "मुख्य बातें समझाएँ",
            "Main ideas samjhayein",
          ),
        },
        {
          label: t(
            "Quiz me on these pages",
            "इन पेजों पर सवाल पूछें",
            "In pages par quiz lein",
          ),
        },
      ]
    : [
        { label: t("Newton’s third law", "न्यूटन का तीसरा नियम") },
        {
          label: t("LLM skills vs. prompts", "LLM स्किल और प्रॉम्प्ट"),
          topic: skills,
        },
        {
          label: t(
            "How does compound interest work?",
            "चक्रवृद्धि ब्याज कैसे काम करता है?",
          ),
        },
      ];
  const unusable = !!attached && (file?.status !== "ready" || !me.ai);
  const placeholder = file
    ? t(
        "Ask about it, or just start",
        "इसके बारे में पूछें, या सीधे शुरू करें",
        "Iske baare mein poochein, ya seedhe start karein",
      )
    : {
        guide: t(
          "Ask a question or type a topic…",
          "सवाल या विषय लिखें…",
          "Sawaal ya topic likhein…",
        ),
        student: t(
          "What will you teach me?",
          "आप मुझे क्या सिखाएँगे?",
          "Aap mujhe kya sikhayenge?",
        ),
        quick: t(
          "What do you want to know?",
          "आप क्या जानना चाहते हैं?",
          "Aap kya jaanna chahte hain?",
        ),
      }[mode];
  return (
    <Main>
      <header className="head">
        <MenuButton lang={lang} />
        {!nav.folded && (
          <span className="only-narrow">
            <Brand lang={lang} />
          </span>
        )}
        <span className="grow-1" />
        <button
          className="icon only-narrow"
          onClick={nav.account}
          disabled={!!nav.busy}
          aria-label={t("Your account", "आपका खाता")}
        >
          <span className="avatar">{name[0]}</span>
        </button>
      </header>
      <div className="scroll">
        <div className="greet">
          {me.courses.length ? (
            <h1>
              {fill(
                t(
                  "What are you curious about, {name}?",
                  "आज क्या सीखना है, {name}?",
                  "Aaj kya seekhna hai, {name}?",
                ),
                { name },
              )}
            </h1>
          ) : (
            <div className="first">
              <Spark levels={[5, 4, 3, 1]} size={104} />
              <h1>
                {fill(
                  t(
                    "Welcome, {name}. What do you want to understand?",
                    "स्वागत है, {name}। आप क्या समझना चाहते हैं?",
                    "Welcome, {name}. Aap kya samajhna chahte hain?",
                  ),
                  { name },
                )}
              </h1>
              <p>
                {t(
                  "Pick a topic and explain what you know. Each lesson has four skills, and the star fills in as you explain them.",
                  "विषय चुनें और जो जानते हैं वह समझाएँ। हर पाठ में चार कौशल हैं। समझाने पर यह तारा भरता जाता है।",
                  "Topic chunein aur jo jaante hain woh samjhayein. Har lesson mein chaar skills hain. Samjhane par yeh star bharta jaata hai.",
                )}
              </p>
            </div>
          )}
        </div>
        <div className="extras">
          {due && (
            <button
              className="due-card"
              disabled={!!nav.busy && nav.busy !== due.id}
              onClick={() => nav.open(due)}
            >
              <Spark
                levels={courseLevels(due)}
                size={64}
                busy={nav.busy === due.id}
              />
              <span className="grow-1">
                <b>
                  {reminded && (
                    <>{t("Review reminder", "दोहराने की याद", "Review reminder")} · </>
                  )}
                  {count === 1
                    ? t(
                        "One idea to recall today",
                        "आज एक बात याद करें",
                        "Aaj ek idea yaad karein",
                      )
                    : fill(
                        t(
                          "{n} ideas to recall today",
                          "आज {n} बातें याद करें",
                          "Aaj {n} ideas yaad karein",
                        ),
                        { n: count },
                      )}
                </b>
                <span>{due.title}</span>
              </span>
              <ArrowRight size={22} />
            </button>
          )}
          {!!others.length && (
            <section className="recent">
              <h2>{t("Your lessons", "आपके पाठ")}</h2>
              {others.map((course) => (
                <LessonRow
                  key={course.id}
                  course={course}
                  nav={nav}
                  lang={lang}
                />
              ))}
            </section>
          )}
        </div>
      </div>
      <div className="dock">
        {nav.error && (
          <Oops
            dismiss={retry ? undefined : nav.dismiss}
            label={t("Close", "बंद करें")}
            action={
              retry && (
                <button className="text" onClick={retry}>
                  {t("Try again", "फिर कोशिश करें", "Phir try karein")}
                </button>
              )
            }
          >
            {nav.error}
          </Oops>
        )}
        {!me.ai && <Offline lang={lang} />}
        <div className="chips">
          {ideas.map((idea) => (
            <button
              key={idea.label}
              className="chip"
              disabled={!!nav.busy}
              onClick={() => {
                setTopic(idea.topic ?? idea.label);
                input.current?.focus();
              }}
            >
              {idea.label}
            </button>
          ))}
        </div>
        <Composer
          lang={lang}
          setLang={setLang}
          mode={mode}
          modes={["guide", "student", "quick"]}
          setMode={setMode}
          value={topic}
          change={setTopic}
          submit={start}
          busy={!!nav.busy}
          min={2}
          limit={500}
          label={t("Topic", "विषय")}
          placeholder={placeholder}
          send={t("Start", "शुरू करें")}
          input={input}
          attached={!!file}
          blocked={unusable}
          clip={
            <AttachButton
              lang={lang}
              list={nav.materials ?? []}
              ai={me.ai}
              disabled={!!nav.busy}
              up={up}
              attach={attach}
              library={nav.library}
            />
          }
          call={
            me.ai &&
            !nav.busy &&
            !unusable &&
            (file || topic.trim().length !== 1)
              ? call
              : undefined
          }
        >
          {file && attached && (
            <Attachment
              lang={lang}
              m={file}
              attached={attached}
              open={openFile}
              detach={detach}
            />
          )}
        </Composer>
      </div>
    </Main>
  );
}
