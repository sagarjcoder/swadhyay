"""Configured-provider turns with deterministic decisions and a controlled clock."""

import json
from types import SimpleNamespace as Obj
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from app import assessment, curriculum, harness, providers, tutor
from tests.test_harness import event

QUESTION = "What does a reusable skill add beyond a one-off prompt?"
ANSWER = "It packages reusable instructions."
NEW = "How can two developers share a checklist next week?"


def decision(reply=NEW, **kw):
    return dict({"intent": "answer", "focus": "0", "reply": reply}, **kw)


class AgentPolicyTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.profile = dict(
            band="18+",
            level="regular",
            language="en",
            background="Developer",
            goal="Learn",
        )
        self.plan = dict(title="Skills", kind="skills", skills=curriculum.llm_skills())
        self.s = harness.fresh(self.plan, self.profile, introduction=False)
        self.s.update(agent=True, question=QUESTION)
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.real_chat = providers.chat_json
        self.chat = AsyncMock()
        self.enterContext(
            patch.multiple(
                providers,
                client=object(),
                chat_json=self.chat,
                generate=AsyncMock(return_value={}),
            )
        )

    async def send(self, action="answer", response=None, **kw):
        self.chat.return_value = response or decision()
        if action in ("answer", "correct"):
            kw.setdefault("text", ANSWER)
        self.s = await harness.step(
            self.s, event(action, **kw), self.now, profile=self.profile
        )
        return self.s

    def grade(self, result="correct", index=-1):
        turn = self.s["turns"][index]
        self.assertTrue(assessment.apply(self.s, turn["id"], result, 0.98, "prism"))
        return turn

    def generated_review(self):
        # These tests exercise model-authored questions without a fixed case bank.
        self.s["kind"] = "generated"
        for card in self.s["cards"].values():
            card["options"] = []

    async def baseline(self):
        self.generated_review()
        await self.send(response=decision("Thanks.", focus="1"))
        self.grade()
        self.now += timedelta(days=1, seconds=1)

    async def test_duplicate_with_new_case_never_proves_retention(self):
        await self.baseline()
        await self.send("resume", decision("Try again. " + QUESTION.upper()))
        # Replay an old saved prompt even if the current planner replaced a duplicate.
        self.s["question"] = "Try again. " + QUESTION.upper()
        await self.send()
        self.grade()
        r = self.s["stats"]["0"]
        self.assertEqual((r["level"], r["stage"], r["reviews"]["retained"]), (3, 0, 0))
        self.assertIsNone(r["preferred"])

    async def test_resume_hint_and_settings_survive_to_grade(self):
        await self.baseline()
        await self.send("resume", decision(NEW, assisted=True))
        await self.send("settings", decision(NEW), level="advanced")
        await self.send()
        self.assertTrue(self.grade()["help"])
        self.assertEqual(self.s["stats"]["0"]["level"], 3)

    async def test_opening_and_focus_choices_count_as_help(self):
        self.chat.return_value = decision(options=["A", "B"])
        await tutor.begin(self.s, self.profile, "Skills")
        await self.send()
        self.assertTrue(self.grade()["help"])
        await self.send("focus", decision(assisted=True), skill="1")
        await self.send()
        self.assertTrue(self.grade()["help"])

    async def test_per_skill_misses_and_undo(self):
        await self.send()
        self.grade("partial")
        await self.send(response=decision(intent="conversation"))
        await self.send(response=decision(NEW))
        self.grade("wrong")
        self.assertEqual(self.s["stats"]["0"]["misses"], 2)
        await self.send(response=decision(NEW))
        self.assertNotEqual(self.s["question"], NEW)
        self.assertEqual(self.s["support"], "hint")
        self.assertEqual(self.s["strategy"], "contrast")
        self.assertEqual(self.s["turns"][-1]["question"], NEW)
        self.grade()
        self.assertEqual(self.s["stats"]["0"]["misses"], 0)

    async def test_correction_reverses_miss_and_does_not_double_count(self):
        await self.send()
        self.grade("wrong")
        await self.send()
        self.grade("wrong")
        await self.send("correct", text="I meant it is reusable.")
        self.grade()
        self.assertEqual(self.s["stats"]["0"]["misses"], 0)
        self.assertEqual(len(self.s["turns"]), 2)

    async def test_guided_placement_and_edit(self):
        self.s = harness.fresh(self.plan, self.profile)
        await self.send(response=decision(intent="background"))
        questions = []
        for k in self.s["order"]:
            self.assertTrue(self.s["placing"])
            self.assertEqual(self.s["skill"], k)
            questions.append(self.s["question"])
            await self.send(response=decision(QUESTION))
            self.grade()
            if k == "0":
                await self.send("correct")
                self.grade("partial")
        self.assertEqual(len(set(questions)), 4)
        self.assertFalse(self.s["placing"])
        self.assertEqual([p["skill"] for p in self.s["placement"]], self.s["order"])
        self.assertEqual(
            [p["result"] for p in self.s["placement"]],
            ["partial", "correct", "correct", "correct"],
        )

    async def test_skip_and_help_do_not_award_placement(self):
        self.s = harness.fresh(self.plan, self.profile)
        await self.send(response=decision(intent="background"))
        await self.send("hint", decision(intent="help"))
        self.assertEqual(self.s["skill"], "0")
        await self.send("next")
        self.assertEqual(self.s["skill"], "1")
        self.assertEqual(self.s["skipped"], ["0"])
        self.assertFalse(self.s["placement"])
        await self.send("focus", skill="3")
        self.assertFalse(self.s["placing"])

    async def test_read_only_tool_returns_scoped_evidence(self):
        await self.baseline()
        self.chat.side_effect = [{"tool": "read_skill", "skill": "0"}, decision()]
        await self.send()
        messages = self.chat.await_args.args[0]
        self.assertEqual(self.chat.await_count, 3)
        result = json.loads(messages[-1]["content"])["tool_result"]
        self.assertEqual(result["skill"], "0")
        self.assertEqual(result["evidence"][-1]["result"], "correct")
        self.assertIn("rubric", result)
        self.assertIn("due", result)
        self.assertNotIn("turns", result)
        self.assertNotIn("read_skill", self.s["question"])

    async def test_tool_cannot_loop_or_address_another_course(self):
        for payload in (
            {"tool": "read_skill", "skill": "9"},
            {"tool": "read_skill", "skill": "1", "course": "foreign"},
            {"tool": "read_skill", "skill": "0"},
        ):
            self.chat.reset_mock()
            with self.assertRaises(tutor.TutorUnavailable):
                await self.send(response=payload)
            self.assertLessEqual(self.chat.await_count, 3)
            self.assertFalse(self.s["turns"])

    async def test_explicit_strategy_and_evidence(self):
        await self.send(
            "settings",
            decision(QUESTION, strategy="numbers", strategy_quote="invented"),
            approach="numbers",
        )
        await self.send()
        t = self.grade()
        self.assertFalse(t.get("strategy_verified"))
        self.assertIsNone(self.s["stats"]["0"]["preferred"])
        self.assertIn('"strategy": "numbers"', str(self.chat.await_args.args[0]))

    async def test_verified_tactic_can_be_reused_only_after_delay(self):
        self.generated_review()
        for i, prompt in enumerate(
            (
                "Suppose 2 teammates use a checklist. How could they share it?",
                "Imagine 3 developers. Where should their common script live?",
            )
        ):
            await self.send(
                "settings" if not i else "resume",
                decision(
                    prompt, strategy="numbers", strategy_quote=prompt.split(".")[0]
                ),
                **({} if i else {"approach": "numbers"}),
            )
            await self.send()
            self.grade()
            self.now += timedelta(days=1, seconds=1)
        self.assertEqual(self.s["stats"]["0"]["preferred"], "numbers")
        self.assertEqual(self.s["stats"]["0"]["level"], 4)

    async def test_pending_survives_trimming_concurrent_merge_and_simulation(self):
        for i in range(61):
            await self.send(text=str(i))
        self.assertEqual(sum(t["assessment"] == "pending" for t in self.s["turns"]), 61)
        latest = deepcopy(self.s)
        oldest = latest["turns"][0]["id"]
        await self.send("review")
        self.assertTrue(assessment.apply(latest, oldest, "wrong", 0.9, "prism"))
        assessment.merge(self.s, latest)
        await self.send("finish_review")
        self.assertEqual(self.s["stats"]["0"]["level"], 1)
        self.assertFalse(assessment.apply(self.s, oldest, "wrong", 0.9, "prism"))
        self.assertLessEqual(len(harness.view(self.s)["turns"]), 16)
        self.assertLessEqual(
            len(tutor.context(self.s, {}, "answer", ANSWER, "text", "en")["recent"]), 10
        )

    def test_duplicate_plan_is_rejected(self):
        card = dict(
            title="Recursion",
            example="Count down to zero.",
            rubric="Stops",
            hint="Think",
            answer="Base case",
            probe="When does it end?",
        )
        with self.assertRaises(ValueError):
            curriculum.parse_plan(dict(title="Recursion", skills=[card] * 4), "en")

    async def test_delayed_comparison_and_merge(self):
        await self.baseline()
        await self.send("resume", decision(NEW))
        await self.send(text="They can share a versioned checklist as a skill.")
        pending = deepcopy(self.s)
        for choice, confidence, expected in [
            ("fresh", 0.98, 4),
            ("fresh", 0.42, 3),
            ("practice", 0.99, 3),
            (None, None, 3),
        ]:
            with self.subTest(choice=choice, confidence=confidence):
                snapshot = deepcopy(pending)
                t = snapshot["turns"][-1]
                answers = {"understanding": Obj(choice="correct", confidence=0.94)}
                if choice:
                    answers["recall"] = Obj(choice=choice, confidence=confidence)
                create = AsyncMock(return_value=Obj(answers=answers))
                with patch.object(
                    providers, "client", Obj(decisions=Obj(create=create))
                ):
                    grade = await assessment.evaluate(snapshot, t)
                self.assertEqual(
                    create.await_args.kwargs["state"]["prior_task"], QUESTION
                )
                self.assertEqual(create.await_args.kwargs["state"]["question"], NEW)
                assessment.apply(snapshot, t["id"], *grade)
                current = deepcopy(pending)
                assessment.merge(current, snapshot)
                self.assertEqual(current["stats"]["0"]["level"], expected)
                self.assertEqual(
                    current["stats"]["0"]["reviews"]["retained"], int(expected == 4)
                )
                self.assertNotIn(
                    "question", harness.view(current)["stats"]["0"]["proof"]
                )

    async def test_deferred_misses_follow_the_original_skill(self):
        await self.send()
        await self.send(response=decision(focus="1"))
        self.grade("wrong", -2)
        self.grade("wrong")
        self.assertEqual(self.s["skill"], "1")
        self.assertEqual(self.s["misses"], 0)
        await self.send(response=decision(focus="2"))
        self.assertEqual(self.s["skill"], "0")
        self.assertEqual(self.s["support"], "hint")
        self.assertEqual(self.s["turns"][-1]["skill"], "1")

    async def test_generated_diagnostics_then_supported_practice(self):
        cards = {
            str(i): dict(
                title=f"Skill {i}",
                probe=f"How do you solve task {i}?",
                options=[],
                hint="Compare both cases.",
                example="Try a bakery.",
                answer="Use a queue.",
                rubric="Check order.",
            )
            for i in range(4)
        }
        self.s = harness.fresh(
            dict(title="Queues", kind="generated", skills=cards), self.profile
        )
        await self.send(response=decision(intent="background"))
        for k in cards:
            self.assertEqual(self.s["question"], cards[k]["probe"])
            await self.send(response=decision(feedback="You described the order."))
            self.assertEqual(self.s["turns"][-1]["note"], "You described the order.")
        self.assertIn("bakery", self.s["question"])
        self.assertEqual(self.s["support"], "hint")
        self.assertEqual(harness.view(self.s)["pending_count"], 4)

    async def test_assisted_permissions_review_uses_database_task(self):
        self.s["stats"]["2"].update(previous=0, needs_help=True)
        harness.select(self.s, "2", "due")
        self.assertTrue(tutor.authored_review(self.s))
        self.assertIn("database", self.s["question"])
        self.assertFalse(self.s["support"])

    async def test_simulation_reserves_next_recall_case(self):
        self.s["stats"]["0"]["previous"] = 1
        await self.send("review", skill="0")
        practice = self.s["question"]
        self.assertEqual(self.s["case"], 1)
        self.assertEqual(practice, harness.base_question(self.s))
        await self.send("finish_review")
        harness.select(self.s, "0", "due")
        self.assertEqual(self.s["case"], 2)
        self.assertNotEqual(practice, harness.base_question(self.s))

    async def test_old_baseline_uses_original_turn(self):
        await self.baseline()
        stats = self.s["stats"]["0"]
        for k in ("task", "question", "strategy_verified"):
            stats["proof"].pop(k)
        stats.pop("recent_tasks")
        stats["last"].pop("task")
        await self.send("resume")
        self.s["question"] = QUESTION
        await self.send()
        self.grade()
        self.assertEqual(self.s["stats"]["0"]["level"], 3)

    async def test_start_questions_is_not_a_skip_or_an_answer(self):
        self.s = harness.fresh(self.plan, self.profile)
        await self.send("next", decision(feedback="Excellent answer."))
        first = self.s["turns"][-1]
        self.assertEqual(first["text"], "Go to the questions")
        self.assertFalse(first["note"])
        self.assertEqual(first["assessment"], "ungraded")
        self.assertFalse(self.s.get("skipped"))
        await self.send("next", decision(feedback="Excellent answer."))
        self.assertEqual(self.s["turns"][-1]["text"], "Skip")
        self.assertFalse(self.s["turns"][-1]["note"])
        self.assertEqual(self.s["skipped"], ["0"])
        self.chat.assert_not_awaited()

    async def test_voice_explicit_skip_and_student_switch(self):
        self.s = harness.fresh(self.plan, self.profile)
        await self.send("next", channel="voice")
        await self.send("settings", decision(intent="instruction"), mode="student")
        self.assertFalse(self.s["placing"])
        self.assertEqual(self.s["mode"], "student")
        await self.send(channel="voice")
        self.assertEqual(self.s["turns"][-1]["assessment"], "pending")

    async def test_sdk_tool_round_trip_and_prism_contract(self):
        import httpx
        from sarvamai import AsyncSarvamAI

        await self.baseline()
        calls = []

        def respond(request):
            payload = json.loads(request.content)
            calls.append(payload)
            if payload["model"] == "sarvam-prism":

                def finding(label):
                    return {
                        "type": "choice",
                        "confidence": 0.96,
                        "choice": label,
                        "probabilities": {label: 0.96},
                    }

                return httpx.Response(
                    200,
                    json=dict(
                        model="sarvam-prism",
                        answers=dict(
                            understanding=finding("correct"), recall=finding("fresh")
                        ),
                        usage=dict(input_tokens=12, output_tokens=8),
                    ),
                )
            content = (
                {"tool": "read_skill", "skill": "0"}
                if len(calls) == 1
                else decision(NEW, intent="conversation")
                if len(calls) == 2
                else decision("What should happen next?")
            )
            return httpx.Response(
                200,
                json=dict(
                    id="check",
                    created=1,
                    model="sarvam-105b",
                    choices=[
                        dict(
                            index=0,
                            finish_reason="stop",
                            message=dict(role="assistant", content=json.dumps(content)),
                        )
                    ],
                ),
            )

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(respond)
        ) as transport:
            sdk = AsyncSarvamAI(
                api_subscription_key="offline-fixture", httpx_client=transport
            )
            # Exercise both SDK adapters, bypassing only the network.
            with (
                patch.object(providers, "client", sdk),
                patch.object(providers, "chat_json", self.real_chat),
            ):
                self.s = await harness.step(
                    self.s, event("resume"), self.now, profile=self.profile
                )
                self.s = await harness.step(
                    self.s,
                    event("answer", text="A shared skill can hold the team's steps."),
                    self.now,
                    profile=self.profile,
                )
                t = self.s["turns"][-1]
                outcome = await assessment.evaluate(self.s, t)
                self.assertEqual(outcome, ("correct", 0.96, "prism", True))
                self.assertTrue(assessment.apply(self.s, t["id"], *outcome))
        self.assertEqual(self.s["stats"]["0"]["level"], 4)
        self.assertEqual(len(calls), 4)
        self.assertNotIn("_reads", str(calls[0]))
        self.assertIn("tool_result", calls[1]["messages"][-1]["content"])
        self.assertEqual(set(calls[-1]["questions"]), {"understanding", "recall"})

    async def test_explicit_next_and_focus_override_a_stubborn_model(self):
        await self.send("next", decision(focus="0"))
        self.assertNotEqual(self.s["skill"], "0")
        await self.send("focus", decision(focus="0"), skill="3")
        self.assertEqual(self.s["skill"], "3")
        self.assertEqual(self.s["question"], harness.base_question(self.s))

    async def test_welcome_help_before_first_probe(self):
        self.s = harness.fresh(self.plan, self.profile)
        await self.send(response=decision(intent="help", focus="3"))
        self.assertFalse(self.s["placement"])
        await self.send(response=decision(intent="background"))
        self.assertEqual(self.s["skill"], "0")
        self.assertEqual(self.s["question"], harness.base_question(self.s))
        self.assertFalse(self.s["placement"])

    async def test_welcome_rechecks_help_before_showing_solution(self):
        self.s = harness.fresh(self.plan, self.profile)
        self.chat.side_effect = [
            decision("Here is the solution.", intent="help", assisted=True),
            decision("Thanks.", intent="background"),
        ]
        await self.send(text="I am a beginner. I have never studied this topic.")
        self.assertEqual(self.s["phase"], "open")
        self.assertFalse(self.s["support"])
        self.assertNotIn("solution", self.s["question"])

    async def test_welcome_help_keeps_first_answer_assisted(self):
        self.s = harness.fresh(self.plan, self.profile)
        await self.send(
            response=decision(intent="help", assisted=True), text="Please explain."
        )
        await self.send("next")
        self.assertEqual(self.s["support"], "hint")
        await self.send()
        self.assertEqual(self.grade()["help"], "hint")

    async def test_conversational_introduction_opens_first_check(self):
        self.s = harness.fresh(self.plan, self.profile)
        intro = "I have used loops but never tried recursion."
        await self.send(response=decision(intent="conversation"), text=intro)
        self.assertEqual(self.s["starting_point"], intro)
        self.assertEqual(self.s["phase"], "open")
        self.assertEqual(self.s["skill"], "0")
        self.assertFalse(self.s["placement"])
        self.assertEqual(self.s["turns"][-1]["assessment"], "ungraded")

    async def test_due_review_retries_unseen_clue_before_presentation(self):
        await self.baseline()
        self.chat.side_effect = [
            decision("A clue that gives it away.", intent="help", assisted=True),
            decision(NEW, intent="conversation"),
        ]
        await self.send("resume")
        self.assertEqual(self.s["question"], NEW)
        self.assertFalse(self.s["support"])
        self.assertEqual(self.s["reason"], "due")

    async def test_authored_recall_keeps_the_graded_skill(self):
        from app.lessons import SKILLS

        self.s = harness.fresh(
            dict(title="Physics", kind="physics", skills=SKILLS),
            self.profile,
            introduction=False,
        )
        await self.send(response=decision(focus="mass"))
        self.grade()
        self.now += timedelta(days=1, seconds=1)
        self.chat.reset_mock()
        await self.send(
            "resume",
            decision(
                "The forces are equal. Why does the lighter boat accelerate more?"
            ),
        )
        self.chat.assert_not_awaited()
        self.assertEqual(self.s["skill"], "force")
        self.assertEqual(self.s["question"], harness.base_question(self.s))
        self.assertIn("boats", self.s["question"])
        self.assertFalse(self.s["support"])
        self.assertTrue(self.s["strategy_verified"])

    async def test_recheck_distinguishes_tutor_help_from_learner_intent(self):
        for intent in ("help", "conversation"):
            with self.subTest(intent=intent):
                self.s = harness.fresh(self.plan, self.profile, introduction=False)
                self.s["question"] = QUESTION
                providers.generate.return_value = {"attempt": True, "quote": ANSWER}
                await self.send(response=decision(intent=intent))
                turn = self.s["turns"][-1]
                self.assertEqual(turn["assessment"], "pending")
                self.assertFalse(turn["help"])
                if intent == "help":
                    self.assertEqual(self.s["support"], "hint")

    async def test_recheck_requires_learner_evidence(self):
        providers.generate.return_value = {"attempt": True, "quote": ANSWER}
        await self.send(response=decision(intent="help"), text="Please explain.")
        self.assertEqual(self.s["turns"][-1]["assessment"], "ungraded")
        providers.generate.side_effect = TimeoutError
        await self.send(response=decision(intent="help"), text="I don't know.")
        self.assertEqual(self.s["turns"][-1]["assessment"], "ungraded")

    async def test_numerical_coaching_after_miss_uses_checked_example(self):
        from app.lessons import SKILLS

        self.s = harness.fresh(
            dict(title="Physics", kind="physics", skills=SKILLS),
            self.profile,
            introduction=False,
        )
        self.s["stats"]["force"]["misses"] = 1
        await self.send(
            response=decision("100 N on 30 kg gives 2 m/s².", focus="force"),
            text="Heavier skaters always exert more force.",
        )
        self.assertNotIn("100 N", self.s["question"])
        self.assertIn("60 N each", self.s["question"])
        self.assertIn("30 kg skater accelerates at 2 m/s²", self.s["question"])
        self.assertEqual(self.s["support"], "hint")

    async def test_placement_hint_cannot_reveal_the_direction(self):
        from app.lessons import SKILLS

        self.s = harness.fresh(
            dict(title="Physics", kind="physics", skills=SKILLS), self.profile
        )
        harness.select(self.s, "direction", "placement")
        await self.send("hint", decision("The answer is left.", intent="help"))
        self.chat.assert_not_awaited()
        self.assertEqual(self.s["support"], "hint")
        self.assertNotIn("left", self.s["question"])
        self.assertIn("wall", self.s["question"])
