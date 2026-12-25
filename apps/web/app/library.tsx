import { useEffect, useRef, type RefObject } from "react";
import { ChevronRight, FileText, Image, Plus } from "lucide-react";
import type { Lang, Material } from "./api";
import { Oops } from "./frame";
import { fill, translator } from "./labels";
import {
  countLessons,
  countPages,
  isPhoto,
  isReading,
  lessonsOf,
  statusWords,
} from "./materials";
import { MenuButton, Shell, useDrawer, type Nav } from "./sidebar";
import { Lines } from "./viewer";

export function FileIcon({ mime, size = 22 }: { mime: string; size?: number }) {
  return isPhoto(mime) ? <Image size={size} /> : <FileText size={size} />;
}

/** Moves focus into a new page when its opener is gone. */
export function useArrival(target: RefObject<HTMLElement | null>) {
  useEffect(() => {
    if (document.activeElement === document.body)
      target.current?.focus({ preventScroll: true });
  }, [target]);
}

export function Offline({ lang }: { lang: Lang }) {
  const t = translator(lang);
  return (
    <Oops role="status">
      {t(
        "Offline practice only. New topics, voice and free-text grading need a Sarvam key.",
        "ऑफ़लाइन अभ्यास। नए विषय, आवाज़ और जाँच के लिए Sarvam कुंजी चाहिए।",
      )}
    </Oops>
  );
}

function MaterialRow({
  m,
  nav,
  lang,
  show,
}: {
  m: Material;
  nav: Nav;
  lang: Lang;
  show: (id: string) => void;
}) {
  const t = translator(lang);
  const lessons = lessonsOf(m.id, nav.me.courses).length;
  return (
    <li>
      <button className="file-row" onClick={() => show(m.id)}>
        <span className={"file" + (isReading(m) ? " reading" : "")}>
          <FileIcon mime={m.mime} />
        </span>
        <span className="grow-1">
          <b className="cut">{m.name}</b>
          <small className={m.status === "failed" ? "bad" : undefined}>
            {[
              statusWords(t, m),
              m.page_count && countPages(t, m.page_count),
              lessons && countLessons(t, lessons),
            ]
              .filter(Boolean)
              .join(" · ")}
          </small>
        </span>
        <ChevronRight size={18} />
      </button>
    </li>
  );
}

/** First use: one short exchange shows what a file is for. */
function Example({ lang }: { lang: Lang }) {
  const t = translator(lang);
  // The point is a question in one language about a page in another one.
  const own = lang === "en" ? "hi" : undefined;
  return (
    <figure className="example">
      <figcaption>{t("For example", "उदाहरण", "Example")}</figcaption>
      <div className="paper" lang="en">
        <small lang={lang === "mix" ? "hi-Latn" : lang}>
          {fill(t("Page {n}", "पेज {n}"), { n: 3 })}
        </small>
        <p>
          The Azul plot recovered in <mark>17 days</mark>.
        </p>
      </div>
      <p className="bubble" lang={own}>
        {own
          ? "आज़ूल वाले हिस्से को ठीक होने में कितने दिन लगे?"
          : t(
              "How many days did the Azul plot take to recover?",
              "आज़ूल वाले हिस्से को ठीक होने में कितने दिन लगे?",
              "Azul wale plot ko theek hone mein kitne din lage?",
            )}
      </p>
      <div className="say" lang={own}>
        <p>
          {own
            ? "17 दिन। इसका स्रोत पेज 3 है।"
            : t(
                "17 days. The source is page 3.",
                "17 दिन। इसका स्रोत पेज 3 है।",
                "17 din. Iska source page 3 hai.",
              )}
        </p>
      </div>
      <p className="soft small">
        {t(
          "Add a chapter or a photo of a page. Then ask about it, explain it back, and open the exact line behind each answer.",
          "कोई अध्याय या पेज की फ़ोटो जोड़ें। फिर सवाल पूछें, अपने शब्दों में समझाएँ, और हर जवाब के पीछे की असली पंक्ति खोलें।",
          "Koi chapter ya page ki photo jodein. Phir sawaal poochein, apne shabdon mein samjhayein, aur har jawab ke peeche ki asli line kholein.",
        )}
      </p>
    </figure>
  );
}

type Props = {
  nav: Nav;
  lang: Lang;
  /** The last request for the list failed. */
  failed: boolean;
  retry: () => void;
  add: () => void;
  show: (id: string) => void;
};

export function Library(props: Props) {
  return (
    <Shell nav={props.nav} lang={props.lang}>
      <Files {...props} />
    </Shell>
  );
}

function Files({ nav, lang, failed, retry, add, show }: Props) {
  const t = translator(lang);
  const list = nav.materials;
  const button = useRef<HTMLButtonElement>(null);
  useArrival(button);
  const adder = (
    <button className="btn" ref={button} disabled={!nav.me.ai} onClick={add}>
      <Plus size={20} />
      {t("Add material", "सामग्री जोड़ें", "Material jodein")}
    </button>
  );
  return (
    <main className="main" inert={useDrawer()}>
      <header className="head">
        <MenuButton lang={lang} />
        <span className="grow-1" />
      </header>
      <div className="page">
        <div className="col library">
          <div className="lib-top">
            <div>
              <h1>{t("Study materials", "पढ़ाई की सामग्री")}</h1>
              <p className="soft">
                {t(
                  "Learn from your own pages, in your language. Only you can see these files.",
                  "अपने पेजों से, अपनी भाषा में सीखें। ये फ़ाइलें केवल आप देख सकते हैं।",
                  "Apne pages se, apni language mein seekhein. Yeh files sirf aap dekh sakte hain.",
                )}
              </p>
            </div>
            {!!list?.length && adder}
          </div>
          <div className="alerts">
            {!nav.me.ai && <Offline lang={lang} />}
            {nav.error && (
              <Oops dismiss={nav.dismiss} label={t("Close", "बंद करें")}>
                {nav.error}
              </Oops>
            )}
            {failed && (
              <Oops
                action={
                  <button className="text" onClick={retry}>
                    {t("Try again", "फिर कोशिश करें", "Phir try karein")}
                  </button>
                }
              >
                {t(
                  "Your files did not load.",
                  "आपकी फ़ाइलें लोड नहीं हुईं।",
                  "Aapki files load nahi huin.",
                )}
              </Oops>
            )}
          </div>
          {list?.length ? (
            <ul className="files">
              {list.map((m) => (
                <MaterialRow key={m.id} {...{ m, nav, lang, show }} />
              ))}
            </ul>
          ) : list ? (
            <>
              <Example lang={lang} />
              {adder}
            </>
          ) : (
            !failed && (
              <div className="loading" role="status">
                <Lines />
                <span className="sr">{t("Loading…", "लोड हो रहा है…")}</span>
              </div>
            )
          )}
        </div>
      </div>
    </main>
  );
}
