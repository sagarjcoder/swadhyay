import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ChevronLeft, ChevronRight, FileText, X } from "lucide-react";
import type { Citation, Lang, MaterialRef } from "./api";
import { Grab, Oops, useTrap, useWide } from "./frame";
import { fill, translator, type Translator } from "./labels";
import { refWords, usePageText } from "./materials";

/** A page of the source, with the quotes to highlight on it. */
export type Spot = { page: number; quotes: string[] };

type Links = {
  lang: Lang;
  /** The language of the file, when it is known. */
  source?: string;
  show: (spot: Spot) => void;
};
const LinksContext = createContext<Links | null>(null);
export const SourceLinks = LinksContext.Provider;

/** Page links for verified quotes. Without a citation there is no link. */
export function Cites({
  list,
  quote = false,
}: {
  list?: (Citation | undefined)[];
  /** Also shows the first words of the quote. */
  quote?: boolean;
}) {
  const links = useContext(LinksContext);
  const cited = (list ?? []).filter((x): x is Citation => !!x);
  if (!links || !cited.length) return null;
  const t = translator(links.lang);
  // Two quotes on one page share one link.
  return (
    <div className="cites">
      {[...new Set(cited.map((x) => x.page))].map((page) => {
        const quotes = cited.filter((x) => x.page === page).map((x) => x.quote);
        return (
          <button
            key={page}
            type="button"
            className="cite"
            aria-haspopup="dialog"
            aria-label={fill(
              t(
                "Page {n}. Open the source",
                "पेज {n}। स्रोत खोलें",
                "Page {n}. Source kholein",
              ),
              { n: page },
            )}
            onClick={() => links.show({ page, quotes })}
          >
            <span>
              <FileText size={15} />
              {fill(t("Page {n}", "पेज {n}"), { n: page })}
            </span>
            {quote && (
              <q className="cut" lang={links.source}>
                {quotes[0]}
              </q>
            )}
          </button>
        );
      })}
    </div>
  );
}

/** The file and pages of a lesson, under its header. */
export function SourceBar({ material }: { material: MaterialRef }) {
  const links = useContext(LinksContext)!;
  const t = translator(links.lang);
  const pages = refWords(t, material);
  return (
    <div className="source-bar">
      <button
        type="button"
        aria-haspopup="dialog"
        aria-label={`${t("Source", "स्रोत")}: ${material.name}, ${pages}`}
        onClick={() => links.show({ page: material.first_page, quotes: [] })}
      >
        <FileText size={16} />
        <b className="cut">{material.name}</b>
        <span>{pages}</span>
      </button>
    </div>
  );
}

export function Lines() {
  return (
    <div className="lines" aria-hidden="true">
      {[1, 2, 3, 4, 5].map((n) => (
        <i key={n} />
      ))}
    </div>
  );
}

/** Finds the quotes in the page text. The page can break a line inside a quote. */
function highlight(text: string, quotes: string[]): ReactNode {
  const spans = quotes
    .map((quote) =>
      new RegExp(
        quote
          .normalize("NFC")
          .trim()
          .split(/\s+/)
          .map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
          .join("\\s+"),
      ).exec(text),
    )
    .filter((x) => !!x?.[0])
    .map((x) => [x!.index, x!.index + x![0].length])
    .sort((a, b) => a[0] - b[0]);
  const parts: ReactNode[] = [];
  let at = 0;
  for (const [from, to] of spans) {
    if (from < at) continue;
    parts.push(
      text.slice(at, from),
      <mark key={from}>{text.slice(from, to)}</mark>,
    );
    at = to;
  }
  return [...parts, text.slice(at)];
}

/** One page of the file. The text is not trusted, so it stays text. */
export function Paper({
  t,
  page,
  source,
  quotes = [],
}: {
  t: Translator;
  page: ReturnType<typeof usePageText>;
  source?: string;
  quotes?: string[];
}) {
  const text = useMemo(() => page.text?.normalize("NFC"), [page.text]);
  if (page.failed)
    return (
      <Oops
        action={
          <button type="button" className="text" onClick={page.retry}>
            {t("Try again", "फिर कोशिश करें", "Phir try karein")}
          </button>
        }
      >
        {t(
          "This page did not load.",
          "यह पेज लोड नहीं हुआ।",
          "Yeh page load nahi hua.",
        )}
      </Oops>
    );
  if (text === undefined)
    return (
      <div className="paper" aria-busy="true">
        <Lines />
      </div>
    );
  if (!text.trim())
    return (
      <div className="paper blank">
        <p>
          {t(
            "This page is blank, or no text was found on it.",
            "यह पेज खाली है या इस पर कोई टेक्स्ट नहीं मिला।",
            "Yeh page khaali hai ya ispar koi text nahi mila.",
          )}
        </p>
      </div>
    );
  return (
    <div className="paper" lang={source}>
      {highlight(text, quotes)}
    </div>
  );
}

