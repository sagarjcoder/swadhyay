import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  ArrowRight,
  Camera,
  ChevronDown,
  FileText,
  Library,
  Paperclip,
  Upload as UploadIcon,
  X,
} from "lucide-react";
import { ApiError, type Lang, type Material } from "./api";
import { Menu, Oops, Portal, useMedia, useTrap } from "./frame";
import { fill, translator } from "./labels";
import { languageCodes, languages } from "./languages";
import { uploadBytes, uploadMiB } from "./upload-limit";
import { FileIcon } from "./library";
import {
  countPages,
  rangeWords,
  sendFile,
  statusWords,
  uploadError,
  type Attached,
} from "./materials";

/** Phones and tablets, where the file picker can open the camera. */
export const CAMERA = "(pointer: coarse)";
const KINDS: Record<string, RegExp> = {
  "application/pdf": /\.pdf$/i,
  "image/png": /\.png$/i,
  "image/jpeg": /\.jpe?g$/i,
};

type Draft = {
  file: File | null;
  language: string;
  writing: string;
  sending: boolean;
  /** An HTTP status. 0 means no answer, and null means no error. */
  error: number | null;
};
const EMPTY: Draft = {
  file: null,
  language: "auto",
  writing: "mixed",
  sending: false,
  error: null,
};

/** The server checks the type and the size again. */
function check(file: File) {
  if (!KINDS[file.type]?.test(file.name) || !file.size) return 415;
  return file.size > uploadBytes ? 413 : null;
}

/** Opens the file picker of the operating system, or the camera on a phone. */
function chooseFile(camera: boolean, picked: (file: File) => void) {
  const input = document.createElement("input");
  input.type = "file";
  input.hidden = true;
  if (camera) {
    input.accept = "image/*";
    input.capture = "environment";
  } else
    input.accept = [
      ".pdf,.png,.jpg,.jpeg",
      ...Object.keys(KINDS),
    ].join();
  input.onchange = () => {
    const file = input.files?.[0];
    input.remove();
    if (file) picked(file);
  };
  input.oncancel = () => input.remove();
  // Safari needs the input in the document.
  document.body.append(input);
  input.click();
}

/** The chosen file and its upload. It lives in page.tsx, so it survives a new sign-in. */
export function useUpload({
  done,
  expired,
  cancelled,
}: {
  done: (m: Material) => void;
  expired: () => void;
  /** The server can have the file already, so the caller reloads the list. */
  cancelled: () => void;
}) {
  const [draft, setDraft] = useState<Draft | null>(null);
  const request = useRef<AbortController | null>(null);
  const change = (next: Partial<Draft>) =>
    setDraft((old) => ({ ...(old ?? EMPTY), ...next }));
  function pick(file: File) {
    if (!request.current) change({ file, error: check(file) });
  }
  function close() {
    const sending = request.current;
    request.current = null;
    setDraft(null);
    if (sending) {
      sending.abort();
      cancelled();
    }
  }
  async function send() {
    if (!draft?.file || request.current) return;
    const mine = new AbortController();
    request.current = mine;
    change({ sending: true, error: null });
    try {
      const m = await sendFile(
        draft.file,
        draft.language,
        draft.writing,
        mine.signal,
      );
      if (request.current !== mine) return;
      request.current = null;
      setDraft(null);
      done(m);
    } catch (e) {
      if (request.current !== mine) return;
      request.current = null;
      const status = e instanceof ApiError ? e.status : 0;
      change({ sending: false, error: status === 401 ? null : status });
      if (status === 401) expired();
    }
  }
  return {
    draft,
    change,
    pick,
    send,
    close,
    open: () => setDraft(EMPTY),
    choose: (camera = false) => chooseFile(camera, pick),
  };
}
export type Uploads = ReturnType<typeof useUpload>;

