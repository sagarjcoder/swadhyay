import type { Account, Lesson, Reminder, ReviewMetrics, Stat, Turn } from "./api";

/** Only highlight a reminder that still matches this account and a due skill. */
export function reminderCourse(me: Account, notice?: Reminder | null, now = Date.now()) {
  if (!me.profile.review_reminders || !notice) return;
  const sent = Date.parse(notice.sent);
  if (!Number.isFinite(sent) || now - sent >= 86_400_000) return;
  const course = me.courses.find((item) => item.id === notice.course);
  const due = course?.stats[notice.skill]?.due;
  if (due && Date.parse(due) <= now) return course;
}

export function hasPendingGrades(l: Lesson) {
  return l.pending_count === undefined
    ? l.turns.some((turn) => turn.assessment === "pending")
    : l.pending_count > 0;
}

// A grade changes evidence without advancing the conversation revision.
export function mergeGrades(current: Lesson, incoming: Lesson): Lesson {
  if (current.id !== incoming.id || current.revision !== incoming.revision)
    return current;
  return {
    ...current,
    stats: incoming.stats,
    insights: incoming.insights,
    turns: incoming.turns,
    placement: incoming.placement,
    pending_count: incoming.pending_count,
  };
}

export const checkStep = (l: Lesson) =>
  l.phase === "welcome"
    ? 0
    : Math.min(
        l.placement.length + (l.skipped?.length ?? 0) + 1,
        l.order.length,
      );

/** A learner can explicitly start a review, even during assisted practice.
 * Automatic navigation leaves a partially answered task in place.
 */
export function dueSkill(l: Lesson, now = Date.now()) {
  let earliest: string | undefined;
  let time = Infinity;
  for (const [key, stat] of Object.entries(l.stats)) {
    if (!stat.due) continue;
    const stamp = Date.parse(stat.due);
    if (stamp <= now && stamp < time) {
      earliest = key;
      time = stamp;
    }
  }
  return earliest;
}

export function shouldResume(l: Lesson) {
  return (
    !l.simulated &&
    !l.placing &&
    !l.ended &&
    !l.support &&
    l.reason !== "due" &&
    !hasPendingGrades(l) &&
    (l.ai || !l.material) &&
    dueSkill(l) !== undefined
  );
}

// Mirror harness.metrics, including outstanding reviews, from the entire course.
export function reviewTotals(stats: Lesson["stats"], now = Date.now()) {
  const totals: ReviewMetrics = {
    due: 0,
    attempts: 0,
    correct: 0,
    retained: 0,
  };
  for (const s of Object.values(stats)) {
    if (s.reviews) {
      totals.due += s.reviews.due;
      totals.attempts += s.reviews.attempts;
      totals.correct += s.reviews.correct;
      totals.retained += s.reviews.retained;
    }
    if (s.due && Date.parse(s.due) <= now) totals.due++;
  }
  return totals;
}

const graded = new Set([
  "correct",
  "partial",
  "wrong",
  "unclear",
  "prediction",
]);
export function isAttempt(turn: Turn) {
  return (
    !turn.simulated &&
    (turn.assessment === "pending" || graded.has(turn.result))
  );
}

export type Evidence = Pick<Turn, "result" | "help" | "independent"> & {
  assessment?: string;
};

export function credit(row: Evidence) {
  if (row.assessment === "pending" || row.result === "pending")
    return "pending";
  if (row.help) return "assisted";
  if (row.result !== "correct" || row.independent === undefined)
    return "unknown";
  return row.independent ? "independent" : "practice";
}

// Requests for a hint, chat and simulations must never displace the last grade.
export function latestEvidence(l: Lesson, skill: string) {
  const last = l.stats[skill].last;
  for (let i = l.turns.length - 1; i >= 0; i--) {
    const row = l.turns[i];
    if (row.skill !== skill || !isAttempt(row)) continue;
    if (last && Date.parse(last.at) > Date.parse(row.at)) break;
    return row;
  }
  return last;
}

export const explained = (s: Stat) =>
  (s.level ?? 0) >= 3 && !s.needs_help && s.last?.independent !== false;
