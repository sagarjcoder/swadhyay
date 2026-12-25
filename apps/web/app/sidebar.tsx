import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  Library,
  Menu as MenuIcon,
  PanelLeft,
  Plus,
  Trash2,
} from "lucide-react";
import type { Account, Course, Lang, Material } from "./api";
import { Brand } from "./art";
import { Confirm, Frame, useTrap, useWide } from "./frame";
import { fill, isDue, translator } from "./labels";
import { isReading } from "./materials";
import { Spark, courseLevels } from "./spark";

/** Account-wide state and moves. page.tsx owns them, and every signed-in screen gets them. */
export type Nav = {
  me: Account;
  busy: string;
  error: string;
  dismiss: () => void;
  folded: boolean;
  fold: () => void;
  open: (course: Course) => void;
  remove: (course: Course) => Promise<string | void>;
  home: () => void;
  account: () => void;
  /** Null until the list arrives. */
  materials: Material[] | null;
  /** Opens Study materials. */
  library: () => void;
  /** Study materials, or one of its files, is open. */
  inLibrary: boolean;
  /** News for screen readers, such as a file that is ready. */
  news: string;
  /** The upload sheet, when it is open. */
  sheet: ReactNode;
};

const ShellContext = createContext({ drawer: false, toggle: () => {} });
export const useDrawer = () => useContext(ShellContext).drawer;

export function MenuButton({ lang }: { lang: Lang }) {
  const t = translator(lang);
  const { drawer, toggle } = useContext(ShellContext);
  return (
    <button
      className="icon only-narrow"
      onClick={toggle}
      aria-label={t("Lessons", "पाठ")}
      aria-expanded={drawer}
    >
      <MenuIcon size={22} />
    </button>
  );
}

export function LessonRow({
  course,
  nav,
  lang,
  current = false,
}: {
  course: Course;
  nav: Nav;
  lang: Lang;
  current?: boolean;
}) {
  const t = translator(lang);
  const [asking, setAsking] = useState(false);
  const due = Object.values(course.stats).some(isDue);
  return (
    <div className={"lesson-row" + (current ? " on" : "")}>
      <button
        disabled={!!nav.busy && nav.busy !== course.id}
        aria-current={current || undefined}
        onClick={() => nav.open(course)}
      >
        <Spark
          levels={courseLevels(course)}
          size={32}
          busy={nav.busy === course.id}
        />
        <span>
          <b className="cut">{course.title}</b>
          <small className={due ? "due" : undefined}>
            {due
              ? t("Review due", "दोहराने का समय")
              : course.ended
                ? t("View recap", "सारांश देखें")
                : course.placing
                  ? t("Starting check", "शुरुआती जाँच")
                  : t("Practice", "अभ्यास")}
            {course.material && " · " + course.material.name}
          </small>
        </span>
      </button>
      <button
        className="icon"
        disabled={!!nav.busy}
        onClick={() => setAsking(true)}
        aria-label={t("Delete lesson", "पाठ हटाएँ") + ": " + course.title}
      >
        <Trash2 size={18} />
      </button>
      {asking && (
        <Confirm
          lang={lang}
          title={course.title}
          body={[
            t("Delete this course and its history?", "पाठ और उसका इतिहास हटाएँ?"),
            course.material &&
              fill(
                t(
                  "{file} stays in Study materials.",
                  "{file} पढ़ाई की सामग्री में बनी रहेगी।",
                  "{file} Study materials mein rahegi.",
                ),
                { file: course.material.name },
              ),
          ]
            .filter(Boolean)
            .join(" ")}
          yes={t("Delete lesson", "पाठ हटाएँ")}
          run={() => nav.remove(course)}
          close={() => setAsking(false)}
        />
      )}
    </div>
  );
}

/** The app frame with the lesson list. The list is a drawer on phones and a column on wide screens. */
export function Shell({
  nav,
  lang,
  current,
  map = false,
  children,
}: {
  nav: Nav;
  lang: Lang;
  current?: string;
  map?: boolean;
  children: ReactNode;
}) {
  const t = translator(lang);
  const wide = useWide(map ? 1280 : 900);
  const [open, setOpen] = useState(false);
  const drawer = open && !wide;
  const close = () => setOpen(false);
  const box = useRef<HTMLElement>(null);
  useTrap(drawer, box, close, ".new");
  useEffect(() => {
    if (wide || nav.error) setOpen(false);
  }, [wide, nav.error]);
  const reading = (nav.materials ?? []).filter(isReading).length;
  const courses = nav.me.courses.map((course) => ({
    course,
    due: Object.values(course.stats).some(isDue),
  }));
  const groups = [
    {
      title: t("Review due", "दोहराने का समय"),
      rows: courses.filter((x) => x.due),
    },
    {
      title: t("Your lessons", "आपके पाठ"),
      rows: courses.filter((x) => !x.due),
    },
  ].filter((group) => group.rows.length);
  return (
    <Frame lang={lang}>
      <ShellContext.Provider
        value={{ drawer, toggle: () => (wide ? nav.fold() : setOpen(true)) }}
      >
        <div
          className={
            "shell" + (map ? " has-map" : "") + (nav.folded ? " folded" : "")
          }
        >
          <nav
            ref={box}
            className={"side" + (drawer ? " open" : "")}
            aria-label={t("Lessons", "पाठ")}
          >
            <div className="side-top">
              <Brand lang={lang} />
              <button
                className="icon"
                onClick={() => (wide ? nav.fold() : close())}
                aria-label={t("Close", "बंद करें")}
              >
                <PanelLeft size={20} />
              </button>
            </div>
            <button className="new" disabled={!!nav.busy} onClick={nav.home}>
              <Plus size={20} />
              {t("New lesson", "नया पाठ", "Naya lesson")}
            </button>
            <button
              className="new nav"
              disabled={!!nav.busy}
              aria-current={nav.inLibrary ? "page" : undefined}
              onClick={() => {
                close();
                nav.library();
              }}
            >
              <Library size={20} />
              <span>
                {t("Study materials", "पढ़ाई की सामग्री")}
                {!!reading && (
                  <small>
                    {fill(t("Reading {n}", "{n} जारी"), { n: reading })}
                  </small>
                )}
              </span>
            </button>
            <div className="list">
              {groups.map((group) => (
                <section key={group.title}>
                  <h2>{group.title}</h2>
                  {group.rows.map(({ course }) => (
                    <LessonRow
                      key={course.id}
                      course={course}
                      lang={lang}
                      current={course.id === current}
                      nav={{
                        ...nav,
                        open: (next) =>
                          next.id === current ? close() : nav.open(next),
                      }}
                    />
                  ))}
                </section>
              ))}
              {!courses.length && (
                <p className="soft small none">
                  {t(
                    "Your first lesson and review dates will appear here.",
                    "यहाँ आपके पाठ और दोहराने की तारीखें दिखेंगी।",
                  )}
                </p>
              )}
            </div>
            <button className="who" disabled={!!nav.busy} onClick={nav.account}>
              <span className="avatar">{nav.me.profile.name[0]}</span>
              <span className="cut grow-1">{nav.me.profile.name}</span>
            </button>
          </nav>
          {children}
        </div>
        <div className={"scrim" + (drawer ? " on" : "")} onClick={close} />
        {nav.sheet}
        <p className="sr" role="status">
          {nav.news}
        </p>
      </ShellContext.Provider>
    </Frame>
  );
}
