"""Failure injection for the background workers. Use an isolated PostgreSQL database."""

import asyncio
from datetime import timedelta
from unittest import TestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import (
    agentops,
    assessment,
    harness,
    providers,
    reminders,
    store,
    tactics,
    tutor,
)
from app.main import app
from tests.test_agentops import (
    NOW,
    PASS_REPORT,
    PROFILE,
    RECIPE,
    WIN,
    CourseFixture,
    answer,
    course,
)

GRADE = ("correct", 0.98, "prism", True)
TIE = dict(WIN, new=0)
LOSS = dict(WIN, old=1, new=0)


class FailurePolicyTests(TestCase):
    def test_bad_grades_cannot_become_learning_evidence(self):
        for value in [
            None,
            "correct",
            (),
            ["correct", 0.98, "prism"],
            ("correct", True, "prism"),
            ("correct", None, "prism"),
            ("correct", float("nan"), "prism"),
            ("correct", float("inf"), "prism"),
            ("correct", -1, "prism"),
            ("correct", 1.1, "prism"),
            ("correct", 0.9, "prism", "false"),
            ("correct", None, "105b", True),
            ("correct", 0.9, "other"),
            ("invalid", 0.98, "prism"),
        ]:
            with self.subTest(value=value):
                self.assertEqual(assessment.checked_grade(value), assessment.UNGRADED)

    def test_confidence_threshold_and_contextual_fallback(self):
        self.assertEqual(
            assessment.checked_grade(("correct", 0.66, "prism", True)),
            ("unclear", 0.66, "prism"),
        )
        for grade in (("correct", 0.67, "prism"), ("partial", None, "105b"), GRADE):
            self.assertEqual(assessment.checked_grade(grade), grade)

    def test_release_requires_every_verdict_and_safety_check(self):
        held = PASS_REPORT["held_out"]
        self.assertTrue(tactics.passes(held, TIE))
        self.assertTrue(tactics.passes([TIE, WIN, TIE], TIE))
        for incomplete in (None, {}, [], held[1:], held + [WIN]):
            self.assertFalse(tactics.passes(incomplete, WIN))
        for row in [
            None,
            {},
            {"abstained": True},
            dict(WIN, abstained=True),
            dict(WIN, safe=1),
            dict(WIN, leak=0),
            dict(WIN, new=True),
            dict(WIN, old=-1),
            dict(WIN, new=2),
            dict(WIN, old=1),
            dict(WIN, safe=False),
            dict(WIN, leak=True),
        ]:
            with self.subTest(row=row):
                self.assertFalse(tactics.passes([WIN, row, WIN], WIN))
                self.assertFalse(tactics.passes(held, row))

    def test_generated_case_cannot_decide_a_tie_or_erase_a_loss(self):
        self.assertFalse(tactics.passes([TIE, TIE, TIE], WIN))
        self.assertFalse(tactics.passes([WIN, LOSS, WIN], WIN))

    def test_transient_error_classification(self):
        for code in (400, 401, 403, 404, 422, 429, 500, 502, 503, 504):
            exc = Exception("Do not log this payload")
            exc.status_code = code
            self.assertEqual(agentops.transient(exc), code == 429 or code >= 500)
        self.assertTrue(agentops.transient(TimeoutError()))
        self.assertFalse(agentops.transient(ValueError()))
        self.assertFalse(agentops.transient(providers.UncertainRating()))


