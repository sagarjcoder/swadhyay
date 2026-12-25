import { Verify } from "./proof";
import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  ChevronLeft,
  Download,
  LogOut,
  Trash2,
} from "lucide-react";
import { api, ApiError, Lang, Profile, words } from "./api";
import { StudyArt } from "./art";

export function Language({
  value,
  change,
  disabled = false,
}: {
  value: Lang;
  change: (x: Lang) => void;
  disabled?: boolean;
}) {
  return (
    <select
      aria-label="Language"
      className="lang"
      disabled={disabled}
      value={value}
      onChange={(e) => change(e.target.value as Lang)}
    >
      <option value="en">English</option>
      <option value="hi">हिन्दी</option>
      <option value="mix">Hinglish</option>
    </select>
  );
}
export function ProfileForm({
  profile,
  language,
  done,
  leave,
}: {
  profile?: Profile;
  language: Lang;
  done: () => void;
  leave: () => void;
}) {
  const [challenge, setChallenge] = useState<{
    email: string;
    recovery?: boolean;
    complete: (proof: Record<string, string>) => Promise<void>;
  } | null>(null);
  const [notice, setNotice] = useState("");
  const [login, setLogin] = useState(false);
  const [step, setStep] = useState(profile ? 1 : 0);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");
  const [lang, setLang] = useState(profile?.language || language);
  const [age, setAge] = useState("");
  const t = (a: string, b: string) => words(lang, a, b);
  const supervised = age
    ? Number(age) < 18
    : !!profile && profile.band !== "18+";
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!step && !login) {
      setStep(1);
      return;
    }
    const raw = Object.fromEntries(new FormData(e.currentTarget));
    const data = {
      name: raw.name,
      age: age ? Number(age) : null,
      background: raw.background,
      interests: raw.interests,
      goal: raw.goal,
      language: lang,
      level: raw.level,
      supervised: !!raw.guardian,
    };
    setBusy(true);
    setError("");
    try {
      if (profile) {
        const band = !age
          ? profile.band
          : Number(age) < 13
            ? "under 13"
            : Number(age) < 18
              ? "13–17"
              : "18+";
        if (band !== profile.band) {
          setChallenge({
            email: profile.email,
            complete: async (proof) => {
              await api("me", { ...data, ...proof }, "PATCH");
              done();
            },
          });
          return;
        }
        await api("me", data, "PATCH");
        done();
        return;
      }
      const credentials = { email: String(raw.email), password: raw.password };
      if (login) {
        const result = await api<{ guardian?: boolean }>("login", credentials);
        if (!result.guardian) {
          done();
          return;
        }
      } else if (!supervised) {
        await api("signup", { ...credentials, profile: data });
        done();
        return;
      }
      setChallenge({
        email: credentials.email,
        complete: async (proof) => {
          if (login) await api("login", { ...credentials, ...proof });
          else await api("signup", { ...credentials, profile: data, ...proof });
          done();
        },
      });
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 409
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
  async function remove(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const password = String(
      new FormData(e.currentTarget).get("confirmPassword") || "",
    );
    if (!password) return;
    try {
      await api("me", { password }, "DELETE");
      leave();
    } catch {
      setError(
        t(
          "Account was not deleted. Check your password.",
          "पासवर्ड जाँचें। खाता नहीं हटा है।",
        ),
      );
    }
  }
  return (
    <main className="auth">
      <section className="intro">
        <span className="eyebrow">
          {t("Your personal tutor", "आपका निजी शिक्षक")}
        </span>
        <h1>
          {t("Learn by ", "सीखें, ")}
          <em>{t("explaining.", "समझाकर।")}</em>
        </h1>
        <p>
          {t(
            "Pick a topic. Think out loud. Your tutor learns where you need a nudge and what you’re ready for next.",
            "विषय चुनें और अपनी सोच समझाएँ। आपके जवाबों से तय होगा कि अगला सवाल क्या हो।",
          )}
        </p>
        <StudyArt />
      </section>
      <section className="authSheet">
        <div className="spread">
          <span className="eyebrow">
            {profile
              ? t("Your account", "आपका खाता")
              : login
                ? t("Welcome back", "फिर स्वागत है")
                : t("Step ", "चरण ") + (step + 1) + " / 2"}
          </span>
          <Language value={lang} change={setLang} />
        </div>
        {challenge && (
          <Verify
            email={challenge.email}
            recovery={challenge.recovery}
            t={t}
            submit={challenge.complete}
            cancel={() => setChallenge(null)}
          />
        )}
        <div hidden={!!challenge}>
          {notice && <p role="status">{notice}</p>}
          <h2>
            {profile
              ? t("Learning profile", "सीखने की प्रोफ़ाइल")
              : step
                ? t("What brings you here?", "आप क्या सीखना चाहते हैं?")
                : login
                  ? t("Sign in", "साइन इन करें")
                  : t("Create your account", "अपना खाता बनाएँ")}
          </h2>
          <form onSubmit={send}>
            {!profile && (
              <div hidden={!!step}>
                <label>
                  {t("Email", "ईमेल")}
                  <input
                    type="email"
                    name="email"
                    required
                    autoComplete="email"
                    placeholder="you@example.com"
                  />
                </label>
                <label>
                  {t("Password", "पासवर्ड")}
                  <input
                    type="password"
                    name="password"
                    required
                    minLength={10}
                    maxLength={128}
                    autoComplete={login ? "current-password" : "new-password"}
                    placeholder={t("At least 10 characters", "कम से कम 10 अक्षर")}
                  />
                </label>
              </div>
            )}
            {!!step && (
              <>
                <div className="pair">
                  <label>
                    {t("First name", "नाम")}
                    <input
                      name="name"
                      required
                      defaultValue={profile?.name}
                      maxLength={50}
                      placeholder={t("Your name", "आपका नाम")}
                    />
                  </label>
                  <label>
                    {t("Age", "उम्र")}
                    <input
                      type="number"
                      name="age"
                      min="1"
                      max="120"
                      required={!profile}
                      placeholder={profile?.band || "18"}
                      value={age}
                      onChange={(e) => setAge(e.target.value)}
                    />
                  </label>
                </div>
                <small>
                  {t(
                    "Only your age range is saved.",
                    "केवल आयु वर्ग सहेजा जाता है।",
                  )}
                </small>
                {supervised && (
                  <label className="check">
                    <input
                      name="guardian"
                      required
                      type="checkbox"
                      defaultChecked={profile?.supervised}
                    />
                    {t(
                      "I am the supervising parent or guardian.",
                      "मैं देखरेख करने वाला अभिभावक हूँ।",
                    )}
                  </label>
                )}
                <label>
                  {t("What do you do?", "आप क्या करते हैं?")}
                  <input
                    name="background"
                    defaultValue={profile?.background}
                    maxLength={100}
                    placeholder={t(
                      "Student, developer, curious reader…",
                      "विद्यार्थी, इंजीनियर…",
                    )}
                  />
                </label>
                <label>
                  {t("Interests (optional)", "रुचियाँ (वैकल्पिक)")}
                  <input
                    name="interests"
                    maxLength={120}
                    defaultValue={profile?.interests}
                    placeholder={t(
                      "Cricket, coding, cooking…",
                      "क्रिकेट, कोडिंग, खाना बनाना…",
                    )}
                  />
                </label>
                <label>
                  {t("What’s your goal?", "आपका लक्ष्य क्या है?")}
                  <input
                    required
                    name="goal"
                    maxLength={140}
                    defaultValue={profile?.goal}
                    placeholder={t("Apply new ideas at work", "नई चीज़ें समझना")}
                  />
                </label>
                <label>
                  {t("Starting style", "शुरुआती शैली")}
                  <select
                    name="level"
                    defaultValue={profile?.level || "regular"}
                  >
                    <option value="starter">
                      {t("Simple, everyday examples", "सरल रोज़मर्रा के उदाहरण")}
                    </option>
                    <option value="regular">
                      {t("Build from the basics", "बुनियाद से शुरुआत")}
                    </option>
                    <option value="advanced">
                      {t("Technical challenges", "तकनीकी चुनौतियाँ")}
                    </option>
                  </select>
                </label>
                <small>
                  {t(
                    "Topics, answers and learning preferences go to Sarvam for tutoring. Lessons are saved to your account. Avoid sensitive details.",
                    "विषय, उत्तर और पसंद सीखने के लिए Sarvam को भेजे जाते हैं। पाठ आपके खाते में सहेजे जाते हैं। निजी जानकारी न लिखें।",
                  )}
                </small>
              </>
            )}
            {error && <p role="alert">{error}</p>}
            <button className="primary full" disabled={busy}>
              {busy
                ? "…"
                : profile
                  ? t("Save changes", "सहेजें")
                  : login
                    ? t("Sign in", "साइन इन")
                    : step
                      ? t("Start learning", "सीखना शुरू करें")
                      : t("Continue", "आगे बढ़ें")}
              <ArrowRight size={18} />
            </button>
          </form>
          {login && (
            <button
              type="button"
              className="link top"
              onClick={() => {
                setError("");
                setNotice("");
                setChallenge({
                  email: "",
                  recovery: true,
                  complete: async (proof) => {
                    await api("reset-password", proof);
                    setNotice(
                      t(
                        "Password updated. Sign in again.",
                        "पासवर्ड बदल गया। फिर साइन इन करें।",
                      ),
                    );
                    setChallenge(null);
                  },
                });
              }}
            >
              {t("Forgot password?", "पासवर्ड भूल गए?")}
            </button>
          )}
          {profile && deleting && (
            <form onSubmit={remove} className="note">
              <label>
                {t(
                  "Permanently delete your account and all lessons? Confirm with your password.",
                  "खाता और सभी पाठ हटाने के लिए पासवर्ड डालें।",
                )}
                <input
                  type="password"
                  name="confirmPassword"
                  required
                  autoComplete="current-password"
                />
              </label>
              <div className="row">
                <button className="link danger">
                  {t("Delete permanently", "हमेशा के लिए हटाएँ")}
                </button>
                <button
                  type="button"
                  className="link"
                  onClick={() => setDeleting(false)}
                >
                  {t("Cancel", "रद्द")}
                </button>
              </div>
            </form>
          )}
          {profile ? (
            <div className="row wrap top">
              <a className="link" download="swadhyay.json" href="/v1/export">
                <Download size={16} />
                {t("Export", "डाउनलोड")}
              </a>
              <button
                className="link"
                onClick={async () => {
                  await api("logout", {});
                  leave();
                }}
              >
                <LogOut size={16} />
                {t("Sign out", "साइन आउट")}
              </button>
              <button className="link danger" onClick={() => setDeleting(true)}>
                <Trash2 size={16} />
                {t("Delete account", "खाता हटाएँ")}
              </button>
            </div>
          ) : step ? (
            <button className="link top" onClick={() => setStep(0)}>
              <ChevronLeft size={17} />
              {t("Back", "पीछे")}
            </button>
          ) : (
            <p className="switch">
              {login
                ? t("New here?", "नए हैं?")
                : t("Already have an account?", "पहले से खाता है?")}{" "}
              <button
                onClick={() => {
                  setLogin(!login);
                  setNotice("");
                  setError("");
                }}
              >
                {login ? t("Sign up", "खाता बनाएँ") : t("Sign in", "साइन इन")}
              </button>
            </p>
          )}
        </div>
      </section>
    </main>
  );
}
