import {
  createContext,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type FormEvent,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent,
  type ReactNode,
  type RefObject,
} from "react";
import { createPortal } from "react-dom";
import { CircleAlert, X } from "lucide-react";
import type { Lang } from "./api";
import { Spark, FULL } from "./spark";
import { translator } from "./labels";

/** Indian scripts need taller lines than Latin text. */
export const isTall = (lang: Lang) => lang !== "en" && lang !== "mix";
export const htmlLang = (lang: Lang) => (lang === "mix" ? "hi-Latn" : lang);

export function useMedia(query: string) {
  return useSyncExternalStore(
    (notify) => {
      const media = matchMedia(query);
      media.addEventListener("change", notify);
      return () => media.removeEventListener("change", notify);
    },
    () => matchMedia(query).matches,
    () => false,
  );
}
export const useWide = (min: number) => useMedia(`(min-width:${min}px)`);

const FrameNode = createContext<HTMLElement | null>(null);

/** The app surface. Menus and dialogs render into it, so the container queries apply to them. */
export function Frame({
  lang,
  children,
}: {
  lang: Lang;
  children: ReactNode;
}) {
  const [node, setNode] = useState<HTMLElement | null>(null);
  useEffect(() => {
    // The on-screen keyboard shrinks the visual viewport. The app follows its height.
    const viewport = window.visualViewport;
    const root = document.documentElement.style;
    function fit() {
      if (viewport?.scale === 1)
        root.setProperty("--lesson-height", viewport.height + "px");
    }
    fit();
    viewport?.addEventListener("resize", fit);
    return () => {
      viewport?.removeEventListener("resize", fit);
      root.removeProperty("--lesson-height");
    };
  }, []);
  useEffect(() => {
    if (!node) return;
    const sized = new ResizeObserver(() =>
      node.toggleAttribute("data-compact", node.clientHeight < 520),
    );
    sized.observe(node);
    return () => sized.disconnect();
  }, [node]);
  return (
    <div
      ref={setNode}
      className={"app" + (isTall(lang) ? " tall" : "")}
      lang={htmlLang(lang)}
    >
      <FrameNode.Provider value={node}>{children}</FrameNode.Provider>
    </div>
  );
}

export function Portal({ children }: { children: ReactNode }) {
  const node = useContext(FrameNode);
  return node && createPortal(children, node);
}

const layers: object[] = [];

/**
 * Moves focus into an open layer, keeps Tab inside it, closes on Escape, then restores focus.
 * A layer that is not modal lets Tab leave.
 */
export function useTrap(
  active: boolean,
  box: RefObject<HTMLElement | null>,
  close: () => void,
  first = "button",
  modal = true,
) {
  const latest = useRef({ close, modal });
  useEffect(() => {
    latest.current = { close, modal };
  });
  useEffect(() => {
    if (!active) return;
    const layer = {};
    const opener = document.activeElement as HTMLElement | null;
    layers.push(layer);
    box.current
      ?.querySelector<HTMLElement>(first)
      ?.focus({ preventScroll: true });
    function key(event: KeyboardEvent) {
      if (layers.at(-1) !== layer || !box.current) return;
      if (event.key === "Escape") {
        event.preventDefault();
        latest.current.close();
        return;
      }
      if (event.key !== "Tab" || !latest.current.modal) return;
      const stops = [
        ...box.current.querySelectorAll<HTMLElement>(
          "a[href],button:enabled,input:enabled,select:enabled,textarea:enabled,summary,[tabindex='0']",
        ),
      ].filter((x) => x.checkVisibility());
      const edge = event.shiftKey ? stops[0] : stops.at(-1);
      if (
        document.activeElement === edge ||
        !box.current.contains(document.activeElement)
      ) {
        event.preventDefault();
        (event.shiftKey ? stops.at(-1) : stops[0])?.focus();
      }
    }
    document.addEventListener("keydown", key);
    return () => {
      layers.splice(layers.indexOf(layer), 1);
      document.removeEventListener("keydown", key);
      if (opener?.isConnected) opener.focus({ preventScroll: true });
    };
  }, [active, box, first]);
}

