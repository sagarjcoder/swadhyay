import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
  type RefObject,
} from "react";
import {
  ArrowUp,
  AudioLines,
  Check,
  ChevronDown,
  Compass,
  Languages,
  Mic,
  Presentation,
  Zap,
} from "lucide-react";
import type { Lang } from "./api";
import { hasVoice, languageCodes, languages, spokenLanguages } from "./languages";
import { htmlLang, Menu } from "./frame";
import { translator, type Mode, type Translator } from "./labels";

const SHORT: Record<Lang, string> = {
  en: "EN",
  hi: "हि",
  mix: "Mix",
  bn: "বা",
  gu: "ગુ",
  kn: "ಕ",
  ml: "മ",
  mr: "म",
  or: "ଓ",
  pa: "ਪੰ",
  ta: "த",
  te: "తె",
  as: "অ",
};

/** One language menu for the composer and the sign-in page. */
export function LanguagePicker({
  value,
  change,
  disabled = false,
  voiceOnly = false,
  full = false,
}: {
  value: Lang;
  change: (lang: Lang) => void;
  disabled?: boolean;
  voiceOnly?: boolean;
  full?: boolean;
}) {
  const t = translator(value);
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const title = t("Language", "भाषा");
  return (
    <>
      <button
        ref={button}
        type="button"
        className="pick"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={title + ": " + languages[value]}
        disabled={disabled}
        onClick={() => setOpen(true)}
      >
        {full && <Languages size={18} />}
        <b>{full ? languages[value] : SHORT[value]}</b>
        {!full && <ChevronDown size={16} />}
      </button>
      {open && (
        <Menu
          title={title}
          anchor={button}
          columns
          close={() => setOpen(false)}
        >
          {(voiceOnly ? spokenLanguages : languageCodes).map((code) => (
            <button
              key={code}
              type="button"
              role="menuitemradio"
              aria-checked={code === value}
              onClick={() => {
                setOpen(false);
                if (code !== value) change(code);
              }}
            >
              <span className="grow-1">
                <b lang={htmlLang(code)}>{languages[code]}</b>
                {!hasVoice(code) && (
                  <span>{t("Text only", "केवल टेक्स्ट")}</span>
                )}
              </span>
              {code === value && <Check size={20} />}
            </button>
          ))}
        </Menu>
      )}
    </>
  );
}

const modeInfo = (t: Translator) => ({
  guide: {
    Icon: Compass,
    name: t("Guide me", "सिखाओ"),
    about: t(
      "Tell me what you know. I’ll ask a few questions, then you’ll teach it back.",
      "पहले बताइए कि आपको क्या आता है। कुछ सवालों के बाद आप मुझे समझाएँगे।",
    ),
  },
  student: {
    Icon: Presentation,
    name: t("I’ll teach you", "मैं सिखाऊँगा"),
    about: t(
      "You explain the idea. Your AI student asks about gaps.",
      "आप समझाएँ। विद्यार्थी की तरह AI सवाल पूछेगा।",
    ),
  },
  quick: {
    Icon: Zap,
    name: t("Quick answer", "सीधा जवाब"),
    about: t(
      "Get a direct explanation, then practice if you like.",
      "सीधा जवाब पाएँ और चाहें तो अभ्यास करें।",
    ),
  },
});

function ModePicker({
  lang,
  value,
  modes,
  change,
  disabled,
}: {
  lang: Lang;
  value: Mode;
  modes: Mode[];
  change: (mode: Mode) => void;
  disabled: boolean;
}) {
  const t = translator(lang);
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const info = modeInfo(t);
  const { Icon, name } = info[value];
  return (
    <>
      <button
        ref={button}
        type="button"
        className="pick"
        aria-haspopup="menu"
        aria-expanded={open}
        disabled={disabled}
        onClick={() => setOpen(true)}
      >
        <Icon size={18} />
        <b>{name}</b>
        <ChevronDown size={16} />
      </button>
      {open && (
        <Menu
          title={t(
            "How do you want to learn?",
            "आप कैसे सीखना चाहते हैं?",
            "Aap kaise seekhna chahte hain?",
          )}
          anchor={button}
          close={() => setOpen(false)}
        >
          {modes.map((mode) => {
            const { Icon, name, about } = info[mode];
            return (
              <button
                key={mode}
                type="button"
                role="menuitemradio"
                aria-checked={mode === value}
                onClick={() => {
                  setOpen(false);
                  if (mode !== value) change(mode);
                }}
              >
                <Icon size={22} />
                <span className="grow-1">
                  <b>{name}</b>
                  <span>{about}</span>
                </span>
                {mode === value && <Check size={20} />}
              </button>
            );
          })}
        </Menu>
      )}
    </>
  );
}

