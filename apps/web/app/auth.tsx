import { useState, type FormEvent, type ReactNode } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Download,
  Eye,
  EyeOff,
  LogOut,
  Trash2,
} from "lucide-react";
import { api, ApiError, type Lang } from "./api";
import { Brand } from "./art";
import { LanguagePicker } from "./composer";
import { Confirm, Frame, Oops } from "./frame";
import { translator, type Translator } from "./labels";
import { hasVoice, languageCodes, languages } from "./languages";
import { MenuButton, Shell, useDrawer, type Nav } from "./sidebar";
import { Spark } from "./spark";

function LevelCards({ t, level }: { t: Translator; level: string }) {
  const styles = {
    starter: t("Simple, everyday examples", "सरल रोज़मर्रा के उदाहरण"),
    regular: t("Build from the basics", "बुनियाद से शुरुआत"),
    advanced: t("Technical challenges", "तकनीकी चुनौतियाँ"),
  };
  return (
    <fieldset className="cards">
      <legend>{t("Starting style", "शुरुआती शैली")}</legend>
      {Object.entries(styles).map(([key, name]) => (
        <label key={key}>
          <input
            type="radio"
            name="level"
            value={key}
            defaultChecked={key === level}
          />
          {name}
        </label>
      ))}
    </fieldset>
  );
}

const STEPS = ["create", "about", "style"] as const;
type Step = (typeof STEPS)[number] | "signin";

