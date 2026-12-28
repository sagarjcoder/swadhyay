import test from "node:test";
import assert from "node:assert/strict";
import {
  checkStep,
  credit,
  dueSkill,
  explained,
  hasPendingGrades,
  isAttempt,
  latestEvidence,
  mergeGrades,
  reminderCourse,
  reviewTotals,
  shouldResume,
} from "../app/progress.ts";

test("late grades refresh the map only for the same course and revision", () => {
  const current = {id:"lesson",revision:3,question:"Try another case"};
  const insights = {calibration:{high:{correct:0,total:1}}};
  const update = {...current, question:"Late reply", insights};
  const merged = mergeGrades(current,update);
  assert.deepEqual(merged.insights, insights);
  assert.equal(merged.question, current.question);
  assert.equal(mergeGrades(current,{...update, revision:2}), current);
  assert.equal(mergeGrades(current,{...update, id:"another"}), current);
});

const at = "2024-12-20T10:00:00Z";
const turn = {
  id: "a",
  skill: "force",
  result: "correct",
  assessment: "prism",
  help: "",
  independent: true,
  at,
};
const lesson = {
  id: "course",
  revision: 4,
  order: ["force", "direction", "objects", "mass"],
  phase: "open",
  question: "Which force?",
  skill: "force",
  turns: [turn],
  placement: [],
  pending_count: 0,
  stats: {
    force: { level: 3, due: at, last: turn },
    mass: { level: null, due: null },
  },
};

test("welcome and help do not advance placement, a skip does", () => {
  assert.equal(checkStep({ ...lesson, phase: "welcome" }), 0);
  assert.equal(checkStep({ ...lesson, support: "hint" }), 1);
  const next = { ...lesson, placement: [turn], skipped: ["mass"] };
  assert.equal(checkStep(next), 3);
  assert.equal(
    checkStep({ ...next, skipped: ["mass", "objects", "direction"] }),
    4,
  );
});

test("outstanding grades can fall outside the recent turn window", () => {
  assert.equal(hasPendingGrades({ ...lesson, pending_count: 1 }), true);
  const pending = [{ assessment: "pending" }];
  assert.equal(hasPendingGrades({ turns: pending }), true);
  assert.equal(hasPendingGrades({ turns: pending, pending_count: 0 }), false);
});

test("polling merges evidence without replacing the current question or focus", () => {
  const update = {
    ...lesson,
    skill: "mass",
    question: "Wrong task",
    placement: [turn],
    pending_count: 1,
  };
  const merged = mergeGrades(lesson, update);
  assert.equal(merged.skill, lesson.skill);
  assert.equal(merged.question, lesson.question);
  assert.deepEqual(merged.placement, [turn]);
  assert.equal(merged.pending_count, 1);
});

test("a late grade cannot revive a corrected answer or cross courses", () => {
  const corrected = {
    ...lesson,
    revision: 5,
    turns: [{ ...turn, id: "replacement" }],
  };
  assert.equal(mergeGrades(corrected, lesson), corrected);
  assert.equal(mergeGrades(lesson, { ...lesson, id: "other" }), lesson);
});

test("correctness alone is insufficient evidence of independent recall", () => {
  assert.equal(credit(turn), "independent");
  assert.equal(credit({ ...turn, independent: undefined }), "unknown");
  assert.equal(credit({ ...turn, independent: false }), "practice");
  assert.equal(credit({ ...turn, help: "hint" }), "assisted");
  assert.equal(credit({ ...turn, assessment: "pending" }), "pending");
});

test("help, simulation and chat never replace graded evidence", () => {
  const others = [
    { ...turn, simulated: true },
    { ...turn, result: "hint" },
    { ...turn, result: "conversation" },
  ];
  assert.equal(others.some(isAttempt), false);
  assert.equal(latestEvidence({ ...lesson, turns: others }, "force"), turn);
  const newer = { ...turn, at: "2024-12-21T01:30:00Z", assessment: "pending" };
  assert.equal(
    latestEvidence({ ...lesson, turns: [turn, newer, ...others] }, "force"),
    newer,
  );
});

test("the recap excludes an assisted attempt even with an earlier high level", () => {
  const stat = lesson.stats.force;
  assert.equal(explained(stat), true);
  assert.equal(explained({ ...stat, needs_help: true }), false);
  assert.equal(
    explained({ ...stat, last: { ...turn, independent: false } }),
    false,
  );
});

test("review totals include all outcomes and outstanding deadlines once", () => {
  const stats = {
    force: {
      due: at,
      reviews: { due: 2, attempts: 2, correct: 1, retained: 1 },
    },
    mass: {
      due: "2024-12-20T17:00:00+05:30",
      reviews: { due: 1, attempts: 1, correct: 1, retained: 0 },
    },
  };
  assert.deepEqual(reviewTotals(stats, Date.parse(at)), {
    due: 4,
    attempts: 3,
    correct: 2,
    retained: 1,
  });
  assert.equal(reviewTotals(lesson.stats, Date.parse(at) - 1).due, 0);
});

test("review navigation respects the oldest due skill and protects a session in progress", () => {
  const l = {
    ...lesson,
    stats: { ...lesson.stats, mass: { due: "2024-12-20T14:00:00+05:30" } },
  };
  assert.equal(dueSkill(l, Date.parse(at)), "mass");
  assert.equal(shouldResume(l), true);
  for (const state of [
    { support: "hint" },
    { placing: true },
    { ended: true },
    { simulated: true },
    { pending_count: 1 },
    { reason: "due" },
    { material: {}, ai: false },
  ])
    assert.equal(shouldResume({ ...l, ...state }), false);
});

test("reminders only highlight the matching due skill with current consent", () => {
  const now = Date.parse(at);
  const course = { id: "physics", stats: { force: { due: at } } };
  const me = { profile: { review_reminders: true }, courses: [course] };
  const notice = { course: "physics", skill: "force", sent: at };
  assert.equal(reminderCourse(me, notice, now), course);
  assert.equal(reminderCourse(me, { ...notice, course: "other" }, now), undefined);
  assert.equal(reminderCourse(me, { ...notice, skill: "mass" }, now), undefined);
  assert.equal(reminderCourse(me, notice, now + 86_400_000), undefined);
  course.stats.force.due = null;
  assert.equal(reminderCourse(me, notice, now), undefined);
  course.stats.force.due = at;
  me.profile.review_reminders = false;
  assert.equal(reminderCourse(me, notice, now), undefined);
});