/** The one text box of the app. Home starts lessons with it, and lessons send answers with it. */
export function Composer({
  lang,
  setLang,
  mode,
  modes,
  setMode,
  value,
  change,
  submit,
  busy,
  min = 1,
  attached = false,
  blocked = false,
  clip,
  limit,
  label,
  placeholder,
  send,
  input,
  call,
  speak,
  live = false,
  inLesson = false,
  editing = false,
  children,
}: {
  lang: Lang;
  setLang: (lang: Lang) => void;
  mode: Mode;
  modes: Mode[];
  setMode: (mode: Mode) => void;
  value: string;
  change: (text: string) => void;
  submit: () => void;
  busy: boolean;
  /** The shortest text that can be sent. */
  min?: number;
  /** A file is attached, so the text is optional. */
  attached?: boolean;
  /** The attached file cannot be used yet. */
  blocked?: boolean;
  /** The button that attaches a file. */
  clip?: ReactNode;
  limit: number;
  label: string;
  placeholder: string;
  send: string;
  input: RefObject<HTMLTextAreaElement | null>;
  /** Undefined when a call cannot start now. The button then shows as disabled. */
  call?: () => void;
  speak?: () => void;
  live?: boolean;
  inLesson?: boolean;
  editing?: boolean;
  children?: ReactNode;
}) {
  const t = translator(lang);
  const speaks = hasVoice(lang);
  const ready = attached || value.trim().length >= min;
  const callLabel = t("Live call", "लाइव कॉल");
  useEffect(() => {
    const el = input.current;
    if (!el || CSS.supports("field-sizing", "content")) return;
    el.style.height = "auto";
    el.style.height = el.scrollHeight + "px";
  }, [value, input]);
  function go() {
    if (ready && !busy && !blocked) submit();
  }
  return (
    <form
      className={"composer" + (inLesson ? " in-lesson" : "")}
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        go();
      }}
    >
      {children}
      <textarea
        ref={input}
        rows={1}
        maxLength={limit}
        value={value}
        placeholder={placeholder}
        aria-label={label}
        enterKeyHint="send"
        onChange={(event) => change(event.target.value)}
        onKeyDown={(event) => {
          if (
            event.key === "Enter" &&
            !event.shiftKey &&
            !event.nativeEvent.isComposing
          ) {
            event.preventDefault();
            go();
          }
        }}
      />
      <div className="bar">
        <ModePicker
          lang={lang}
          value={mode}
          modes={modes}
          change={setMode}
          disabled={busy || editing}
        />
        <LanguagePicker
          value={lang}
          change={setLang}
          disabled={busy || editing}
          voiceOnly={live}
        />
        {clip}
        <span className="grow-1" />
        {inLesson && !live && !ready && speaks && (
          <button
            type="button"
            className="icon"
            aria-label={t("Start voice", "बोलें")}
            disabled={!speak}
            onClick={speak}
          >
            <Mic size={20} />
          </button>
        )}
        {ready || !speaks ? (
          <>
            {!inLesson && speaks && (
              <button
                type="button"
                className="icon tint"
                aria-label={callLabel}
                disabled={!call}
                onClick={call}
              >
                <AudioLines size={20} />
              </button>
            )}
            <button
              className="icon solid"
              aria-label={send}
              disabled={busy || blocked || !ready}
            >
              <ArrowUp size={22} />
            </button>
          </>
        ) : (
          !live && (
            <button
              type="button"
              className="talk"
              aria-label={callLabel}
              disabled={!call}
              onClick={call}
            >
              <AudioLines size={20} />
              <span>{callLabel}</span>
            </button>
          )
        )}
      </div>
      {!speaks && (
        <p className="no-voice">
          {t(
            "Choose another language for voice calls.",
            "वॉइस कॉल के लिए दूसरी भाषा चुनें।",
          )}
        </p>
      )}
    </form>
  );
}