export function Pager({
  t,
  page,
  total,
  turn,
}: {
  t: Translator;
  page: number;
  total: number;
  turn: (page: number) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // The first and the last page turn one button off. Keep the focus in the pager.
    if (document.activeElement === document.body && box.current?.dataset.used)
      box.current.querySelector<HTMLElement>("button:enabled")?.focus();
  }, [page]);
  if (total < 2) return null;
  const go = (next: number) => {
    box.current!.dataset.used = "true";
    turn(next);
  };
  return (
    <div className="pager" ref={box}>
      <button
        type="button"
        className="text"
        disabled={page === 1}
        aria-label={t("Previous page", "पिछला पेज", "Pichhla page")}
        onClick={() => go(page - 1)}
      >
        <ChevronLeft size={18} />
        <span>{t("Previous", "पिछला", "Pichhla")}</span>
      </button>
      <span role="status">
        {fill(t("Page {n} of {total}", "पेज {n} / {total}"), {
          n: page,
          total,
        })}
      </span>
      <button
        type="button"
        className="text"
        disabled={page === total}
        aria-label={t("Next page", "अगला पेज", "Agla page")}
        onClick={() => go(page + 1)}
      >
        <span>{t("Next", "अगला", "Agla")}</span>
        <ChevronRight size={18} />
      </button>
    </div>
  );
}

/** The page behind a link: a sheet on phones, and a side panel from 700px. From 1024px it is not modal. */
export function Viewer({
  material,
  spot,
  lang,
  source,
  close,
  expired,
}: {
  material: MaterialRef;
  spot: Spot;
  lang: Lang;
  source?: string;
  close: () => void;
  expired: () => void;
}) {
  const t = translator(lang);
  const modal = !useWide(1024);
  const box = useRef<HTMLElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const [page, setPage] = useState(spot.page);
  useEffect(() => setPage(spot.page), [spot]);
  const got = usePageText(material.id, page, expired);
  const quotes = page === spot.page ? spot.quotes : [];
  useTrap(true, box, close, ".icon", modal);
  useEffect(() => {
    box.current?.querySelector<HTMLElement>(".icon")?.focus();
  }, [spot]);
  useEffect(() => {
    // Once per loaded page. The clock of a call repaints this every second.
    const view = body.current;
    if (!view || got.text === undefined) return;
    const found = view.querySelector("mark");
    view.scrollTop = found ? found.offsetTop - view.clientHeight / 3 : 0;
  }, [got.text, page, spot]);
  return (
    <>
      {modal && <div className="scrim over shown" onClick={close} />}
      <aside
        ref={box}
        className="viewer"
        role="dialog"
        aria-modal={modal || undefined}
        aria-label={material.name}
      >
        <Grab close={close} />
        <div className="map-top">
          <div>
            <h2 className="cut">{material.name}</h2>
            <p className="soft small">
              {quotes.length
                ? t(
                    "The highlighted text is the source.",
                    "हाइलाइट किया गया टेक्स्ट स्रोत है।",
                    "Highlight kiya gaya text source hai.",
                  )
                : t(
                    "Text read from your file",
                    "आपकी फ़ाइल से पढ़ा गया टेक्स्ट",
                    "Aapki file se padha gaya text",
                  )}
            </p>
          </div>
          <button
            type="button"
            className="icon"
            onClick={close}
            aria-label={t("Close source", "स्रोत बंद करें", "Source band karein")}
          >
            <X size={20} />
          </button>
        </div>
        <div
          ref={body}
          className="view-body"
          tabIndex={0}
          role="region"
          aria-label={fill(
            t("Text of page {n}", "पेज {n} का टेक्स्ट", "Page {n} ka text"),
            { n: page },
          )}
        >
          <Paper t={t} page={got} source={source} quotes={quotes} />
        </div>
        <Pager
          t={t}
          page={page}
          total={material.page_count}
          turn={setPage}
        />
      </aside>
    </>
  );
}
