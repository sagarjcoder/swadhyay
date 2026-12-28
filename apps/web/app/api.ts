import type { Lang } from "./languages";
export type { Lang } from "./languages";
export { words } from "./languages";
export type Profile = {
  review_reminders?: boolean;
  time_zone?: string;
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
export type ReviewMetrics = {
  due: number;
  attempts: number;
  correct: number;
  retained: number;
};
export type Stat = {
  reviews?: ReviewMetrics;
  due: string | null;
  level: number | null;
  preferred: string | null;
  needs_help: boolean;
  wins: number;
  last?: {
    at: string;
    id: string;
    result: string;
    help: string;
    independent?: boolean;
  };
};
/** An exact quote on one page of the learner's file. The server checks every quote. */
export type Citation = { page: number; quote: string };
/** The pages a lesson is about. */
export type MaterialRef = {
  id: string;
  name: string;
  page_count: number;
  first_page: number;
  last_page: number;
};
export type Material = {
  id: string;
  name: string;
  mime: string;
  source_language: string;
  status: "queued" | "processing" | "ready" | "failed";
  error: string | null;
  created: string;
  /** Null until the file is ready. */
  page_count: number | null;
  blank_pages: number[];
};
export type Course = {
  id: string;
  title: string;
  material?: MaterialRef | null;
  metrics?: ReviewMetrics;
  stats: Record<string, Stat>;
  mode: string;
  ended: boolean;
  placing: boolean;
};
export type Reminder = { course: string; skill: string; sent: string };
export type Account = {
  profile: Profile;
  courses: Course[];
  ai: boolean;
  reminder?: Reminder | null;
};
export type Rating = "low" | "medium" | "high";
export type Outcomes = Record<string, { reviews: number; retained: number }>;
export type LearningInsights = {
  basis: null | {
    move: string;
    reviews: number;
    retained: number;
    version: number | null;
    rating?: Rating;
    outcome?: string;
    status?: string;
    idea_id?: string | null;
  };
  versions: Outcomes;
  calibration: Partial<Record<Rating, { correct: number; total: number }>>;
  ideas: {
    id: string;
    claim: string;
    latest: string;
    status: string;
    seen: number;
    updated: string;
  }[];
  outcomes: { questions: Outcomes; strategies: Outcomes };
};
export type Turn = {
  self_rating?: Rating;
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
  /** Set after grading. Older turns do not have it. */
  independent?: boolean;
  review_due?: string;
  fresh_task?: boolean;
  strategy_verified?: boolean;
  /** The sources of `question`. */
  citations?: Citation[];
};
export type Lesson = Course & {
  insights?: LearningInsights;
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
  pending_count?: number;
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
  placement: { id?: string; skill: string; result: string; help: string }[];
  /** The sources of the current reply. */
  citations?: Citation[];
  skill_sources?: Record<string, Citation>;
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
  return read<T>(
    await fetch("/v1/" + path, {
      method,
      cache: "no-store",
      headers: { "Content-Type": "application/json", "x-swadhyay": "1" },
      body: data ? JSON.stringify(data) : undefined,
    }),
  );
}
/** Returns the JSON of a response, or throws its status. */
export async function read<T>(r: Response): Promise<T> {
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