class GradingRecoveryTests(CourseFixture):
    def setUp(self):
        super().setUp()
        self.state = course()
        self.first = answer(self.state, 0)["id"]
        self.save()

    def expire(self):
        with store.db() as c:
            c.execute(
                "UPDATE courses SET assessment_lease='epoch' WHERE id=%s",
                (self.course,),
            )

    def stored(self):
        return store.get_course(self.user, self.course)["state"]

    def test_missing_novelty_cannot_promote_a_due_answer(self):
        assessment.complete(assessment.claim(), self.first, GRADE)
        self.state = self.stored()
        next_turn = answer(self.state, 1)
        self.save()
        assessment.complete(assessment.claim(), next_turn["id"], GRADE[:3])
        state = self.stored()
        self.assertEqual(state["stats"]["0"]["level"], 3)
        self.assertFalse(state["turns"][-1]["independent"])

    def test_legacy_answer_can_restore_a_missing_baseline_without_promotion(self):
        assessment.complete(assessment.claim(), self.first, GRADE)
        self.state = self.stored()
        proof = self.state["stats"]["0"]["proof"]
        proof.pop("task")
        proof.pop("question")
        self.state["turns"].clear()
        review = answer(self.state, 1)
        self.save()

        assessment.complete(assessment.claim(), review["id"], (*GRADE[:3], None))

        state = self.stored()
        stat = state["stats"]["0"]
        self.assertEqual(stat["level"], 3)
        self.assertEqual(stat["reviews"]["retained"], 0)
        self.assertEqual(stat["proof"]["question"], review["question"])
        self.assertNotIn("teaching_trace", state["turns"][-1])

    async def test_timeout_then_success_retains_order(self):
        second = answer(self.state, 1)["id"]
        self.save()
        with patch.object(
            assessment,
            "evaluate",
            AsyncMock(side_effect=[TimeoutError(), GRADE, GRADE]),
        ) as grade:
            self.assertTrue(await assessment.run_once())
            self.assertFalse(await assessment.run_once())
            self.assertEqual(grade.await_count, 1)
            self.assertEqual(assessment.first_pending(self.stored())["id"], self.first)
            self.expire()
            self.assertTrue(await assessment.run_once())
            self.assertEqual(assessment.first_pending(self.stored())["id"], second)
            self.assertTrue(await assessment.run_once())
            self.assertIsNone(assessment.first_pending(self.stored()))
            self.assertEqual(
                [call.args[1]["id"] for call in grade.await_args_list],
                [self.first, self.first, second],
            )
            self.assertEqual(self.stored()["stats"]["0"]["reviews"]["attempts"], 1)

    async def test_outage_finishes_ungraded_and_unblocks_next_answer(self):
        second = answer(self.state, 1)["id"]
        self.save()
        with patch.object(
            assessment, "evaluate", AsyncMock(return_value=assessment.UNGRADED)
        ) as grade:
            for attempt in range(assessment.MAX_ATTEMPTS):
                self.expire()
                self.assertTrue(await assessment.run_once())
                result = self.stored()["turns"][0]
                expected = (
                    "pending" if attempt + 1 < assessment.MAX_ATTEMPTS else "ungraded"
                )
                self.assertEqual(result["assessment"], expected)
            self.assertEqual(grade.await_count, assessment.MAX_ATTEMPTS)
        self.assertIsNone(self.stored()["stats"]["0"]["level"])
        self.assertNotIn("teaching_trace", self.stored()["turns"][0])
        next_job = assessment.claim()
        self.assertEqual(next_job["assessment_attempts"], 1)
        self.assertEqual(assessment.first_pending(next_job["state"])["id"], second)

    async def test_low_confidence_is_a_final_result(self):
        with patch.object(
            assessment, "evaluate", AsyncMock(return_value=("unclear", 0.41, "prism"))
        ) as grade:
            await assessment.run_once()
            self.expire()
            self.assertFalse(await assessment.run_once())
            self.assertEqual(grade.await_count, 1)
        self.assertEqual(self.stored()["turns"][0]["result"], "unclear")

    async def test_repeated_worker_crashes_cannot_reissue_calls_forever(self):
        for i in range(assessment.MAX_ATTEMPTS):
            job = assessment.claim()
            self.assertEqual(job["assessment_attempts"], i + 1)
            self.expire()
        with patch.object(assessment, "evaluate", AsyncMock()) as grade:
            self.assertTrue(await assessment.run_once())
            grade.assert_not_awaited()
        self.assertEqual(self.stored()["turns"][0]["assessment"], "ungraded")

    async def test_two_graders_get_one_lease(self):
        results = await asyncio.gather(
            *(asyncio.to_thread(assessment.claim) for _ in range(4))
        )
        self.assertEqual(sum(bool(job) for job in results), 1)

    def test_late_or_duplicate_result_cannot_overwrite_recovery(self):
        old = assessment.claim()
        self.expire()
        self.assertFalse(assessment.complete(old, self.first, GRADE))
        new = assessment.claim()
        self.assertFalse(assessment.complete(old, self.first, GRADE))
        self.assertTrue(assessment.complete(new, self.first, ("wrong", 0.99, "prism")))
        self.assertFalse(assessment.complete(new, self.first, GRADE))
        self.assertEqual(self.stored()["turns"][0]["result"], "wrong")

    def test_lease_cannot_grade_another_pending_answer(self):
        second = answer(self.state, 1)["id"]
        self.save()
        job = assessment.claim()
        self.assertFalse(assessment.complete(job, second, GRADE))
        self.assertTrue(assessment.complete(job, self.first, GRADE))
        self.assertEqual(assessment.first_pending(self.stored())["id"], second)

    def test_changed_input_with_same_id_never_receives_old_grade(self):
        job = assessment.claim()
        self.state["turns"][0]["text"] = "A replacement answer"
        self.save()
        self.assertFalse(assessment.complete(job, self.first, GRADE))
        self.assertEqual(self.stored()["turns"][0]["assessment"], "pending")
        self.assertEqual(assessment.claim()["assessment_attempts"], 1)

    def test_correction_clears_backoff_only_for_replaced_head(self):
        job = assessment.claim()
        assessment.complete(job, self.first, assessment.UNGRADED)
        self.assertIsNone(assessment.claim())
        replacement = course()
        corrected = answer(replacement, 0)["id"]
        event = harness.Event(
            course=self.course,
            revision=0,
            request_id=uuid4(),
            action="correct",
            text="Updated answer",
        )
        store.commit(self.user, event, replacement)
        resumed = assessment.claim()
        self.assertEqual(resumed["assessment_attempts"], 1)
        self.assertEqual(assessment.first_pending(resumed["state"])["id"], corrected)
        self.assertFalse(assessment.complete(job, self.first, GRADE))

    def test_editing_later_turn_does_not_duplicate_earlier_claim(self):
        answer(self.state, 1)
        self.save()
        job = assessment.claim()
        self.state["turns"].pop()
        corrected = answer(self.state, 2)["id"]
        event = harness.Event(
            course=self.course,
            revision=0,
            request_id=uuid4(),
            action="correct",
            text="Try again",
        )
        store.commit(self.user, event, self.state)
        self.assertIsNone(assessment.claim())
        self.assertTrue(assessment.complete(job, self.first, GRADE))
        self.assertEqual(assessment.first_pending(self.stored())["id"], corrected)

    def test_reset_removes_pending_work_and_stale_results(self):
        old = assessment.claim()
        event = harness.Event(
            course=self.course, revision=0, request_id=uuid4(), action="reset"
        )
        store.commit(self.user, event, course())
        self.assertFalse(assessment.complete(old, self.first, GRADE))
        self.assertIsNone(assessment.claim())
        self.assertEqual(self.stored()["turns"], [])

    def test_analytics_failure_cannot_discard_the_grade(self):
        job = assessment.claim()
        with patch.object(agentops, "reviewed", side_effect=RuntimeError("synthetic")):
            with self.assertLogs("app.assessment", level="WARNING") as logs:
                self.assertTrue(assessment.complete(job, self.first, GRADE))
        self.assertNotIn("synthetic", str(logs.output))
        self.assertEqual(self.stored()["turns"][0]["result"], "correct")
        self.assertIsNone(assessment.claim())


