"""Personal evidence must never alter a grade, leak between skills or survive a reset."""

from copy import deepcopy
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import assessment, harness, insights, providers, store, tactics, tutor
from app.main import app
from tests.test_agentops import NOW, CourseFixture, answer, course

CLAIM = "Skills always grant access"
FIX = "Permissions are checked separately"


def event(action="answer", **data):
    return harness.Event(
        course=uuid4(), revision=0, request_id=uuid4(), action=action, **data
    )


def grade(s, i, result="wrong", relation="new", prior=None, quote=CLAIM, **changes):
    turn = answer(s, i)
    turn.update(text=quote, self_rating="high")
    turn.update(changes)
    finding = dict(relation=relation, prior=prior, quote=quote)
    assessment.apply(s, turn["id"], result, 0.94, "prism", True, finding)
    return turn


class MemoryTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.s = course()

    def items(self):
        return insights.summary(self.s)["ideas"]

    def test_recurrence_partial_repair_delayed_revalidation_and_relapse(self):
        key = grade(self.s, 0)["id"]
        self.assertEqual(self.items()[0]["status"], "detected")
        grade(self.s, 1, relation="repeat", prior=key)
        self.assertEqual(self.items()[0]["status"], "confirmed")
        self.assertEqual(self.items()[0]["seen"], 2)
        grade(self.s, 2, "partial", "challenge", key, "Maybe approval matters")
        self.assertEqual(self.items()[0]["status"], "challenged")
        grade(self.s, 3, "correct", "repair", key, FIX)
        self.assertEqual(self.items()[0]["status"], "resolved")
        self.assertNotIn("prior_claim", insights.guidance(self.s))
        grade(self.s, 4, "correct", "repair", key, FIX)
        self.assertEqual(self.items()[0]["status"], "revalidated")
        grade(self.s, 5, relation="repeat", prior=key)
        self.assertEqual(self.items()[0]["status"], "confirmed")
        self.assertEqual(insights.guidance(self.s)["prior_claim"], CLAIM)

    def test_assistance_or_repeating_a_task_cannot_clear_a_claim(self):
        first = grade(self.s, 0)
        grade(self.s, 1, "correct", "repair", first["id"], FIX, help="hint")
        grade(
            self.s, 2, "correct", "repair", first["id"], FIX, question=first["question"]
        )
        self.assertEqual(self.items()[0]["status"], "detected")

    def test_unlinked_success_cannot_clear_another_claim(self):
        grade(self.s, 0)
        grade(self.s, 1, "correct", "repair", str(uuid4()), FIX)
        self.assertEqual(self.items()[0]["status"], "detected")

    def test_old_or_unsupported_inputs_are_ignored(self):
        t = answer(self.s, 0)
        t["text"] = CLAIM
        for row in (
            {},
            None,
            "oops",
            dict(prior=None, relation="new", quote="Made up"),
            dict(prior=None, relation="repair", quote=CLAIM),
            dict(prior="unknown", relation="repeat", quote=CLAIM),
            dict(prior=None, relation="new", quote=CLAIM, injected=True),
        ):
            self.assertIsNone(insights.validate(row, t, "wrong", []))
        for text in ("a@example.org", "https://example.org", "call 123456789"):
            t["text"] = text
            row = dict(prior=None, relation="new", quote=text)
            self.assertIsNone(insights.validate(row, t, "wrong", []))

    def test_no_extra_inference_for_ineligible_turns(self):
        t = answer(self.s, 0)
        for changed, turn in (
            (dict(band="under 13"), t),
            (dict(material={"id": "file"}), t),
            ({}, dict(t, simulated=True)),
            ({}, dict(t, help="hint")),
        ):
            self.assertFalse(
                insights.eligible(dict(self.s, **changed), turn, "wrong", 0.95, "prism")
            )
        for outcome, score, engine in (
            ("unclear", 0.98, "prism"),
            ("wrong", 0.72, "prism"),
            ("wrong", None, "105b"),
        ):
            self.assertFalse(insights.eligible(self.s, t, outcome, score, engine))

    def test_keep_three_recent_claims_even_after_turns_age_out(self):
        for i in range(5):
            grade(self.s, i, quote=f"Different error {i}")
        self.s["turns"].clear()
        self.assertEqual(
            [x["claim"] for x in self.items()],
            ["Different error 4", "Different error 3", "Different error 2"],
        )
        self.s["skill"] = "1"
        self.assertFalse(self.items())
        self.assertFalse(insights.guidance(self.s))

    def test_match_cannot_be_applied_twice_during_merge(self):
        t = answer(self.s, 0)
        t.update(text=CLAIM, self_rating="high")
        latest = deepcopy(self.s)
        assessment.apply(
            latest,
            t["id"],
            "wrong",
            0.9,
            "prism",
            finding=dict(prior=None, relation="new", quote=CLAIM),
        )
        assessment.merge(self.s, latest)
        assessment.merge(self.s, latest)
        self.assertEqual(self.items()[0]["seen"], 1)
        view = harness.view(self.s)
        self.assertNotIn("ideas", view["stats"]["0"])
        self.assertNotIn("_finding", view["turns"][0])
        self.assertNotIn("task", self.items()[0])

    async def test_forget_inference_keeps_grade_and_clears_undo(self):
        k = grade(self.s, 0)["id"]
        self.s["undo"] = deepcopy(self.s)
        with self.assertRaises(ValueError):
            await harness.step(self.s, event("dismiss_idea", idea_id=uuid4()))
        updated = await harness.step(self.s, event("dismiss_idea", idea_id=k))
        for snapshot in (updated, updated["undo"]):
            self.assertFalse(insights.summary(snapshot)["ideas"])
            self.assertEqual(snapshot["turns"][0]["result"], "wrong")
            self.assertNotIn("_finding", snapshot["turns"][0])

    def test_rating_neither_changes_grade_nor_counts_practice(self):
        for i, rating in enumerate(("low", "medium", "high")):
            t = grade(self.s, i, "correct", self_rating=rating)
            self.assertEqual(t["confidence"], 0.94)
        grade(self.s, 3, help="hint")
        grade(self.s, 4, simulated=True)
        grade(self.s, 5, "unclear")
        answer(self.s, 6)["self_rating"] = "high"
        self.assertEqual(
            insights.summary(self.s)["calibration"],
            {k: dict(total=1, correct=1) for k in insights.RATINGS},
        )
        with self.assertRaises(ValidationError):
            event(self_rating="correct")

    def test_real_review_counts_belong_to_the_earlier_tactic(self):
        original = answer(self.s, 0, version=21)
        assessment.apply(self.s, original["id"], "correct", 0.97, "prism")
        self.assertEqual(insights.summary(self.s)["versions"], {})
        review = answer(self.s, 1, version=22)
        assessment.apply(self.s, review["id"], "correct", 0.97, "prism", True)
        self.assertEqual(
            insights.summary(self.s)["versions"], {"21": {"reviews": 1, "retained": 1}}
        )
        self.s["skill"] = "1"
        self.assertEqual(insights.summary(self.s)["versions"], {})

    async def test_provider_receives_only_temporary_references_to_prior_claims(self):
        key = grade(self.s, 0)["id"]
        t = answer(self.s, 1)
        t.update(text=FIX)
        match = dict(relation="repair", prior="claim0", quote=FIX)
        with (
            patch.object(providers, "client", object()),
            patch.object(
                providers, "generate", AsyncMock(return_value=match)
            ) as lookup,
        ):
            finding = await insights.compare(self.s, t, ("correct", 0.95, "prism"))
            self.assertEqual(finding["prior"], key)
            self.assertNotIn(key, str(lookup.await_args))
            lookup.return_value = dict(match, prior="claim2")
            self.assertIsNone(
                await insights.compare(self.s, t, ("correct", 0.95, "prism"))
            )

    def test_small_samples_are_visible_but_do_not_release_a_tactic(self):
        first = answer(self.s, 0)
        first["question_type"] = "predict"
        assessment.apply(self.s, first["id"], "correct", 0.95, "prism")
        grade(self.s, 1, "correct")
        self.assertIsNone(tactics.distil(self.s, "0"))
        views = insights.summary(self.s)["outcomes"]
        for group, key in (("questions", "predict"), ("strategies", "example")):
            self.assertEqual(views[group][key]["retained"], 1)
            self.assertEqual(views[group][key]["reviews"], 1)

    async def test_voice_and_text_prompt_snapshot_exclude_pending_answer(self):
        for channel in ("text", "voice"):
            s = course()
            grade(s, 0)
            message = "Which permission changes the result?"
            decision = tutor.Decision(
                reply=message,
                intent="answer",
                focus="0",
                question_type="predict",
                question_quote=message,
            )
            with patch.object(
                tutor, "decide", AsyncMock(return_value=decision)
            ) as decide:
                updated = await tutor.respond(
                    s,
                    event(text="A new answer", channel=channel, self_rating="low"),
                    NOW,
                    {},
                )
            context = decide.await_args.args[0]["lesson_policy"]["prior_evidence"]
            self.assertEqual(context["prior_claim"], CLAIM)
            self.assertEqual(context["rating"], "high")
            current = updated["turns"][-1]
            self.assertEqual(current["self_rating"], "low")
            basis = deepcopy(insights.summary(updated)["basis"])
            self.assertEqual(basis["move"], "predict")
            self.assertEqual(basis["rating"], "high")
            self.assertNotIn("prior_claim", basis)
            assessment.apply(updated, current["id"], "correct", 0.98, "prism", True)
            self.assertEqual(insights.summary(updated)["basis"], basis)
            updated["question"] = "Other question"
            self.assertIsNone(insights.summary(updated)["basis"])


