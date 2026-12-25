import { useState, type FormEvent } from "react";
import { ArrowLeft, Eye, EyeOff } from "lucide-react";
import { api, ApiError } from "./api";
import { Oops } from "./frame";
import type { Translator } from "./labels";

/** A password box with a button that shows the text. */
export function PasswordField({
  t,
  name,
  label,
  autoComplete,
  placeholder,
  value,
  change,
}: {
  t: Translator;
  name: string;
  label: string;
  autoComplete: string;
  placeholder?: string;
  value?: string;
  change?: (text: string) => void;
}) {
  const [shown, setShown] = useState(false);
  return (
    <div className="field">
      <label htmlFor={"f-" + name}>{label}</label>
      <span className="reveal">
        <input
          id={"f-" + name}
          name={name}
          type={shown ? "text" : "password"}
          required
          minLength={10}
          maxLength={128}
          autoComplete={autoComplete}
          placeholder={placeholder}
          value={value}
          onChange={change && ((e) => change(e.target.value))}
        />
        <button
          type="button"
          className="icon"
          onClick={() => setShown(!shown)}
          aria-label={
            shown
              ? t("Hide password", "पासवर्ड छिपाएँ", "Password chhipayein")
              : t("Show password", "पासवर्ड दिखाएँ", "Password dikhayein")
          }
        >
          {shown ? <EyeOff size={20} /> : <Eye size={20} />}
        </button>
      </span>
    </div>
  );
}

type ProofProps = {
  t: Translator;
  email: string;
  recovery?: boolean;
  submit: (proof: Record<string, string>) => Promise<void>;
  cancel: () => void;
};

export function Verify({ t, email, recovery, submit, cancel }: ProofProps) {
  const [address, setAddress] = useState(email);
  const [adult, setAdult] = useState("");
  const [inbox, setInbox] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const guardian = !recovery;
  async function request() {
    setBusy(true);
    setError("");
    try {
      if (
        guardian &&
        adult.trim().toLowerCase() === address.trim().toLowerCase()
      ) {
        setError(
          t(
            "A guardian needs a separate email address.",
            "अभिभावक का ईमेल अलग होना चाहिए।",
          ),
        );
        return;
      }
      const response = await api<{ inbox?: string }>("codes", {
        purpose: recovery ? "reset" : "guardian",
        email: address,
        guardian_email: guardian ? adult : null,
      });
      setInbox(response.inbox || "");
      setSent(true);
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 429
          ? t(
              "Please wait before requesting another code.",
              "नए कोड के लिए थोड़ी देर बाद कोशिश करें।",
            )
          : t(
              "Couldn’t send a code. Check the address and retry.",
              "ईमेल पता जाँचें और फिर कोशिश करें।",
            ),
      );
    } finally {
      setBusy(false);
    }
  }
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!sent) {
      await request();
      return;
    }
    const proof = Object.fromEntries(new FormData(e.currentTarget)) as Record<
      string,
      string
    >;
    setBusy(true);
    setError("");
    try {
      await submit({
        ...proof,
        email: address,
        ...(guardian ? { guardian_email: adult } : {}),
      });
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 409
          ? t(
              "This email is already registered. Go back and sign in.",
              "यह ईमेल पहले से पंजीकृत है। वापस जाकर साइन इन करें।",
            )
          : t(
              "The code is invalid or expired. Check the addresses or request new codes.",
              "कोड गलत है या समय समाप्त हो गया। ईमेल जाँचें या नया कोड लें।",
            ),
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={send}>
      <div className="sheet-top">
        <button type="button" disabled={busy} className="text" onClick={cancel}>
          <ArrowLeft size={18} />
          {t("Back", "वापस")}
        </button>
      </div>
      <h2>
        {recovery
          ? t("Reset password", "पासवर्ड बदलें")
          : t("Guardian approval", "अभिभावक की मंज़ूरी")}
      </h2>
      <label className="field">
        {t("Email", "ईमेल")}
        <input
          type="email"
          autoComplete="email"
          value={address}
          onChange={(e) => setAddress(e.target.value)}
          readOnly={sent || !recovery}
          required
        />
      </label>
      {guardian && (
        <label className="field">
          {t("Parent or guardian email", "माता-पिता या अभिभावक का ईमेल")}
          <input
            type="email"
            required
            readOnly={sent}
            value={adult}
            onChange={(e) => setAdult(e.target.value)}
          />
          <small>
            {t(
              "Your guardian must read the notice and enter their own approval code.",
              "अभिभावक सूचना पढ़कर खुद स्वीकृति कोड दर्ज करें।",
            )}
          </small>
        </label>
      )}
      {sent && (
        <>
          <p role="status" className="hint">
            {recovery
              ? t(
                  "If there’s an account for this email, its code will arrive shortly.",
                  "इस ईमेल से खाता होने पर कोड जल्द आएगा।",
                )
              : t("Codes expire after 10 minutes.", "कोड 10 मिनट तक मान्य हैं।")}
          </p>
          {inbox && (
            <p className="hint">
              {t(
                "Local mode keeps messages on this computer.",
                "स्थानीय मोड में ईमेल इसी कंप्यूटर पर रहते हैं।",
              )}
              <br />
              <a
                href={inbox}
                className="text brand"
                target="_blank"
                rel="noopener noreferrer"
              >
                {t("Open local inbox ↗", "स्थानीय इनबॉक्स खोलें ↗")}
              </a>
            </p>
          )}
          {recovery && (
            <label className="field">
              {t("Email code", "ईमेल कोड")}
              <input
                required
                autoComplete="one-time-code"
                inputMode="numeric"
                pattern="[0-9]{8}"
                maxLength={8}
                name="code"
                placeholder="00000000"
              />
            </label>
          )}
          {guardian && (
            <label className="field">
              {t("Guardian approval code", "अभिभावक का कोड")}
              <input
                required
                inputMode="numeric"
                pattern="[0-9]{8}"
                maxLength={8}
                name="guardian_code"
                placeholder="00000000"
              />
            </label>
          )}
          {recovery && (
            <PasswordField
              t={t}
              name="password"
              label={t("New password", "नया पासवर्ड")}
              autoComplete="new-password"
              placeholder={t("At least 10 characters", "कम से कम 10 अक्षर")}
            />
          )}
        </>
      )}
      {error && <Oops>{error}</Oops>}
      <button className="btn wide" disabled={busy}>
        {busy
          ? "…"
          : !sent
            ? t("Send code", "कोड भेजें")
            : recovery
              ? t("Save password", "पासवर्ड सहेजें")
              : t("Confirm", "पुष्टि करें")}
      </button>
      {sent && (
        <p className="swap">
          <button type="button" disabled={busy} onClick={request}>
            {t("Resend code", "कोड फिर भेजें")}
          </button>
        </p>
      )}
    </form>
  );
}
