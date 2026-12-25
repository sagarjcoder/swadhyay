from copy import deepcopy
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from app import assessment, curriculum, harness, providers, tutor
from tests.test_harness import event


class TutorTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.profile = dict(
            band="18+",
            level="regular",
            language="en",
            background="Developer",
            goal="Learn LLMs",
            email="private@example.com",
        )
        self.s = harness.fresh(
            dict(kind="skills", title="Skills", skills=curriculum.llm_skills()),
            self.profile,
            introduction=False,
        )
        self.chat = AsyncMock()
        self.extract = AsyncMock(return_value={})
        self.grade = AsyncMock(return_value=("correct", 0.95))
        mocks = patch.multiple(
            providers,
            client=object(),
            chat_json=self.chat,
            generate=self.extract,
            assess=self.grade,
        )
        mocks.start()
        self.addCleanup(mocks.stop)

    async def send(self, text, intent="instruction", action="answer", **decision):
        self.extract.return_value = {
            k: decision.pop(k)
            for k in list(decision)
            if k in tutor.MemoryChange.model_fields
        }
        self.chat.return_value = dict(
            intent=intent, focus="1", reply="Sure.", **decision
        )
        self.s = await harness.step(
            self.s, event(action, text=text, channel="voice"), profile=self.profile
        )
        return self.s["turns"][-1]

    async def test_model_owns_the_turn(self):
        self.chat.return_value = dict(
            intent="help",
            focus="1",
            reply="A host can load the instructions only when needed.",
        )
        with patch("app.controls.parse", side_effect=AssertionError):
            s = await harness.step(
                self.s, event("answer", text="मेरे को नहीं पता।"), profile=self.profile
            )
        self.assertEqual(s["question"], self.chat.return_value["reply"])
        self.assertFalse(s["placing"])
        self.assertEqual(s["turns"][-1]["assessment"], "ungraded")
        self.assertNotIn(self.profile["email"], str(self.chat.await_args))
        self.grade.assert_not_awaited()

    async def test_request_and_finish_do_not_award_credit(self):
        t = await self.send(
            "Wrap each sentence with Nova, then let's call it a day.",
            prefix="Nova",
            suffix="Nova",
            remember="Wrap each sentence with Nova",
            finish=True,
        )
        self.assertEqual(t["assessment"], "ungraded")
        self.extract.assert_awaited_once()
        self.assertTrue(self.s["ended"])
        self.assertNotIn("preferences_change", self.s)
        self.assertEqual(harness.view(self.s)["notice"], "Nova Sure Nova.")
        self.assertIsNone(self.s["stats"]["0"]["level"])
        self.grade.assert_not_awaited()

    async def test_conversational_preference_request(self):
        preference = "use cricket examples in future lessons"
        await self.send(
            f"Please remember to {preference}.",
            intent="conversation",
            remember=preference,
        )
        self.assertEqual(self.s["preferences_change"], [preference])
        self.grade.assert_not_awaited()

    async def test_memory_requires_a_current_request(self):
        await self.send(
            "Always use music examples",
            remember="music examples",
            source="Always use music examples",
        )
        self.profile["learning_preferences"] = self.s.pop("preferences_change")
        await self.send(
            "Try something else",
            remember="use sports",
            source="Always use music examples",
            prefix="Nova",
        )
        self.assertNotIn("preferences_change", self.s)
        self.assertNotIn("style_change", self.s)
        messages = self.chat.await_args.args[0]
        self.assertIn("music examples", messages[1]["content"])
        self.assertEqual(messages[-1], dict(role="user", content="Try something else"))
        await self.send(
            "Forget that analogy preference",
            forget="music examples",
            source="Forget that analogy preference",
        )
        self.assertEqual(self.s["preferences_change"], [])

    async def test_assessment_is_deferred_and_merged_once(self):
        t = await self.send("Reuse a saved review checklist.", intent="answer")
        self.assertEqual(t["assessment"], "pending")
        self.grade.assert_not_awaited()
        self.extract.assert_not_awaited()
        latest = deepcopy(self.s)
        await self.send("Take a break from questions")
        self.s["question"] = "A newer reply."
        result = await assessment.evaluate(latest, t)
        self.grade.assert_awaited_once()
        self.assertTrue(assessment.apply(latest, t["id"], *result))
        assessment.merge(self.s, latest)
        self.assertEqual(self.s["stats"]["0"]["level"], 3)
        self.assertEqual(self.s["undo"]["stats"]["0"]["level"], 3)
        self.assertEqual(self.s["question"], "A newer reply.")
        self.assertIsNone(self.s["stats"]["1"]["level"])
        self.assertFalse(assessment.apply(self.s, t["id"], "wrong", 0.99, "prism"))

    async def test_corrected_input_invalidates_pending_assessment(self):
        original = await self.send("In the file", intent="answer")
        await self.send("I actually need an example", action="correct", intent="help")
        self.assertFalse(
            assessment.apply(self.s, original["id"], "correct", 0.99, "prism")
        )
        self.assertIsNone(self.s["stats"]["0"]["level"])
        self.assertEqual(len(self.s["turns"]), 1)

    async def test_unsafe_reply_is_not_written(self):
        self.s["band"] = "under 13"
        with (
            patch.object(providers, "suitable_for_learner", return_value=False),
            self.assertRaises(tutor.TutorUnavailable),
        ):
            await self.send("Different example please")
        self.assertFalse(self.s["turns"])

    async def test_unknown_intent_is_never_assessed(self):
        turn = await self.send("Could we change pace?", intent="new_request")
        self.assertEqual(turn["assessment"], "ungraded")
        self.grade.assert_not_awaited()

    async def test_button_cannot_invoke_personal_tools(self):
        self.chat.return_value = dict(
            intent="instruction",
            focus="1",
            reply="Think about the file.",
            finish=True,
            remember="Hint",
            source="Hint",
            prefix="Hint",
            role="student",
        )
        s = await harness.step(self.s, event("hint"), profile=self.profile)
        self.assertFalse(s["ended"])
        self.assertEqual(s["mode"], "guide")
        self.assertNotIn("preferences_change", s)
        self.assertNotIn("style_change", s)
        self.assertEqual(s["support"], "hint")

    async def test_model_echo_is_applied_only_once(self):
        from app import controls

        style = dict(prefix="Nova", suffix="Nova")
        self.assertEqual(
            controls.format_reply("Are you ready? Nova", style),
            "Nova Are you ready Nova?",
        )
        self.assertEqual(
            controls.format_reply("Nova Nova Okay Nova Nova.", style), "Nova Okay Nova."
        )

    async def test_unavailable_model_never_falls_through_to_quiz(self):
        self.chat.side_effect = TimeoutError()
        with self.assertRaises(tutor.TutorUnavailable):
            await self.send("Can we switch to a story?")
        self.assertFalse(self.s["turns"])
        self.grade.assert_not_awaited()

    async def test_course_needs_no_question_bank(self):
        card = dict(
            title="Recursion",
            example="A countdown stops at zero.",
            rubric="Understand a base case",
            hint="Think about termination",
            answer="A base case stops recursion.",
            probe="When should a countdown stop?",
        )
        with patch.object(
            providers,
            "generate",
            return_value=dict(
                title="Recursion",
                skills=[
                    dict(card, probe=q)
                    for q in (
                        card["probe"],
                        "What shrinks?",
                        "What is returned?",
                        "Where is the stack?",
                    )
                ],
            ),
        ):
            plan = await curriculum.plan("Recursion", self.profile, "en")
        state = harness.fresh(plan, self.profile, introduction=False)
        self.assertEqual(harness.view(state)["question"], card["probe"])
        self.chat.return_value = dict(
            intent="conversation",
            focus="0",
            reply="How do you use recursive functions?",
        )
        await tutor.begin(state, self.profile, "Recursion")
        self.assertEqual(
            harness.view(state)["question"], self.chat.return_value["reply"]
        )
