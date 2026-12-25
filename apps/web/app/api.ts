export type Lang = "en" | "hi" | "mix";
export type Profile = {
  reply_style?: { prefix?: string; suffix?: string };
  name: string;
  email: string;
  interests?: string;
  background: string;
  goal: string;
  level: string;
  language: Lang;
  band: string;
  supervised: boolean;
};
export type Stat = {
  due: string | null;
  level: number | null;
  preferred: string | null;
  needs_help: boolean;
  wins: number;
  last?: { at: string; id: string; result: string; help: string };
};
export type Course = {
  id: string;
  title: string;
  metrics?: {
    due: number;
    attempts: number;
    correct: number;
    retained: number;
  };
  stats: Record<string, Stat>;
  mode: string;
  ended: boolean;
  placing: boolean;
};
export type Account = { profile: Profile; courses: Course[]; ai: boolean };
export type Turn = {
  id: string;
  language?: Lang;
  question: string;
  text: string;
  note: string;
  spoken_note?: string;
  help: string;
  result: string;
  skill: string;
  channel: string;
  simulated: boolean;
  at: string;
  assessment: string;
};
export type Lesson = Course & {
  agent?: boolean;
  explored?: number;
  purpose?: string;
  preferences?: string[];
  decoration?: { prefix?: string; suffix?: string };
  opening?: string | null;
  approach?: string;
  invite?: boolean;
  support: string;
  revision: number;
  turns: Turn[];
  skill: string;
  order: string[];
  titles: Record<string, string>;
  reason: string;
  strategy: string;
  language: Lang;
  level: string;
  question: string;
  scenario: string;
  choices: string[];
  phase: string;
  simulated: boolean;
  editable: boolean;
  ai: boolean;
  quick?: string;
  notice?: string;
  skipped?: string[];
  placement: { skill: string; result: string; help: string }[];
};
export class ApiError extends Error {
  constructor(
    public status: number,
    detail: string,
  ) {
    super(detail);
  }
}
export async function api<T>(
  path: string,
  data?: unknown,
  method = data ? "POST" : "GET",
): Promise<T> {
  const r = await fetch("/v1/" + path, {
    method,
    cache: "no-store",
    headers: { "Content-Type": "application/json", "x-swadhyay": "1" },
    body: data ? JSON.stringify(data) : undefined,
  });
  const json = await r.json().catch(() => ({}));
  if (!r.ok)
    throw new ApiError(
      r.status,
      typeof json.detail === "string"
        ? json.detail
        : "Please check your input.",
    );
  return json as T;
}
export const words = (l: Lang, en: string, hi: string, mix?: string) =>
  l === "hi" ? hi : l === "mix" && mix ? mix : en;