/** Accepts a dropped file while `on` is true. Elsewhere, a drop must not replace the page. */
export function useDrop(on: boolean, dropped: (file: File) => void) {
  const latest = useRef({ on, dropped });
  useEffect(() => {
    latest.current = { on, dropped };
  });
  useEffect(() => {
    function drag(event: DragEvent) {
      if (!event.dataTransfer?.types.includes("Files")) return;
      event.preventDefault();
      const free =
        latest.current.on && !document.querySelector(".dialog:not(.upload)");
      document
        .querySelector(".app")
        ?.toggleAttribute("data-drop", event.type === "dragover" && free);
      const file = event.dataTransfer.files[0];
      if (event.type === "drop" && free && file) latest.current.dropped(file);
    }
    const kinds = ["dragover", "dragleave", "drop"] as const;
    for (const kind of kinds) addEventListener(kind, drag);
    return () => {
      for (const kind of kinds) removeEventListener(kind, drag);
    };
  }, []);
}

const size = (bytes: number) =>
  bytes < 1e6
    ? Math.max(1, Math.round(bytes / 1e3)) + " KB"
    : (bytes / 1e6).toFixed(1) + " MB";

/** Choose one file, then upload it. */
export function Upload({ lang, up }: { lang: Lang; up: Uploads }) {
  const t = translator(lang);
  const box = useRef<HTMLFormElement>(null);
  const camera = useMedia(CAMERA);
  const { file, language, writing, sending, error } = up.draft!;
  useTrap(true, box, up.close, ".drop .btn, .acts .btn");
  useEffect(() => {
    // A chosen file, a new error and the start of the upload each replace the main button.
    box.current
      ?.querySelector<HTMLElement>(".drop .btn, .acts .btn")
      ?.focus({ preventScroll: true });
  }, [file, error, sending]);
  const wrong = error === 413 || error === 415;
  const field = (
    label: string,
    name: "language" | "writing",
    value: string,
    options: [string, string][],
  ) => (
    <label className="field">
      {label}
      <select
        value={value}
        disabled={sending}
        onChange={(event) => up.change({ [name]: event.target.value })}
      >
        {options.map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <Portal>
      <div className="scrim top shown" onClick={up.close} />
      <form
        ref={box}
        className="dialog upload"
        role="dialog"
        aria-modal="true"
        aria-labelledby="upload-title"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          void up.send();
        }}
      >
        <div className="up-top">
          <h2 id="upload-title">
            {t(
              "Add study material",
              "पढ़ाई की सामग्री जोड़ें",
              "Study material jodein",
            )}
          </h2>
          <button
            type="button"
            className="icon"
            onClick={up.close}
            aria-label={t("Close", "बंद करें")}
          >
            <X size={20} />
          </button>
        </div>
        {error !== null && <Oops>{uploadError(t, error)}</Oops>}
        {file ? (
          <div className="file-row picked">
            <span className={"file" + (sending ? " reading" : "")}>
              <FileIcon mime={file.type} />
            </span>
            <span className="grow-1">
              <b className="cut">{file.name}</b>
              <small role={sending ? "status" : undefined}>
                {sending
                  ? t("Uploading…", "अपलोड हो रही है…", "Upload ho rahi hai…")
                  : size(file.size)}
              </small>
            </span>
            {!sending && (
              <button
                type="button"
                className="icon"
                onClick={() => up.change({ file: null, error: null })}
                aria-label={
                  t("Remove file", "फ़ाइल हटाएँ", "File hatayein") +
                  ": " +
                  file.name
                }
              >
                <X size={18} />
              </button>
            )}
          </div>
        ) : (
          <div className="drop">
            <span className="file">
              <FileText size={22} />
            </span>
            <p className="only-wide">
              {t("Drop a file here", "फ़ाइल यहाँ छोड़ें", "File yahan drop karein")}
            </p>
            <div className="acts">
              <button
                type="button"
                className="btn"
                onClick={() => up.choose()}
              >
                {t("Choose file", "फ़ाइल चुनें", "File chunein")}
              </button>
              {camera && (
                <button
                  type="button"
                  className="btn calm"
                  onClick={() => up.choose(true)}
                >
                  <Camera size={18} />
                  {t("Take photo", "फ़ोटो लें", "Photo lein")}
                </button>
              )}
            </div>
            <small>
              {fill(t(
                "One PDF, PNG or JPEG, up to {limit} MB and 20 pages",
                "एक PDF, PNG या JPEG, {limit} MB और 20 पेज तक",
                "Ek PDF, PNG ya JPEG, {limit} MB aur 20 pages tak",
              ), { limit: uploadMiB })}
            </small>
          </div>
        )}
        {file && !wrong && (
          <>
            <details className="options">
              <summary>
                {t(
                  "Language and writing on the page",
                  "पेज की भाषा और लिखावट",
                  "Page ki language aur writing",
                )}
                <ChevronDown size={20} />
              </summary>
              {field(
                t("Document language", "दस्तावेज़ की भाषा", "Document ki language"),
                "language",
                language,
                [
                  [
                    "auto",
                    t(
                      "Detect automatically",
                      "अपने आप पहचानें",
                      "Apne aap pehchanein",
                    ),
                  ],
                  ...languageCodes
                    .filter((code) => code !== "mix")
                    .map((code): [string, string] => [code, languages[code]]),
                ],
              )}
              {field(
                t("Writing", "लिखावट"),
                "writing",
                writing,
                [
                  [
                    "mixed",
                    t(
                      "Printed and handwritten",
                      "छपा हुआ और हाथ से लिखा",
                      "Printed aur handwritten",
                    ),
                  ],
                  ["printed", t("Printed", "छपा हुआ")],
                  ["handwritten", t("Handwritten", "हाथ से लिखा")],
                ],
              )}
              <p className="hint">
                {fill(
                  t(
                    "This is the language on the page. Your tutor still speaks {language}.",
                    "यह पेज की भाषा है। आपका शिक्षक {language} में ही बोलेगा।",
                    "Yeh page ki language hai. Aapka tutor {language} mein hi bolega.",
                  ),
                  { language: languages[lang] },
                )}
              </p>
            </details>
            <p className="hint">
              {t(
                "Sarvam Document AI reads this file. Swadhyay saves the extracted text for your lessons, not the original file.",
                "Sarvam Document AI यह फ़ाइल पढ़ता है। स्वाध्याय आपके पाठों के लिए निकाला गया टेक्स्ट सहेजता है, मूल फ़ाइल नहीं।",
                "Sarvam Document AI yeh file padhta hai. Swadhyay aapke lessons ke liye nikala gaya text save karta hai, original file nahi.",
              )}
            </p>
          </>
        )}
        {file && (
          <div className="acts">
            {sending ? (
              <button type="button" className="btn calm" onClick={up.close}>
                {t("Cancel upload", "अपलोड रोकें", "Upload cancel karein")}
              </button>
            ) : wrong ? (
              <button
                type="button"
                className="btn"
                onClick={() => up.change({ file: null, error: null })}
              >
                {t("Choose another file", "दूसरी फ़ाइल चुनें", "Doosri file chunein")}
              </button>
            ) : (
              <button className="btn">
                {error === null
                  ? t(
                      "Upload and read",
                      "अपलोड करके पढ़ें",
                      "Upload karke padhein",
                    )
                  : t("Try again", "फिर कोशिश करें", "Phir try karein")}
              </button>
            )}
          </div>
        )}
      </form>
    </Portal>
  );
}