/** Drag this handle down to close a bottom sheet. */
export function Grab({ close }: { close: () => void }) {
  const start = useRef<number | null>(null);
  function release(event: PointerEvent<HTMLElement>, cancelled = false) {
    if (start.current === null) return;
    const moved = event.clientY - start.current;
    const sheet = event.currentTarget.parentElement!;
    start.current = null;
    sheet.style.transform = sheet.style.transition = "";
    if (!cancelled && moved > 70) close();
  }
  return (
    <span
      className="grab"
      onPointerDown={(event) => {
        start.current = event.clientY;
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={(event) => {
        if (start.current === null) return;
        const sheet = event.currentTarget.parentElement!;
        sheet.style.transition = "none";
        sheet.style.transform = `translateY(${Math.max(0, event.clientY - start.current)}px)`;
      }}
      onPointerUp={(event) => release(event)}
      onPointerCancel={(event) => release(event, true)}
    />
  );
}

/** A bottom sheet on phones and a popover beside its button from 700px. */
export function Menu({
  title,
  anchor,
  columns = false,
  files = false,
  close,
  children,
}: {
  title: string;
  anchor: RefObject<HTMLButtonElement | null>;
  columns?: boolean;
  /** A list of actions or files, with nothing selected. */
  files?: boolean;
  close: () => void;
  children: ReactNode;
}) {
  const app = useContext(FrameNode);
  const box = useRef<HTMLDivElement>(null);
  const popover = useWide(700);
  useTrap(
    true,
    box,
    close,
    files ? "button:enabled" : '[aria-checked="true"]',
  );
  useLayoutEffect(() => {
    const menu = box.current;
    if (!menu || !app) return;
    function place() {
      if (!menu || !app || !anchor.current) return;
      menu.style.left = menu.style.top = "";
      if (!popover) return;
      const outer = app.getBoundingClientRect();
      const from = anchor.current.getBoundingClientRect();
      const above = from.top - outer.top - menu.offsetHeight - 8;
      const below = from.bottom - outer.top + 8;
      const lowest = outer.height - menu.offsetHeight - 8;
      menu.style.left =
        Math.max(
          8,
          Math.min(
            from.left - outer.left,
            outer.width - menu.offsetWidth - 16,
          ),
        ) + "px";
      menu.style.top =
        (above >= 8 ? above : Math.max(8, Math.min(below, lowest))) + "px";
    }
    place();
    const sized = new ResizeObserver(place);
    sized.observe(app);
    return () => sized.disconnect();
  }, [app, anchor, popover]);
  function move(event: ReactKeyboardEvent) {
    const row = columns ? 2 : 1;
    const steps: Record<string, number> = {
      ArrowDown: row,
      ArrowUp: -row,
      ArrowRight: columns ? 1 : 0,
      ArrowLeft: columns ? -1 : 0,
    };
    if (!(event.key in steps)) return;
    event.preventDefault();
    const list = [
      ...box.current!.querySelectorAll<HTMLButtonElement>("button:enabled"),
    ];
    const at = list.indexOf(document.activeElement as HTMLButtonElement);
    list[(at + steps[event.key] + list.length) % list.length].focus();
  }
  return (
    <Portal>
      <div className="scrim shown under-menu" onClick={close} />
      <div
        ref={box}
        className={
          "menu" + (columns ? " langs" : "") + (files ? " files-menu" : "")
        }
        role="menu"
        aria-label={title}
        onKeyDown={move}
      >
        <Grab close={close} />
        <h2>{title}</h2>
        {children}
      </div>
    </Portal>
  );
}

/** Replaces window.confirm(). `run` returns an error message, or nothing when it worked. */
export function Confirm({
  lang,
  title,
  body,
  yes,
  password,
  run,
  close,
}: {
  lang: Lang;
  title: string;
  body: ReactNode;
  yes: string;
  password?: string;
  run: (password: string) => Promise<string | void> | void;
  close: () => void;
}) {
  const t = translator(lang);
  const box = useRef<HTMLFormElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useTrap(true, box, close, password ? "input" : ".calm");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const secret = String(
      new FormData(event.currentTarget).get("confirmPassword") || "",
    );
    setBusy(true);
    const problem = await run(secret);
    if (problem) {
      setError(problem);
      setBusy(false);
    } else close();
  }
  return (
    <Portal>
      <div className="scrim top shown" onClick={close} />
      <form
        ref={box}
        className="dialog"
        role="alertdialog"
        aria-modal="true"
        aria-label={title}
        onSubmit={submit}
      >
        <h2>{title}</h2>
        {typeof body === "string" ? <p>{body}</p> : body}
        {password && (
          <label className="field">
            {password}
            <input
              type="password"
              name="confirmPassword"
              required
              autoComplete="current-password"
            />
          </label>
        )}
        {error && <Oops>{error}</Oops>}
        <div className="acts">
          <button className="btn risk" disabled={busy}>
            {yes}
          </button>
          <button type="button" className="btn calm" onClick={close}>
            {t("Cancel", "रद्द")}
          </button>
        </div>
      </form>
    </Portal>
  );
}

/** One warning line, with an optional button at its end. */
export function Oops({
  children,
  role = "alert",
  dismiss,
  label,
  action,
}: {
  children: ReactNode;
  role?: "alert" | "status";
  dismiss?: () => void;
  label?: string;
  action?: ReactNode;
}) {
  return (
    <div className="oops" role={role}>
      <CircleAlert size={20} />
      <span className="grow-1">{children}</span>
      {action}
      {dismiss && (
        <button
          type="button"
          className="icon"
          onClick={dismiss}
          aria-label={label}
        >
          <X size={18} />
        </button>
      )}
    </div>
  );
}

export function Splash({ children }: { children?: ReactNode }) {
  return (
    <div className="splash" role="status">
      <Spark levels={FULL} size={60} busy />
      {children}
    </div>
  );
}