class PersistenceTests(CourseFixture):
    async def test_worker_persists_inference_and_keeps_it_out_of_home(self):
        self.state = course()
        answer(self.state, 0).update(text=CLAIM, self_rating="high")
        self.save()
        with (
            patch.object(providers, "client", object()),
            patch.object(
                assessment, "evaluate", AsyncMock(return_value=("wrong", 0.92, "prism"))
            ),
            patch.object(
                providers,
                "generate",
                AsyncMock(return_value=dict(prior=None, relation="new", quote=CLAIM)),
            ),
        ):
            self.assertTrue(await assessment.run_once())
        client = TestClient(app, headers={"x-swadhyay": "1"})
        self.addCleanup(client.close)
        client.cookies.set("swadhyay_session", self.token)
        course_data = client.get(f"/v1/courses/{self.course}").json()
        self.assertEqual(course_data["insights"]["ideas"][0]["claim"], CLAIM)
        self.assertNotIn(CLAIM, client.get("/v1/me").text)
        result = client.post(
            "/v1/turns",
            json=dict(
                action="reset",
                course=str(self.course),
                revision=0,
                request_id=str(uuid4()),
            ),
        )
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["insights"]["ideas"])

    async def test_optional_failure_never_retries_the_grade(self):
        self.state = course()
        answer(self.state, 0).update(text=CLAIM, self_rating="low")
        self.save()
        with (
            patch.object(providers, "client", object()),
            patch.object(
                assessment, "evaluate", AsyncMock(return_value=("wrong", 0.94, "prism"))
            ),
            patch.object(providers, "generate", AsyncMock(side_effect=TimeoutError())),
        ):
            self.assertTrue(await assessment.run_once())
        saved = store.get_course(self.user, self.course)["state"]
        self.assertEqual(saved["turns"][0]["result"], "wrong")
        self.assertFalse(insights.summary(saved)["ideas"])
        self.assertIsNone(assessment.claim())

    def test_skill_filter_and_owner_boundary(self):
        self.release()
        client = TestClient(app, headers={"x-swadhyay": "1"})
        self.addCleanup(client.close)
        path = f"/v1/courses/{self.course}/teaching"
        self.assertEqual(client.get(path + "?skill=0").status_code, 401)
        client.cookies.set("swadhyay_session", self.token)
        self.assertEqual(client.get(path + "?skill=1").json(), [])
        self.assertEqual(client.get(path + "?skill=0").json()[0]["status"], "active")
        self.assertEqual(client.get(path + "?skill=fake").status_code, 422)