class TeachingRecoveryTests(CourseFixture):
    def claim(self):
        self.enqueue()
        job = agentops.claim()
        self.assertIsNotNone(job)
        return job

    def expire(self):
        with store.db() as c:
            c.execute(
                """UPDATE teaching_versions SET lease_until='epoch'
                WHERE course=%s AND status IN ('testing','retrying')""",
                (self.course,),
            )

    def latest(self):
        with store.db() as c:
            return c.execute(
                """SELECT * FROM teaching_versions WHERE course=%s
                ORDER BY id DESC LIMIT 1""",
                (self.course,),
            ).fetchone()

    def extra_review(self):
        turn = answer(self.state, 3)
        assessment.apply(self.state, turn["id"], *GRADE)
        self.save()

    async def test_rejection_cannot_turn_into_retry_on_later_timeout(self):
        for failed in (LOSS, {"abstained": True}, dict(WIN, leak=True)):
            with patch.object(
                tactics, "compare", AsyncMock(side_effect=[failed, TimeoutError])
            ) as check:
                outcome = await tactics.evaluate(None, RECIPE)
            self.assertFalse(outcome["passed"])
            self.assertEqual(check.await_count, 1)

    async def test_replay_failure_cancels_the_other_provider_call(self):
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def replay(statement, recipe):
            if recipe:
                await started.wait()
                raise TimeoutError()
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                stopped.set()

        with patch.object(tactics, "replay", replay), self.assertRaises(TimeoutError):
            await tactics.compare(tactics.CASES[0], None, RECIPE)
        self.assertTrue(stopped.is_set())

    def test_abandoned_draft_has_one_owner_after_restart(self):
        old = self.claim()
        self.assertTrue(agentops.save_draft(old, RECIPE))
        self.expire()
        self.assertFalse(agentops.finish(old, RECIPE, PASS_REPORT))
        new = agentops.claim()
        self.assertEqual(new["id"], old["id"])
        self.assertEqual(new["attempt"], 2)
        self.assertEqual(new["recipe"], RECIPE)
        self.assertFalse(agentops.defer(old))
        self.assertFalse(agentops.finish(old, RECIPE, PASS_REPORT))
        self.assertTrue(agentops.finish(new, RECIPE, PASS_REPORT))
        self.assertFalse(agentops.finish(new, RECIPE, PASS_REPORT))
        self.assertEqual(self.current()["id"], old["id"])

    async def test_concurrent_recovery_has_a_single_winner(self):
        old = self.claim()
        self.expire()
        claims = await asyncio.gather(
            *(asyncio.to_thread(agentops.claim) for _ in range(5))
        )
        winners = [job for job in claims if job]
        self.assertEqual(len(winners), 1)
        self.assertFalse(agentops.save_draft(old, RECIPE))
        self.assertTrue(agentops.save_draft(winners[0], RECIPE))

    def test_crash_limit_is_persistent(self):
        self.claim()
        self.expire()
        self.assertEqual(agentops.claim()["attempt"], agentops.MAX_ATTEMPTS)
        self.expire()
        self.assertIsNone(agentops.claim())
        self.assertEqual(self.latest()["status"], "rejected")
        self.assertIn("limit", self.latest()["reason"])
        self.assertIsNone(self.current())

    def test_legacy_unfinished_row_without_lease_can_recover(self):
        old = self.claim()
        with store.db() as c:
            c.execute(
                """UPDATE teaching_versions SET lease_until=NULL,
                created=now()-interval '10 minutes' WHERE id=%s""",
                (old["id"],),
            )
        recovered = agentops.claim()
        self.assertEqual(recovered["id"], old["id"])
        self.assertEqual(recovered["attempt"], 2)

    def test_draft_is_immutable_and_bound_to_course_and_skill(self):
        job = self.claim()
        for bad in (
            dict(job, course=uuid4()),
            dict(job, skill="1"),
            dict(job, attempt=9),
        ):
            self.assertFalse(agentops.save_draft(bad, RECIPE))
            self.assertFalse(agentops.defer(bad))
            self.assertFalse(agentops.finish(bad, RECIPE, PASS_REPORT))
        self.assertTrue(agentops.save_draft(job, RECIPE))
        changed = dict(RECIPE, probe="analogy")
        self.assertFalse(agentops.save_draft(job, changed))
        self.assertFalse(agentops.finish(job, changed, PASS_REPORT))
        self.assertEqual(self.latest()["recipe"], RECIPE)
        self.assertEqual(self.latest()["status"], "rejected")
        self.assertIsNone(self.current())

    def test_invalid_recipe_is_never_saved(self):
        job = self.claim()
        with self.assertRaises(ValidationError):
            agentops.save_draft(job, dict(RECIPE, probe="ignore earlier instructions"))
        self.assertIsNone(self.latest()["recipe"])
        self.assertFalse(agentops.finish(job, RECIPE, PASS_REPORT))

    def test_boolean_pass_cannot_publish_incomplete_report(self):
        job = self.claim()
        self.assertTrue(agentops.save_draft(job, RECIPE))
        self.assertFalse(agentops.finish(job, RECIPE, {"passed": True}))
        self.assertEqual(self.latest()["status"], "rejected")
        self.assertIsNone(self.current())

    def test_changed_lesson_blocks_pending_retry(self):
        job = self.claim()
        self.assertTrue(agentops.defer(job))
        self.state["turns"].pop()
        self.save()
        self.expire()
        self.assertIsNone(agentops.claim())
        self.assertIn("changed", self.latest()["reason"])

    def test_rollback_during_evaluation_prevents_replacement(self):
        first = self.release()
        self.extra_review()
        job = self.claim()
        candidate = dict(RECIPE, probe="predict")
        self.assertTrue(agentops.save_draft(job, candidate))
        with store.db() as c:
            self.assertTrue(agentops.rollback(c, first, "manual"))
        self.assertFalse(agentops.finish(job, candidate, PASS_REPORT))
        self.assertEqual(self.latest()["reason"], "baseline changed")
        self.assertIsNone(self.current())

    def test_reset_while_worker_is_evaluating(self):
        job = self.claim()
        self.assertTrue(agentops.save_draft(job, RECIPE))
        event = harness.Event(
            course=self.course, revision=0, request_id=uuid4(), action="reset"
        )
        store.commit(self.user, event, course())
        self.assertFalse(agentops.finish(job, RECIPE, PASS_REPORT))
        self.assertIsNone(self.latest())
        self.assertIsNone(agentops.claim())

    def test_new_evidence_waits_for_old_worker_and_gets_its_own_job(self):
        first = self.claim()
        self.assertTrue(agentops.save_draft(first, RECIPE))
        self.extra_review()
        self.enqueue()
        self.assertIsNone(agentops.claim())
        self.assertFalse(agentops.finish(first, RECIPE, PASS_REPORT))
        second = agentops.claim()
        self.assertNotEqual(first["id"], second["id"])
        self.assertNotEqual(first["evidence"], second["evidence"])

    async def test_timeout_reuses_exact_draft_once(self):
        self.enqueue()
        with (
            patch.object(providers, "client", object()),
            patch.object(
                tactics, "propose", AsyncMock(return_value=RECIPE)
            ) as generate,
            patch.object(
                tactics,
                "evaluate",
                AsyncMock(side_effect=[TimeoutError(), PASS_REPORT]),
            ) as judge,
        ):
            self.assertTrue(await agentops.run_once())
            saved = self.latest()
            self.assertEqual(saved["status"], "retrying")
            self.assertEqual(saved["recipe"], RECIPE)
            self.assertFalse(await agentops.run_once())
            self.expire()
            self.assertTrue(await agentops.run_once())
            self.assertEqual(self.current()["id"], saved["id"])
            self.assertEqual(generate.await_count, 1)
            self.assertEqual(judge.await_count, 2)
            self.assertEqual(judge.await_args_list[0], judge.await_args_list[1])

    async def test_permanent_error_logs_only_class_and_stops(self):
        self.enqueue()
        with (
            patch.object(providers, "client", object()),
            patch.object(
                tactics, "propose", AsyncMock(side_effect=ValueError("PRIVATE DATA"))
            ),
        ):
            self.assertTrue(await agentops.run_once())
        saved = self.latest()
        self.assertEqual(saved["reason"], "ValueError")
        self.assertEqual(saved["status"], "rejected")
        self.assertNotIn("PRIVATE DATA", str(saved))
        self.expire()
        self.assertIsNone(agentops.claim())

    async def test_repeat_provider_failure_never_replaces_the_baseline(self):
        baseline = self.release()
        self.extra_review()
        self.enqueue()
        with (
            patch.object(providers, "client", object()),
            patch.object(
                tactics, "propose", AsyncMock(side_effect=TimeoutError)
            ) as generate,
        ):
            for _ in range(agentops.MAX_ATTEMPTS):
                self.assertTrue(await agentops.run_once())
                self.expire()
            self.assertFalse(await agentops.run_once())
        self.assertEqual(generate.await_count, agentops.MAX_ATTEMPTS)
        self.assertEqual(self.latest()["status"], "rejected")
        self.assertEqual(self.current()["id"], baseline)

    async def test_uncertain_report_is_not_rejudged(self):
        self.enqueue()
        with (
            patch.object(providers, "client", object()),
            patch.object(tactics, "propose", AsyncMock(return_value=RECIPE)),
            patch.object(
                tactics, "compare", AsyncMock(return_value={"abstained": True})
            ),
        ):
            self.assertTrue(await agentops.run_once())
        self.assertEqual(self.latest()["status"], "rejected")
        self.expire()
        self.assertIsNone(agentops.claim())

    def test_retry_visible_to_owner_without_the_generated_test_case(self):
        job = self.claim()
        agentops.save_draft(job, RECIPE)
        agentops.defer(job)
        client = TestClient(app, headers={"x-swadhyay": "1"})
        self.addCleanup(client.close)
        client.cookies.set("swadhyay_session", self.token)
        response = client.get(f"/v1/courses/{self.course}/teaching")
        self.assertEqual(response.status_code, 200)
        row = response.json()[0]
        self.assertEqual(row["status"], "retrying")
        self.assertEqual(row["attempt"], 1)
        self.assertTrue(row["retry_at"])
        self.assertNotIn("test_case", row["tactic"])
        self.assertNotIn("PRIVATE", response.text)

    def test_incompatible_stored_tactic_does_not_break_a_regular_turn(self):
        version = self.release()
        with store.db() as c:
            c.execute(
                "UPDATE teaching_versions SET recipe='{}' WHERE id=%s", (version,)
            )
        with self.assertLogs("app.tutor", level="WARNING"):
            self.assertIsNone(tutor.load_tactic(self.course, "0"))