/** The paperclip of the home composer, with its two short menus. */
export function AttachButton({
  lang,
  list,
  ai,
  disabled,
  up,
  attach,
  library,
}: {
  lang: Lang;
  list: Material[];
  ai: boolean;
  disabled: boolean;
  up: Uploads;
  attach: (id: string) => void;
  library: () => void;
}) {
  const t = translator(lang);
  const camera = useMedia(CAMERA);
  const button = useRef<HTMLButtonElement>(null);
  const [menu, setMenu] = useState<"" | "attach" | "library">("");
  const add = t(
    "Add study material",
    "पढ़ाई की सामग्री जोड़ें",
    "Study material jodein",
  );
  const from = t(
    "Choose from library",
    "लाइब्रेरी से चुनें",
    "Library se chunein",
  );
  const row = (
    key: string,
    icon: ReactNode,
    name: string,
    about: string,
    go: () => void,
    off = false,
  ) => (
    <button
      key={key}
      type="button"
      role="menuitem"
      disabled={off}
      onClick={() => {
        setMenu("");
        go();
      }}
    >
      {icon}
      <span className="grow-1">
        <b className="cut">{name}</b>
        {about && <span>{about}</span>}
      </span>
    </button>
  );
  const usable = list.filter((m) => m.status !== "failed");
  return (
    <>
      <button
        ref={button}
        type="button"
        className="icon"
        aria-haspopup="menu"
        aria-expanded={!!menu}
        aria-label={add}
        disabled={disabled}
        onClick={() => setMenu("attach")}
      >
        <Paperclip size={20} />
      </button>
      {menu && (
        <Menu
          key={menu}
          title={menu === "attach" ? add : from}
          anchor={button}
          files
          close={() => setMenu("")}
        >
          {menu === "attach" ? (
            <>
              {row(
                "file",
                <UploadIcon size={22} />,
                t("Upload file", "फ़ाइल अपलोड करें", "File upload karein"),
                t("PDF, PNG or JPEG", "PDF, PNG या JPEG", "PDF, PNG ya JPEG"),
                up.open,
                !ai,
              )}
              {camera &&
                row(
                  "photo",
                  <Camera size={22} />,
                  t("Take photo", "फ़ोटो लें", "Photo lein"),
                  t(
                    "One page at a time",
                    "एक बार में एक पेज",
                    "Ek baar mein ek page",
                  ),
                  () => up.choose(true),
                  !ai,
                )}
              {row(
                "library",
                <Library size={22} />,
                from,
                t(
                  "Files you added before",
                  "पहले जोड़ी गई फ़ाइलें",
                  "Pehle add ki gayi files",
                ),
                () => setMenu("library"),
              )}
            </>
          ) : (
            <>
              {usable.map((m) =>
                row(
                  m.id,
                  <FileIcon mime={m.mime} />,
                  m.name,
                  m.status === "ready"
                    ? countPages(t, m.page_count!)
                    : statusWords(t, m),
                  () => attach(m.id),
                ),
              )}
              {!usable.length && (
                <p className="soft small none">
                  {t(
                    "Your library is empty.",
                    "आपकी लाइब्रेरी खाली है।",
                    "Aapki library khaali hai.",
                  )}
                </p>
              )}
              {row(
                "open",
                <ArrowRight size={22} />,
                t(
                  "Open Study materials",
                  "पढ़ाई की सामग्री खोलें",
                  "Study materials kholein",
                ),
                "",
                library,
              )}
            </>
          )}
        </Menu>
      )}
    </>
  );
}

/** The file in the home composer. Its main part opens the source, where the learner picks pages. */
export function Attachment({
  lang,
  m,
  attached,
  open,
  detach,
}: {
  lang: Lang;
  m: Material;
  attached: Attached;
  open: () => void;
  detach: () => void;
}) {
  const t = translator(lang);
  const ready = m.status === "ready";
  const about = ready
    ? rangeWords(t, m.page_count!, attached.range)
    : statusWords(t, m);
  const verb =
    ready && m.page_count! > 1
      ? t("Choose pages", "पेज चुनें", "Pages chunein")
      : t("Open", "खोलें", "Kholein");
  return (
    <div className="attach">
      <button
        type="button"
        onClick={open}
        aria-label={`${m.name}, ${about}. ${verb}`}
      >
        <FileIcon mime={m.mime} size={18} />
        <b className="cut">{m.name}</b>
        <span className={m.status === "failed" ? "bad" : undefined}>
          {about}
        </span>
      </button>
      <button
        type="button"
        className="icon"
        onClick={detach}
        aria-label={
          t("Remove attachment", "अटैचमेंट हटाएँ", "Attachment hatayein") +
          ": " +
          m.name
        }
      >
        <X size={18} />
      </button>
    </div>
  );
}
