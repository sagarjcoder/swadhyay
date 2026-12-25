from datetime import datetime, timedelta, timezone
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app import curriculum, harness, providers


def event(action, **kwargs):
    return harness.Event(
        action=action, revision=0, request_id=uuid4(), course=uuid4(), **kwargs
    )


class HarnessTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = datetime.now(timezone.utc)
        self.profile = dict(
            band="18+",
            level="regular",
            background="Developer",
            language="en",
            goal="Build better software",
        )
        self.state = harness.fresh(
            dict(title="Skills", skills=curriculum.llm_skills(), kind="skills"),
            self.profile,
            introduction=False,
        )
        self.grade = AsyncMock(return_value=("correct", 0.9))
        mocks = patch.multiple(
            providers,
            client=None,
            assess=self.grade,
            review_answer=AsyncMock(return_value=None),
            phrase=AsyncMock(return_value=("unused", False)),
        )
        mocks.start()
        self.addCleanup(mocks.stop)

    async def apply(self, action, **kwargs):
        self.state = await harness.step(self.state, event(action, **kwargs), self.now)
        return self.state

    async def test_placement_and_correction(self):
        await self.apply(
            "answer", text="A reusable bundle of instructions and optional tools"
        )
        self.assertEqual(self.state["stats"]["0"]["level"], 3)
        self.grade.return_value = ("wrong", 0.93)
        await self.apply("correct", text="There is no difference")
        self.assertEqual(len(self.state["turns"]), 1)
        self.assertEqual(self.state["stats"]["0"]["level"], 1)
        self.assertEqual(len(self.state["placement"]), 1)
        self.grade.return_value = ("correct", 0.96)
        for _ in range(3):
            await self.apply("answer", text="My explanation")
        self.assertFalse(self.state["placing"])
        self.assertEqual(self.state["skill"], "0")
        self.assertEqual(self.state["case"], 1)

    async def test_simulation_and_assistance_never_confirm(self):
        await self.apply("hint")
        await self.apply("answer", text="With a hint")
        self.assertEqual(self.state["stats"]["0"]["level"], 2)
        await self.apply("review", skill="0")
        await self.apply("answer", text="A simulated answer")
        self.assertEqual(self.state["stats"]["0"]["level"], 2)

    async def test_delayed_recall_and_strategy(self):
        await self.apply("answer", text="One")
        self.now += timedelta(days=1, seconds=2)
        await self.apply("resume")
        self.assertEqual(self.state["skill"], "0")
        self.assertNotEqual(self.state["case"], 0)
        await self.apply("answer", text="Another application")
        r = self.state["stats"]["0"]
        self.assertEqual(r["level"], 4)
        self.assertEqual(r["preferred"], "example")
        self.assertEqual(r["due"], (self.now + timedelta(days=3)).isoformat())

    async def test_ungradable_and_controls(self):
        self.grade.return_value = ("unclear", None)
        await self.apply("answer", text="???")
        self.assertIsNone(self.state["stats"]["0"]["level"])
        await self.apply("answer", text="Stop")
        self.assertTrue(self.state["ended"])
        self.assertEqual(self.grade.await_count, 1)

    async def test_third_miss_explains_then_changes_problem(self):
        await self.apply("focus", skill="0")
        self.grade.return_value = ("wrong", 0.92)
        for _ in range(3):
            await self.apply("answer", text="An incorrect explanation")
        self.assertEqual(self.state["turns"][-1]["help"], "reveal")
        self.assertEqual(self.state["turns"][-2]["strategy"], "example")
        self.assertEqual(self.state["turns"][-1]["strategy"], "contrast")
        self.assertNotEqual(self.state["skill"], "0")
        self.assertIn("reusable", self.state["turns"][-1]["note"])

    async def test_clarifying_question_does_not_lower_level(self):
        self.grade.return_value = ("question", 0.88)
        with patch.object(
            providers,
            "coach",
            AsyncMock(
                return_value=("Think of a checklist.", "Where would you keep it?", [])
            ),
        ):
            await self.apply("answer", text="Can you explain what you mean by reuse?")
        self.assertEqual(self.state["support"], "hint")
        self.assertIsNone(self.state["stats"]["0"]["level"])
        self.assertEqual(self.state["placement"], [])

    async def test_two_distinct_cases_needed(self):
        await self.apply("answer", text="Explained")
        r = self.state["stats"]["0"]
        r["previous"] = 1
        self.now += timedelta(days=2)
        self.state.update(skill="0", case=0, placing=False)
        await self.apply("answer", text="Same task a second time")
        self.assertEqual(r["level"], 3)

    async def test_skipped_check_is_not_a_failure(self):
        await self.apply("next")
        self.assertEqual(self.state["skill"], "1")
        self.assertTrue(self.state["placing"])
        for _ in range(3):
            await self.apply("answer", text="Explanation")
        self.assertIsNone(self.state["stats"]["0"]["level"])
        self.assertIn("3 of 3", self.state["turns"][-1]["note"])
        self.assertFalse(self.state["placing"])

    async def test_language_switch_does_not_regrade_evidence(self):
        await self.apply("answer", text="A clear explanation")
        stats = self.state["stats"].copy()
        with patch.object(
            curriculum, "translate", AsyncMock(return_value=self.state["cards"])
        ):
            await self.apply("settings", language="hi", mode="student")
        self.assertEqual(self.state["stats"], stats)
        self.assertEqual(self.grade.await_count, 1)
        self.assertEqual(self.state["skill"], "1")

    async def test_dismiss_saved_tactic(self):
        record = self.state["stats"]["0"]
        record.update(preferred="contrast", wins=1)
        await self.apply("forget")
        self.assertIsNone(record["preferred"])
        self.assertEqual(record["wins"], 0)

    async def test_help_never_grades_or_uses_a_check(self):
        await self.apply("hint")
        self.assertIsNone(self.state["stats"]["0"]["level"])
        await self.apply("answer", text="सीधा जवाब बताओ")
        self.assertFalse(self.state["placement"])
        self.assertIsNone(self.state["stats"]["0"]["due"])
        await self.apply("answer", text="Understood")
        self.assertEqual(self.state["stats"]["0"]["level"], 2)

    async def test_practice_returns_to_exact_checkpoint(self):
        await self.apply("answer", text="Explanation")
        before = harness.view(self.state)
        await self.apply("review")
        await self.apply("answer", text="My practice attempt")
        self.assertTrue(self.state["simulated"])
        await self.apply("finish_review")
        self.assertEqual(harness.view(self.state), before)

    async def test_metrics_corrections_and_transfer(self):
        await self.apply("answer", text="I explain")
        self.now += timedelta(days=1, seconds=1)
        await self.apply("resume")

        def counts():
            return harness.metrics(self.state["stats"], self.now)

        self.assertEqual(counts(), dict(due=1, attempts=0, correct=0, retained=0))
        self.grade.return_value = ("wrong", 0.8)
        await self.apply("answer", text="Failed")
        self.assertEqual(counts()["attempts"], 1)
        self.grade.return_value = ("correct", 0.9)
        await self.apply("correct", text="I explain")
        self.assertEqual(counts(), dict(due=1, attempts=1, correct=1, retained=1))
        await self.apply("settings", mode="student")
        self.now += timedelta(days=3, seconds=2)
        await self.apply("resume")
        self.assertEqual(self.state["case"], 3)
        await self.apply("answer", text="Teach the edge case")
        r = self.state["stats"]["0"]
        self.assertEqual(r["level"], 5)
        self.assertEqual(r["due"], (self.now + timedelta(days=7)).isoformat())
        self.grade.return_value = ("wrong", 0.9)
        for gap, expected in ((7, 5), (1, 2)):
            self.now += timedelta(days=gap, seconds=1)
            await self.apply("resume")
            await self.apply("answer", text="No")
            self.assertEqual(r["level"], expected)
        self.assertIsNone(r["preferred"])

    async def test_student_handoff_and_choice(self):
        await self.apply("focus", skill="0")
        await self.apply("settings", mode="student", approach="numbers")
        self.assertEqual(self.state["strategy"], "numbers")
        self.grade.return_value = ("wrong", 0.91)
        first = self.state["case"]
        for _ in range(2):
            await self.apply("answer", text="No")
        self.assertNotEqual(first, self.state["case"])
        await self.apply("answer", text="No")
        self.assertTrue(self.state["invite"])
        self.assertEqual(self.state["mode"], "guide")
        await self.apply("settings", mode="student")
        self.assertFalse(self.state.get("invite"))

    def test_spoken_reply(self):
        from app.voice import spoken_message

        last = dict(
            note="A long grade report", spoken_note="Nice work.", placement_end=True
        )
        lesson = dict(turns=[last], question="Why?")
        self.assertEqual(spoken_message(lesson), "Nice work. Why?")
        self.assertEqual(
            spoken_message(dict(**lesson, quick="Short answer.")), "Short answer. Why?"
        )

    async def test_late_assisted_and_simulated_metrics(self):
        await self.apply("answer", text="Reason")
        self.now += timedelta(days=3)
        await self.apply("resume")
        await self.apply("review", skill="0")
        await self.apply("answer", text="Simulation")
        await self.apply("finish_review")
        self.assertEqual(harness.metrics(self.state["stats"], self.now)["attempts"], 0)
        await self.apply("hint")
        await self.apply("answer", text="Reason with help")
        self.assertEqual(
            harness.metrics(self.state["stats"], self.now),
            dict(due=1, attempts=1, correct=1, retained=0),
        )
        self.assertEqual(self.state["stats"]["0"]["level"], 3)

    async def test_advanced_learner_gets_original_transfer_challenge(self):
        self.state.update(level="advanced", case=3, mode="student")
        await self.apply("answer", text="Reason")
        for days in (1, 3):
            self.now += timedelta(days=days, seconds=2)
            await self.apply("resume")
            if days == 3:
                self.assertIn("edge case", harness.view(self.state)["question"])
            await self.apply(
                "answer", text="New example with a counterintuitive result"
            )
        self.assertEqual(self.state["stats"]["0"]["level"], 5)

    async def test_profile_and_dialogue_privacy(self):
        self.state.update(interests="Architecture", background="Engineer")
        await self.apply("answer", text="Some explanation")
        context = providers.phrase.await_args.args[0]
        self.assertEqual(context["interests"], "Architecture")
        self.assertNotIn("name", context)
        self.assertNotIn("email", context)
        self.assertNotIn("guardian_digest", context)

    async def test_age_check_and_provider_outage(self):
        from types import SimpleNamespace

        check = AsyncMock()
        with patch.object(
            providers,
            "client",
            SimpleNamespace(decisions=SimpleNamespace(create=check)),
        ):
            for category, confidence, permitted in [
                ("safe", 0.99, True),
                ("unsafe", 0.95, False),
                ("safe", 0.65, False),
            ]:
                check.return_value = SimpleNamespace(
                    answers={
                        "suitability": SimpleNamespace(
                            choice=category, confidence=confidence
                        )
                    }
                )
                self.assertEqual(
                    await providers.suitable_for_learner("under 13", "lesson"),
                    permitted,
                )
            check.side_effect = TimeoutError()
            self.assertFalse(await providers.suitable_for_learner("13–17", "lesson"))

    def test_review_set_is_balanced_and_requires_human_labels(self):
        from tests.review_quality import examples, score

        rows = list(examples())
        self.assertEqual(len(rows), 60)
        self.assertEqual(sum(bool(r["dialogue"]) for r in rows), 30)
        for summary in score(rows):
            self.assertIsNone(summary["agreement"])
            self.assertFalse(summary["target_met"])

    async def start_guide(self):
        plan = await curriculum.plan(
            "Why should we use SKILL.md rather than a prompt directly?",
            self.profile,
            "en",
        )
        self.state = harness.fresh(plan, self.profile)

    async def test_conversation_first_then_adaptive_teach_back(self):
        await self.start_guide()
        welcome = harness.view(self.state)
        self.assertIn("SKILL.md", welcome["opening"])
        self.assertIn("prompts today", welcome["question"])
        providers.phrase.return_value = (
            "You paste your review checklist. | What would change if you reused it?",
            True,
        )
        await self.apply("answer", text="I paste a review checklist.")
        self.grade.assert_not_awaited()
        self.assertEqual(self.state["placement"], [])
        self.assertIsNone(self.state["stats"]["0"]["level"])
        self.assertIn("checklist", self.state["turns"][-1]["note"])
        self.assertIn("one at a time", self.state["turns"][-1]["note"])
        self.assertEqual(self.state["question"], "What would change if you reused it?")
        providers.phrase.return_value = ("unused", False)
        for outcome in ["correct", "wrong", "correct", "correct"]:
            self.grade.return_value = (outcome, 0.9)
            await self.apply("answer", text="An explanation")
        self.assertEqual(self.state["skill"], "1")
        self.assertEqual(self.state["mode"], "student")
        self.assertIn("Discovery", self.state["turns"][-1]["spoken_note"])
        self.assertIn("3 of 4", self.state["turns"][-1]["note"])
        self.assertEqual(self.grade.await_count, 4)

    async def test_starting_point_correction_and_explicit_skip(self):
        await self.start_guide()
        await self.apply("answer", text="I understand prompts.")
        await self.apply("correct", text="I’m new to this")
        self.assertEqual(self.state["level"], "starter")
        self.assertEqual(len(self.state["turns"]), 1)
        await self.start_guide()
        await self.apply("next")
        self.assertEqual(self.state["skill"], "0")
        self.assertEqual(self.state["phase"], "open")
        self.assertFalse(self.state.get("skipped"))
        self.grade.assert_not_awaited()

    async def test_uncertain_check_narrows_then_defers_without_grading(self):
        await self.start_guide()
        await self.apply("next")
        self.grade.return_value = ("unclear", 0.48)
        question = harness.view(self.state)["question"]
        await self.apply("answer", text="I think it depends")
        self.assertNotEqual(harness.view(self.state)["question"], question)
        await self.apply("answer", text="I think it depends")
        self.assertEqual(self.state["skipped"], ["0"])
        self.assertEqual(self.state["skill"], "1")
        self.assertEqual(self.state["placement"], [])
        self.assertIsNone(self.state["stats"]["0"]["level"])

    async def test_hindi_voice_response_switches_language_without_losing_answer(self):
        await self.start_guide()
        await self.apply(
            "answer",
            text="मुझे सिर्फ प्रॉम्प्ट के बारे में पता है।",
            channel="voice",
            language="hi",
        )
        self.assertEqual(self.state["language"], "hi")
        self.assertEqual(len(self.state["turns"]), 1)
        self.assertIn("एक-एक", self.state["turns"][0]["note"])
        self.assertIn("स्किल", harness.view(self.state)["question"])
        self.grade.assert_not_awaited()
        plan = await curriculum.plan("Newton ka 3rd niyam.", self.profile, "hi")
        self.assertEqual(plan["kind"], "physics")
        self.assertIn("न्यूटन", plan["title"])

    async def test_generated_questions_are_in_language_and_not_answer_options(self):
        card = dict(
            title="इंडेक्स",
            example="किताब की सूची देखिए।",
            rubric="सूची",
            hint="सोचिए",
            answer="सूची में खोजें।",
            probe="क्या बदला?",
            questions=["क्यों?", "कैसे?", "कब?", "कहाँ?"],
        )

        def material(first):
            return dict(
                title="इंडेक्स",
                skills=[
                    first,
                    *(
                        dict(card, probe=q)
                        for q in ("क्या मिला?", "क्या घटा?", "क्या बढ़ा?")
                    ),
                ],
            )

        invalid = material(dict(card, questions=["डेटा को बदलना", "कैसे?", "कब?", "कहाँ?"]))
        with patch.object(
            providers, "generate", side_effect=[invalid, material(card)]
        ) as generate:
            plan = await curriculum.plan("इंडेक्स क्या है?", self.profile, "hi")
        self.assertEqual(generate.await_count, 2)
        self.assertEqual(plan["skills"]["0"]["options"][0], "क्यों?")
        with self.assertRaises(ValueError):
            curriculum.parse_plan(material(card), "en")

    async def test_voice_stuck_is_help(self):
        self.grade.return_value = ("unclear", 0.4)
        await self.apply(
            "answer", text="मेरे को नहीं पता।", language="mix", channel="voice"
        )
        last = self.state["turns"][-1]
        self.assertNotIn("Mujhe poori baat samajh nahi aayi", last["note"])
        self.assertIn("SKILL.md", last["note"])
        self.assertEqual(last["result"], "question")
        self.grade.assert_not_awaited()

    async def test_voice_asks_for_options(self):
        self.grade.return_value = ("unclear", 0.4)
        await self.apply(
            "answer",
            text="मैं आपका प्रश्न नहीं समझा, क्या आप मेरे को कोई ऑप्शन दे सकते हो?",
            language="hi",
            channel="voice",
        )
        reply = harness.view(self.state)
        self.assertEqual(len(reply["choices"]), 2)
        for option in reply["choices"]:
            self.assertIn(option, reply["question"])
        await self.apply("answer", text="दूसरा वाला", channel="voice")
        self.grade.assert_not_awaited()
        self.assertEqual(self.state["phase"], "explain")
        self.assertEqual(self.state["placement"], [])
        self.assertIsNone(self.state["stats"]["0"]["level"])

    async def test_ungraded_wrong_markdown_plan_recovers_on_spoken_help(self):
        plan = await curriculum.plan("Skills vs Normal Markdown", self.profile, "hi")
        self.assertEqual(plan["kind"], "skills")
        self.state.update(
            kind="generated",
            title="Skills vs Normal Markdown",
            phase="probe",
            question="What brackets does a skill tag use?",
        )
        await self.apply(
            "answer",
            text="मेरे को नहीं पता कि स्किल टैग क्या होता है और नॉर्मल मार्कडाउन क्या होता है।",
            language="hi",
            channel="voice",
        )
        self.assertEqual(self.state["kind"], "skills")
        self.assertIn("मार्कडाउन फ़ाइल", self.state["turns"][-1]["note"])
        self.assertNotIn("bracket", self.state["question"])
        await self.apply("answer", text="मुझे अभी भी समझ नहीं आया।", channel="voice")
        self.assertEqual(len(harness.view(self.state)["choices"]), 2)
        self.assertFalse(self.state.get("skipped"))
        self.grade.assert_not_awaited()

    async def test_tapped_options_and_followup_are_assisted(self):
        await self.apply("answer", text="I don't know the difference.")
        await self.apply("answer", text="Could you give me some options?")
        question = self.state["question"]
        choices = harness.view(self.state)["choices"]
        await self.apply("answer", choice=1)
        self.grade.assert_not_awaited()
        self.assertFalse(harness.view(self.state)["choices"])
        await self.apply(
            "answer", text="The assistant loads the saved file when the task matches."
        )
        self.assertIn(question, self.grade.await_args.args[0])
        self.assertIn(choices[1], self.grade.await_args.args[0])
        self.assertEqual(self.state["stats"]["0"]["level"], 2)

    async def test_mixed_speech_and_substantive_guess(self):
        for text in [
            "Mere ko nahi pata.",
            "mujhe samajh nahi aaya",
            "मुझे नहीं मालूम",
            "I have no idea",
        ]:
            await self.start_guide()
            await self.apply("answer", text=text, channel="voice")
            self.assertEqual(self.state["support"], "hint")
            self.assertIn("SKILL.md", self.state["turns"][-1]["note"])
            self.assertFalse(self.state["placement"])
        self.grade.assert_not_awaited()
        await self.apply(
            "answer",
            text="I don't know for sure, but I think skills store reusable steps.",
        )
        self.grade.assert_awaited_once()

    async def test_generated_topic_gets_grounded_options(self):
        self.state.update(kind="generated", title="Index lookup")
        result = dict(
            note="Imagine looking up a name in a phone book.",
            question="Which route is faster?",
            choices=["Scanning it all", "Looking up the name"],
        )
        with (
            patch.object(providers, "client", object()),
            patch.object(providers, "generate", return_value=result),
        ):
            self.state = await harness.local_step(
                self.state, event("answer", text="Can I have choices?"), self.now
            )
        self.assertEqual(harness.view(self.state)["choices"], result["choices"])
        await self.apply("answer", text="option two", channel="voice")
        self.assertIn("Looking up the name", self.state["turns"][-1]["note"])
        self.grade.assert_not_awaited()

    async def test_voice_practice_does_not_cycle_on_uncertain_grades(self):
        await self.apply("focus", skill="0")
        await self.apply("settings", mode="student")
        self.grade.return_value = ("unclear", 0.36)
        with patch.object(providers, "client", None):
            for text in ["The skill can be reused.", "In a file."]:
                await self.apply("answer", text=text, channel="voice")
        self.assertNotEqual(self.state["skill"], "0")
        self.assertIsNone(self.state["stats"]["0"]["level"])
        self.assertIn("reusable", self.state["turns"][-1]["note"])
        self.assertNotIn("Help me understand", harness.view(self.state)["question"])

    async def test_efficiency_goal_addressed_before_checks(self):
        await self.start_guide()
        await self.apply(
            "answer",
            text="स्किल हर एक एलएलएम कॉल के साथ जाती है? एफिशिएंसी में क्या डिफरेंस है?",
            language="hi",
            channel="voice",
        )
        last = self.state["turns"][-1]
        self.assertIn("टोकन", last["note"])
        self.assertIn("हर", last["note"])
        self.assertEqual(last["result"], "background")
        self.grade.assert_not_awaited()
        self.assertFalse(self.state["placement"])

    async def test_uncertain_short_answer_uses_context_without_repeating_question(self):
        await self.apply("focus", skill="3")
        await self.apply("answer", text="I don't understand your question.")
        self.grade.return_value = ("unclear", 0.51)
        providers.review_answer.return_value = (
            "correct",
            "A weekly report repeats, so you can reuse its steps.",
        )
        await self.apply("answer", text="The weekly one.", channel="voice")
        context = providers.review_answer.await_args.args[0]
        self.assertIn("Friday", context["recent"][-1]["note"])
        self.assertEqual(self.state["turns"][-1]["assessment"], "105b")
        self.assertEqual(self.state["stats"]["3"]["level"], 2)
        self.assertNotEqual(self.state["skill"], "3")
        self.assertIn("weekly report", self.state["turns"][-1]["note"])

    async def test_old_probe_loop_recovers_on_next_answer(self):
        self.state.update(
            placing=False,
            mode="student",
            phase="probe",
            starting_point="What is the token efficiency?",
        )
        self.state["turns"] = [
            dict(
                skill="0",
                case=i % 4,
                simulated=False,
                result="unclear",
                text="An attempt",
                question="Where would the instructions live?",
                help="retry",
                strategy="example",
            )
            for i in range(7)
        ]
        self.grade.return_value = ("unclear", 0.25)
        await self.apply("answer", text="In a file.")
        self.assertNotEqual(self.state["skill"], "0")
        self.assertIn("tokens", self.state["turns"][-1]["note"])
        self.assertIsNone(self.state["stats"]["0"]["level"])
        self.assertEqual(len(self.state["turns"]), 8)

    async def test_efficiency_clue_keeps_learner_example(self):
        await self.start_guide()
        await self.apply(
            "answer",
            text="Is the whole skill loaded on every call? Does that save tokens?",
        )
        await self.apply("answer", text="I don't know.")
        self.assertIn("500 tokens", self.state["turns"][-1]["note"])
        self.assertIn("checklist", self.state["question"])
        self.grade.assert_not_awaited()

    async def test_duplicate_followup_does_not_replace_next_skill(self):
        previous = harness.view(self.state)["question"]
        providers.phrase.return_value = ("A file can be reused. | " + previous, True)
        await self.apply("answer", text="A stored checklist.")
        self.assertEqual(self.state["skill"], "1")
        self.assertNotEqual(harness.view(self.state)["question"], previous)

    async def test_spoken_preference_and_end_bypass_assessment(self):
        await self.apply(
            "answer",
            channel="voice",
            text="Okay okay. I completely understood. Now as a ending note I want you to say I want you to start sentences by Pika and end sentences by Pika. Pika in this is P I K A.",
        )
        self.grade.assert_not_awaited()
        self.assertEqual(self.state["turns"], [])
        self.assertEqual(
            self.state["style_change"], {"prefix": "Pika", "suffix": "Pika"}
        )
        style = self.state.pop("style_change")
        self.assertTrue(harness.view(self.state, style)["question"].endswith("Pika?"))
        ended = await harness.step(
            self.state,
            event(
                "answer",
                channel="voice",
                text="Just just forget it. Just note that, just end the conversation right now. Just mark it that I have done this. And just remember that starting it you should say P I K A.",
            ),
            self.now,
            style=style,
        )
        self.assertTrue(ended["ended"])
        self.assertFalse(ended["placement"])
        self.assertEqual(ended["style_change"], style)
        self.assertTrue(harness.view(ended, style)["notice"].startswith("Pika "))
        self.assertIsNone(ended["stats"]["0"]["level"])
        self.grade.assert_not_awaited()

    async def test_formatting_is_separate_from_model_context(self):
        from app import controls

        style = {"prefix": "Pika", "suffix": "Pika"}
        self.assertEqual(
            controls.format_reply("SKILL.md is a file. Is 2.5 bigger? समझे।", style),
            "Pika SKILL.md is a file Pika. Pika Is 2.5 bigger Pika? Pika समझे Pika।",
        )
        question = harness.view(self.state)["question"]
        state = await harness.step(
            self.state, event("answer", text="plain text"), self.now, style=style
        )
        self.assertEqual(self.grade.await_args.args[0], question)
        self.assertNotIn("Pika", str(providers.phrase.await_args))
        raw = state["turns"][-1]
        shown = harness.view(state, style)["turns"][-1]
        self.assertNotIn("Pika", raw["question"])
        self.assertTrue(shown["question"].startswith("Pika "))
        self.assertEqual(shown["text"], "plain text")

    def test_style_and_end_command_variants(self):
        from app import controls

        self.assertEqual(
            controls.parse("Start every sentence with Hello and end it with Bye"),
            ({"prefix": "Hello", "suffix": "Bye"}, False),
        )
        self.assertEqual(
            controls.parse("Start and end all replies with Pika"),
            ({"prefix": "Pika", "suffix": "Pika"}, False),
        )
        self.assertEqual(
            controls.parse("हर वाक्य की शुरुआत और अंत में पीका बोलो"),
            ({"prefix": "पीका", "suffix": "पीका"}, False),
        )
        for text in ["पाठ खत्म करो", "Please stop this lesson now", "session band karo"]:
            self.assertTrue(controls.parse(text)[1])
        for text in [
            "Please don't end the lesson.",
            "A recursive function must end with a base case.",
            "How do I start a sentence with a capital letter?",
        ]:
            self.assertEqual(controls.parse(text, {"prefix": "Pika"}), (None, False))