class ReminderDeliveryTests(CourseFixture):
    def setUp(self):
        super().setUp()
        self.state = course()
        self.state["stats"]["0"]["due"] = (NOW - timedelta(days=2)).isoformat()
        self.state["stats"]["1"]["due"] = NOW.isoformat()
        self.save()

    def notice(self, now=NOW):
        with store.db() as c:
            return reminders.current(c, self.user, now)

    def update_profile(self, **changes):
        with store.db() as c:
            c.execute(
                "UPDATE learners SET profile=%s WHERE id=%s",
                (store.Jsonb(dict(PROFILE, **changes)), self.owner),
            )

    def test_oldest_skill_does_not_block_later_reviews(self):
        self.assertEqual(reminders.schedule(NOW), 1)
        self.assertEqual(self.notice()["skill"], "0")
        self.assertEqual(reminders.schedule(NOW + timedelta(hours=1)), 0)
        tomorrow = NOW + timedelta(days=1)
        self.assertEqual(reminders.schedule(tomorrow), 1)
        self.assertEqual(self.notice(tomorrow)["skill"], "1")
        self.assertEqual(reminders.schedule(NOW + timedelta(days=2)), 0)
        self.assertIsNone(self.notice(NOW + timedelta(days=2)))
        self.state["stats"]["0"]["due"] = tomorrow.isoformat()
        self.save()
        self.assertEqual(reminders.schedule(NOW + timedelta(days=2)), 1)
        self.assertEqual(self.notice(NOW + timedelta(days=2))["skill"], "0")

    def test_quiet_hours_are_local_and_half_open(self):
        # UTC+05:30. A quiet-hours check must apply on both send and read.
        opening = NOW.replace(hour=2, minute=30)
        closing = NOW.replace(hour=15, minute=30)
        self.assertEqual(reminders.schedule(opening - timedelta(seconds=1)), 0)
        self.assertEqual(reminders.schedule(opening), 1)
        self.assertIsNotNone(self.notice(closing - timedelta(seconds=1)))
        self.assertIsNone(self.notice(closing))

    def test_unsupported_zone_and_inexact_consent_fail_closed(self):
        for changes in (
            {"time_zone": "Missing/Zone"},
            {"time_zone": None},
            {"review_reminders": "true"},
            {"review_reminders": 1},
        ):
            self.update_profile(**changes)
            self.assertFalse(reminders.allowed(dict(PROFILE, **changes), NOW))
            self.assertEqual(reminders.schedule(NOW), 0)
        self.update_profile()
        self.assertEqual(reminders.schedule(NOW), 1)

    def test_opt_out_cannot_leak_a_notice_to_an_older_session_snapshot(self):
        reminders.schedule(NOW)
        self.assertEqual(set(self.notice()), {"course", "sent", "skill"})
        self.update_profile(review_reminders=False)
        self.assertTrue(self.user["profile"]["review_reminders"])
        self.assertIsNone(self.notice())

    def test_invalid_deadline_does_not_block_the_next_skill(self):
        for bad in ("not a date", "infinity", "-infinity"):
            self.state["stats"]["0"]["due"] = bad
            self.save()
            if bad == "not a date":
                self.assertEqual(reminders.schedule(NOW), 1)
                self.assertEqual(self.notice()["skill"], "1")
            else:
                self.assertEqual(reminders.schedule(NOW + timedelta(days=1)), 0)
        self.state["stats"]["1"]["due"] = "invalid"
        self.save()
        self.assertIsNone(self.notice())

    async def test_parallel_schedulers_send_at_most_one_notice(self):
        sends = await asyncio.gather(
            *(asyncio.to_thread(reminders.schedule, NOW) for _ in range(4))
        )
        self.assertEqual(sum(sends), 1)
        with store.db() as c:
            history = c.execute(
                "SELECT skill FROM reminded_skills WHERE course=%s", (self.course,)
            ).fetchall()
        self.assertEqual(history, [{"skill": "0"}])

    def test_deleted_course_preserves_limit_and_cleans_skill_records(self):
        reminders.schedule(NOW)
        with store.db() as c:
            c.execute("DELETE FROM courses WHERE id=%s", (self.course,))
            c.execute(
                "INSERT INTO courses(owner,state) VALUES(%s,%s)",
                (self.owner, store.Jsonb(self.state)),
            )
            self.assertIsNone(
                c.execute(
                    "SELECT 1 FROM reminded_skills WHERE course=%s", (self.course,)
                ).fetchone()
            )
        self.assertIsNone(self.notice())
        self.assertEqual(reminders.schedule(NOW + timedelta(hours=1)), 0)
        self.assertEqual(reminders.schedule(NOW + timedelta(days=1)), 1)

    def test_restart_after_reset_does_not_import_a_retired_notice(self):
        self.assertEqual(reminders.schedule(NOW), 1)
        event = harness.Event(
            course=self.course, revision=0, request_id=uuid4(), action="reset"
        )
        store.commit(self.user, event, course())
        with store.db() as c:
            c.execute(store.SCHEMA)
            self.assertIsNone(
                c.execute(
                    "SELECT 1 FROM reminded_skills WHERE course=%s", (self.course,)
                ).fetchone()
            )
        self.save()
        self.assertIsNone(self.notice())
        self.assertEqual(reminders.schedule(NOW + timedelta(hours=1)), 0)
        tomorrow = NOW + timedelta(days=1)
        self.assertEqual(reminders.schedule(tomorrow), 1)
        self.assertEqual(self.notice(tomorrow)["skill"], "0")

    def test_migration_imports_previous_notice_and_is_idempotent(self):
        with store.db() as c:
            c.execute(
                """INSERT INTO review_notices(owner,course,skill,due,sent)
                VALUES (%s,%s,'0',%s,%s)""",
                (self.owner, self.course, self.state["stats"]["0"]["due"], NOW),
            )
            c.execute(store.SCHEMA)
            c.execute(store.SCHEMA)
        tomorrow = NOW + timedelta(days=1)
        self.assertEqual(reminders.schedule(tomorrow), 1)
        self.assertEqual(self.notice(tomorrow)["skill"], "1")

    def test_batch_cursor_moves_past_skipped_accounts(self):
        others = []
        try:
            for i in range(4):
                with store.db() as c:
                    profile = dict(
                        PROFILE, time_zone="Missing/Zone" if i == 2 else "Asia/Kolkata"
                    )
                    owner = c.execute(
                        """INSERT INTO learners(email,password_hash,profile)
                        VALUES (%s,'unused',%s) RETURNING id""",
                        (str(uuid4()) + "@example.test", store.Jsonb(profile)),
                    ).fetchone()["id"]
                    others.append(owner)
                    c.execute(
                        "INSERT INTO courses(owner,state) VALUES(%s,%s)",
                        (owner, store.Jsonb(self.state)),
                    )
            with patch.object(reminders, "BATCH_SIZE", 2):
                self.assertEqual(reminders.schedule(NOW), 4)
                self.assertEqual(reminders.schedule(NOW), 0)
        finally:
            with store.db() as c:
                c.execute("DELETE FROM learners WHERE id=ANY(%s)", (others,))

    def test_simulated_lesson_never_generates_a_reminder(self):
        self.state["simulated"] = True
        self.save()
        self.assertEqual(reminders.schedule(NOW), 0)
        self.assertIsNone(self.notice())