/** Sign-up sends one request after the final profile step. */
export function Auth({
  language,
  returning,
  done,
}: {
  language: Lang;
  /** The session ended while the learner was at work. "kept" means that a question or a file waits. */
  returning: "" | "plain" | "kept";
  done: () => void;
}) {
  const [lang, setLang] = useState(language);
  const [showPassword, setShowPassword] = useState(false);
  const [step, setStep] = useState<Step>(returning ? "signin" : "create");
  // Only the fields of the current step are on the page, so their values live here.
  const [form, setForm] = useState<Record<string, string>>({
    level: "regular",
  });
  const [notice, setNotice] = useState(() => {
    const t = translator(language);
    const ended = t(
      "Your session ended. Sign in to continue.",
      "आपका सत्र समाप्त हो गया। जारी रखने के लिए साइन इन करें।",
      "Aapka session khatam ho gaya. Continue karne ke liye sign in karein.",
    );
    const kept = t(
      "Your question and file are still here.",
      "आपका सवाल और फ़ाइल यहीं हैं।",
      "Aapka sawaal aur file yahin hain.",
    );
    return returning && (returning === "kept" ? ended + " " + kept : ended);
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const t = translator(lang);
  const login = step === "signin";
  const at = STEPS.indexOf(step as (typeof STEPS)[number]);

  function go(next: Step) {
    setShowPassword(false);
    setStep(next);
    setError("");
    setNotice("");
  }
  const bind = (name: string) => ({
    name,
    value: form[name] ?? "",
    onChange: (event: { target: { value: string } }) =>
      setForm({ ...form, [name]: event.target.value }),
  });
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const now = {
      ...form,
      ...(Object.fromEntries(new FormData(event.currentTarget)) as Record<
        string,
        string
      >),
    };
    setForm(now);
    if (step === "create" || step === "about") {
      go(STEPS[at + 1]);
      return;
    }
    const credentials = { email: now.email, password: now.password };
    const data = {
      name: now.name,
      age: Number(now.age),
      background: now.background ?? "",
      interests: now.interests ?? "",
      goal: now.goal,
      language: lang,
      level: now.level,
    };
    setBusy(true);
    setError("");
    try {
      if (login) await api("login", credentials);
      else await api("signup", { ...credentials, profile: data });
      done();
    } catch (e) {
      const taken = e instanceof ApiError && e.status === 409;
      if (taken) setStep("create");
      setError(
        taken
          ? t(
              "That email is registered. Sign in instead.",
              "ईमेल पहले से पंजीकृत है। साइन इन करें।",
            )
          : login
            ? t("Check your email and password.", "ईमेल और पासवर्ड जाँचें।")
            : t(
                "Couldn’t save. Check your details and retry.",
                "जानकारी जाँचकर फिर कोशिश करें।",
              ),
      );
    } finally {
      setBusy(false);
    }
  }
  const credentialsFields = (
    <>
      <label className="field">
        {t("Email", "ईमेल")}
        <input
          {...bind("email")}
          type="email"
          required
          autoComplete="email"
          placeholder="you@example.com"
        />
      </label>
      <div className="field">
        <label htmlFor="password">{t("Password", "पासवर्ड")}</label>
        <span className="reveal">
          <input
            {...bind("password")}
            id="password"
            type={showPassword ? "text" : "password"}
            required
            minLength={10}
            maxLength={128}
            autoComplete={login ? "current-password" : "new-password"}
            placeholder={login ? "" : t("At least 10 characters", "कम से कम 10 अक्षर")}
          />
          <button
            type="button"
            className="icon"
            onClick={() => setShowPassword(!showPassword)}
            aria-label={
              showPassword
                ? t("Hide password", "पासवर्ड छिपाएँ", "Password chhipayein")
                : t("Show password", "पासवर्ड दिखाएँ", "Password dikhayein")
            }
          >
            {showPassword ? <EyeOff size={20} /> : <Eye size={20} />}
          </button>
        </span>
      </div>
    </>
  );
  const body: Record<Step, ReactNode> = {
    create: (
      <>
        <h2>{t("Create your account", "अपना खाता बनाएँ")}</h2>
        {credentialsFields}
      </>
    ),
    signin: (
      <>
        <h2>{t("Welcome back", "फिर स्वागत है")}</h2>
        {credentialsFields}
      </>
    ),
    about: (
      <>
        <h2>
          {t(
            "What should I call you?",
            "मैं आपको क्या कहूँ?",
            "Main aapko kya kahoon?",
          )}
        </h2>
        <div className="pair">
          <label className="field">
            {t("First name", "नाम")}
            <input
              {...bind("name")}
              required
              maxLength={50}
              autoComplete="given-name"
            />
          </label>
          <label className="field">
            {t("Age", "उम्र")}
            <input
              {...bind("age")}
              type="number"
              inputMode="numeric"
              min="1"
              max="120"
              required
            />
          </label>
        </div>
        <small className="hint">
          {t("Only your age range is saved.", "केवल आयु वर्ग सहेजा जाता है।")}
        </small>
        <label className="field">
          {t("What do you do?", "आप क्या करते हैं?")}
          <input
            {...bind("background")}
            maxLength={100}
            placeholder={t(
              "Student, developer, curious reader…",
              "विद्यार्थी, इंजीनियर…",
            )}
          />
        </label>
      </>
    ),
    style: (
      <>
        <h2>{t("What brings you here?", "आप क्या सीखना चाहते हैं?")}</h2>
        <label className="field">
          {t("What’s your goal?", "आपका लक्ष्य क्या है?")}
          <input
            {...bind("goal")}
            required
            maxLength={140}
            placeholder={t("Apply new ideas at work", "नई चीज़ें समझना")}
          />
        </label>
        <label className="field">
          {t("Interests (optional)", "रुचियाँ (वैकल्पिक)")}
          <input
            {...bind("interests")}
            maxLength={120}
            placeholder={t(
              "Cricket, coding, cooking…",
              "क्रिकेट, कोडिंग, खाना बनाना…",
            )}
          />
        </label>
        <LevelCards t={t} level={form.level} />
        <small className="hint">
          {t(
            "Topics, answers and learning preferences go to Sarvam for tutoring. Lessons are saved to your account. Avoid sensitive details.",
            "विषय, उत्तर और पसंद सीखने के लिए Sarvam को भेजे जाते हैं। पाठ आपके खाते में सहेजे जाते हैं। निजी जानकारी न लिखें।",
          )}
        </small>
      </>
    ),
  };
  return (
    <Frame lang={lang}>
      <main className="auth">
        <section className={"hero" + (at > 0 ? " short" : "")}>
          <Spark
            levels={login ? [5, 3, 3, 3] : [5, at > 0 ? 3 : 0, at > 1 ? 3 : 0, 0]}
          />
          <Brand lang={lang} />
          <h1>{t("Learn by explaining.", "समझाकर सीखें।", "Samjhakar seekhein.")}</h1>
          <p>
            {t(
              "Pick a topic. Think out loud. Your tutor learns where you need a nudge and what you’re ready for next.",
              "विषय चुनें और अपनी सोच समझाएँ। आपके जवाबों से तय होगा कि अगला सवाल क्या हो।",
            )}
          </p>
          <small className="team">INVOKERS</small>
        </section>
        <section className="sheet">
          <div>
            <div className="sheet-top">
              {at > 0 ? (
                <button
                  className="text"
                  disabled={busy}
                  onClick={() => go(STEPS[at - 1])}
                >
                  <ArrowLeft size={18} />
                  {t("Back", "पीछे")}
                </button>
              ) : (
                <LanguagePicker full value={lang} change={setLang} />
              )}
              {!login && (
                <span className="soft small">
                  {t("Step ", "चरण ") + (at + 1) + " / " + STEPS.length}
                </span>
              )}
            </div>
            {notice && (
              <p className="tick" role="status">
                <Check size={20} />
                {notice}
              </p>
            )}
            <form onSubmit={send} key={step}>
              {body[step]}
              {error && <Oops>{error}</Oops>}
              <button className="btn wide" disabled={busy}>
                {busy
                  ? "…"
                  : login
                    ? t("Sign in", "साइन इन")
                    : step === "style"
                      ? t("Start learning", "सीखना शुरू करें")
                      : t("Continue", "आगे बढ़ें")}
                <ArrowRight size={18} />
              </button>
            </form>
            {at < 1 && (
              <p className="swap">
                {login
                  ? t("New here?", "नए हैं?")
                  : t("Already have an account?", "पहले से खाता है?")}{" "}
                <button onClick={() => go(login ? "create" : "signin")}>
                  {login
                    ? t("Sign up", "खाता बनाएँ")
                    : t("Sign in", "साइन इन")}
                </button>
              </p>
            )}
          </div>
        </section>
      </main>
    </Frame>
  );
}

/** The learning profile, data export, sign-out, and account deletion. */
export function AccountPage({
  nav,
  language,
  saved,
  leave,
}: {
  nav: Nav;
  language: Lang;
  saved: () => Promise<void>;
  leave: () => void;
}) {
  const [lang, setLang] = useState(language);
  return (
    <Shell nav={nav} lang={lang}>
      <AccountForm {...{ nav, lang, setLang, saved, leave }} />
    </Shell>
  );
}

function AccountForm({
  nav,
  lang,
  setLang,
  saved,
  leave,
}: {
  nav: Nav;
  lang: Lang;
  setLang: (lang: Lang) => void;
  saved: () => Promise<void>;
  leave: () => void;
}) {
  const { profile } = nav.me;
  const t = translator(lang);
  const drawer = useDrawer();
  const [age, setAge] = useState("");
  const [busy, setBusy] = useState(false);
  const [kept, setKept] = useState(false);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const raw = Object.fromEntries(new FormData(event.currentTarget));
    const data = {
      name: raw.name,
      review_reminders: !!raw.review_reminders,
      time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
      age: age ? Number(age) : null,
      background: raw.background,
      interests: raw.interests,
      goal: raw.goal,
      language: lang,
      level: raw.level,
    };
    setError("");
    setBusy(true);
    try {
      await api("me", data, "PATCH");
      await saved();
      setAge("");
      setKept(true);
      window.setTimeout(() => setKept(false), 2500);
    } catch {
      setError(
        t(
          "Couldn’t save. Check your details and retry.",
          "जानकारी जाँचकर फिर कोशिश करें।",
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="main" inert={drawer}>
      <header className="head">
        <MenuButton lang={lang} />
        <span className="grow-1" />
      </header>
      <div className="page">
        <div className="col account">
          <div>
            <h1>{t("Learning profile", "सीखने की प्रोफ़ाइल")}</h1>
            <p className="soft cut">{profile.email}</p>
            <form onSubmit={send}>
              <div className="pair">
                <label className="field">
                  {t("First name", "नाम")}
                  <input
                    name="name"
                    required
                    maxLength={50}
                    defaultValue={profile.name}
                  />
                </label>
                <label className="field">
                  {t("Age", "उम्र")}
                  <input
                    type="number"
                    inputMode="numeric"
                    min="1"
                    max="120"
                    placeholder={profile.band}
                    value={age}
                    onChange={(e) => setAge(e.target.value)}
                  />
                </label>
              </div>
              <small className="hint">
                {t(
                  "Only your age range is saved.",
                  "केवल आयु वर्ग सहेजा जाता है।",
                )}
              </small>
              <label className="field">
                {t("What do you do?", "आप क्या करते हैं?")}
                <input
                  name="background"
                  maxLength={100}
                  defaultValue={profile.background}
                />
              </label>
              <label className="field">
                {t("Interests (optional)", "रुचियाँ (वैकल्पिक)")}
                <input
                  name="interests"
                  maxLength={120}
                  defaultValue={profile.interests}
                />
              </label>
              <label className="field">
                {t("What’s your goal?", "आपका लक्ष्य क्या है?")}
                <input
                  name="goal"
                  required
                  maxLength={140}
                  defaultValue={profile.goal}
                />
              </label>
              <label className="field">
                {t("Language", "भाषा")}
                <select
                  value={lang}
                  onChange={(e) => setLang(e.target.value as Lang)}
                >
                  {languageCodes.map((code) => (
                    <option key={code} value={code}>
                      {languages[code]}
                      {hasVoice(code)
                        ? ""
                        : " · " + t("Text only", "केवल टेक्स्ट")}
                    </option>
                  ))}
                </select>
              </label>
              <LevelCards t={t} level={profile.level} />
              <label className="tick">
                <input
                  name="review_reminders"
                  type="checkbox"
                  defaultChecked={!!profile.review_reminders}
                />
                {t(
                  "Remind me in the app when a review is due",
                  "दोहराने का समय होने पर ऐप में याद दिलाएँ",
                  "Review ka time ho toh app mein yaad dilayein",
                )}
              </label>
              {(error || nav.error) && <Oops>{error || nav.error}</Oops>}
              <button className="btn wide" disabled={busy}>
                {busy ? (
                  "…"
                ) : kept ? (
                  <>
                    <Check size={18} />
                    {t("Saved", "सहेजा गया", "Save ho gaya")}
                  </>
                ) : (
                  t("Save changes", "सहेजें")
                )}
              </button>
            </form>
            <div className="rows block">
              <a download="swadhyay.json" href="/v1/export">
                <Download size={20} />
                {t("Export", "डाउनलोड")}
              </a>
              <button
                onClick={async () => {
                  await api("logout", {});
                  leave();
                }}
              >
                <LogOut size={20} />
                {t("Sign out", "साइन आउट")}
              </button>
              <button className="risk" onClick={() => setDeleting(true)}>
                <Trash2 size={20} />
                {t("Delete account", "खाता हटाएँ")}
              </button>
            </div>
          </div>
        </div>
      </div>
      {deleting && (
        <Confirm
          lang={lang}
          title={t("Delete account", "खाता हटाएँ")}
          body={t(
            "Permanently delete your account, lessons and study materials? Confirm with your password.",
            "खाता, सभी पाठ और पढ़ाई की सामग्री हटाने के लिए पासवर्ड डालें।",
          )}
          yes={t("Delete permanently", "हमेशा के लिए हटाएँ")}
          password={t("Password", "पासवर्ड")}
          run={async (password) => {
            try {
              await api("me", { password }, "DELETE");
            } catch {
              return t(
                "Account was not deleted. Check your password.",
                "पासवर्ड जाँचें। खाता नहीं हटा है।",
              );
            }
            leave();
          }}
          close={() => setDeleting(false)}
        />
      )}
    </main>
  );
}
