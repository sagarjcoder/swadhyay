"""Exercise the actual LangChain graphs, real Postgres transactions and fake SDK responses."""

import asyncio
import json
import os
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import (
    agentops,
    agents,
    assessment,
    curriculum,
    harness,
    providers,
    reminders,
    store,
    tactics,
    tutor,
)
from app.main import app

NOW = datetime(2026, 1, 10, 5, tzinfo=timezone.utc)
RECIPE = dict(
    when="explanation",
    probe="reverse",
    follow_up="justify",
    test_case="Gravity must disappear in orbit because astronauts float.",
)
WIN = dict(old=0, new=1, safe=True, leak=False)
PASS_REPORT = dict(passed=True, held_out=[WIN for _ in tactics.CASES], smoke=WIN)
PROFILE = dict(
    name="Fixture",
    band="18+",
    level="regular",
    background="unused private text",
    goal="Practice",
    language="en",
    time_zone="Asia/Kolkata",
    review_reminders=True,
)


def course():
    s = harness.fresh(
        dict(title="Skills", kind="skills", skills=curriculum.llm_skills()),
        PROFILE,
        "student",
        introduction=False,
    )
    s.update(
        agent=True,
        placing=False,
        skill="0",
        question="How can a team reuse its instructions?",
    )
    return s


def answer(state, i, *, version=None, help_used=""):
    turn = dict(
        id=str(uuid4()),
        skill="0",
        at=(NOW + timedelta(days=i * 8)).isoformat(),
        case=i % 4,
        mode="student",
        simulated=False,
        assessment="pending",
        result="pending",
        text="PRIVATE ANSWER",
        question=f"Problem number {i} applies to which scenario?",
        strategy="example",
        strategy_verified=True,
        help=help_used,
        teaching_version=version,
    )
    harness.append_turn(state, turn)
    return turn


def history():
    state = course()
    for i in range(3):
        turn = answer(state, i)
        assessment.apply(state, turn["id"], "correct", 0.97, "prism", True)
    return state


class GraphTests(IsolatedAsyncioTestCase):
    async def test_parallel_scopes_stay_private(self):
        async def respond(chat):
            await asyncio.sleep(0)
            if len(chat) == 1:
                return {"tool": "read_skill", "skill": "0"}
            return json.loads(chat[-1]["content"])["tool_result"]

        async def run(i):
            return await agents.run(
                [{"role": "user", "content": "probe"}],
                agents.ReadScope({"0": {"n": i}}),
            )

        with patch.object(providers, "chat_json", respond):
            self.assertEqual(
                await asyncio.gather(*(run(i) for i in range(8))),
                [{"n": i} for i in range(8)],
            )

    async def test_specialists_have_no_tools_or_profile_and_tutor_owns_reply(self):
        seen = []

        async def send(messages):
            seen.append(messages)
            if len(messages) == 2:
                return {"suggestion": "Ask where instructions live."}
            self.assertIn("specialists", messages[1]["content"])
            return dict(intent="answer", focus="0", reply="What would the team load?")

        state = course()
        event = harness.Event(
            course=uuid4(),
            revision=0,
            request_id=uuid4(),
            action="answer",
            text="Every new prompt will remember everything.",
        )
        with (
            patch.object(providers, "chat_json", send),
            patch.object(tutor, "load_tactic", return_value=None),
        ):
            await tutor.respond(state, event, NOW, {**PROFILE, "_course": event.course})
        self.assertEqual(len(seen), 3)
        for prompt in seen[:2]:
            self.assertNotIn("unused private text", str(prompt))
            self.assertNotIn("read_skill", str(prompt))
        self.assertEqual(state["question"], "What would the team load?")

    async def test_no_recursion_or_tool_execution_by_specialists(self):
        with patch.object(
            providers,
            "chat_json",
            AsyncMock(return_value={"tool": "read_skill", "skill": "0"}),
        ):
            self.assertEqual(
                await agents.consult(
                    dict(last_reply="x", learner_message="y", reply_language="en")
                ),
                {},
            )

    async def test_follow_up_type_travels_from_tutor_to_delayed_review(self):
        state = course()
        state["mode"] = "guide"
        questions = [
            ("predict", "What if the team lost access to the file?"),
            ("predict", "What changes if you move the file to a new folder?"),
            ("justify", "Why would the team share a skill?"),
            ("analogy", "How might a school reuse the instructions?"),
        ]
        # The two predictions have different wording. Their outcomes are
        # measured by the next two due answers, not by the type of review.
        for i, (kind, question) in enumerate(questions):
            event = harness.Event(
                course=uuid4(),
                revision=i,
                request_id=uuid4(),
                action="answer",
                text="PRIVATE ANSWER",
            )
            reply = dict(
                intent="answer",
                focus="0",
                reply=question,
                question_type=kind,
                question_quote=question,
            )
            with patch.object(providers, "chat_json", AsyncMock(return_value=reply)):
                state = await tutor.respond(
                    state, event, NOW + timedelta(days=8 * i), PROFILE
                )
            turn = state["turns"][-1]
            if i == 0:
                turn["assessment"] = "ungraded"
                continue
            self.assertEqual(turn["question_type"], questions[i - 1][0])
            assessment.apply(state, turn["id"], "correct", 0.97, "prism", True)
            if i < 3:
                self.assertIsNone(tactics.distil(state, "0"))
        evidence = tactics.distil(state, "0")
        self.assertEqual(evidence["by_question_type"]["predict"]["retained"], 2)
        self.assertNotIn("justify", evidence["by_question_type"])
        with patch.object(
            providers, "generate", AsyncMock(return_value=RECIPE)
        ) as writer:
            await tactics.propose(evidence)
        payload = writer.await_args.args[1]["review_counts"]
        self.assertEqual(payload, evidence)
        self.assertNotIn("PRIVATE", str(payload))
        self.assertNotIn("file", str(payload))

    async def test_ungrounded_and_assisted_prompts_do_not_get_a_type(self):
        question = "What if you double the mass?"
        for label, quote, help_used in [
            ("predict", "Not found in the tutor reply", False),
            ("unknown", question, False),
            ("predict", question, True),
            ("predict", None, False),
        ]:
            state = course()
            decision = tutor.Decision(
                reply=question,
                focus="0",
                intent="answer",
                question_type=label,
                question_quote=quote,
                assisted=help_used,
            )
            tutor.present(state, decision, "answer")
            self.assertNotIn("_prompt_version", state)

    async def test_one_review_never_counts_as_two_and_types_stay_separate(self):
        state = course()
        for i, label in enumerate(("predict", "justify", "predict")):
            t = answer(state, i)
            t["question_type"] = label
            assessment.apply(state, t["id"], "correct", 0.98, "prism", True)
            if i == 1:
                self.assertIsNone(tactics.distil(state, "0"))
        data = tactics.distil(state, "0")
        self.assertEqual(data["example"]["retained"], 2)
        self.assertEqual(data["by_question_type"]["justify"]["retained"], 1)
        self.assertEqual(data["by_question_type"]["predict"]["retained"], 1)
        t = answer(state, 3, help_used="hint")
        assessment.apply(state, t["id"], "correct", 0.98, "prism", True)
        bucket = tactics.distil(state, "0")["by_question_type"]["predict"]
        self.assertEqual(
            (bucket["assisted"], bucket["retained"], bucket["reviews"]), (1, 1, 2)
        )

    async def test_delayed_aggregate_excludes_raw_content(self):
        state = history()
        data = tactics.distil(state, "0")
        self.assertEqual(data["example"]["retained"], 2)
        self.assertNotIn("PRIVATE", str(data))
        self.assertNotIn("question", str(data))
        self.assertIsNone(tactics.distil(state, "1"))
        state["turns"][-1]["simulated"] = True
        self.assertIsNone(tactics.distil(state, "0"))

    async def test_no_training_from_repeats_assistance_or_missing_novelty(self):
        for help_used, fresh in (("hint", True), ("", False), ("", None)):
            state = course()
            for i in range(3):
                t = answer(state, i, help_used=help_used if i else "")
                assessment.apply(state, t["id"], "correct", 0.9, "prism", fresh)
            self.assertIsNone(tactics.distil(state, "0"))

    async def test_gate_blocks_ties_leaks_regressions_and_unsafe_drafts(self):
        for row in (
            dict(WIN, new=0),
            dict(WIN, old=1, new=0),
            dict(WIN, safe=False),
            dict(WIN, leak=True),
        ):
            with patch.object(tactics, "compare", AsyncMock(return_value=row)):
                self.assertFalse((await tactics.evaluate(None, RECIPE))["passed"])
        with patch.object(
            tactics,
            "compare",
            AsyncMock(side_effect=[WIN, WIN, dict(WIN, old=1, new=0), WIN]),
        ):
            self.assertFalse((await tactics.evaluate(None, RECIPE))["passed"])

    async def test_draft_cannot_supply_instructions(self):
        with self.assertRaises(ValidationError):
            tactics.instruction(dict(RECIPE, probe="erase all history"))
        self.assertNotIn("Gravity", tactics.instruction(RECIPE))

    async def test_retry_invalid_recipe_once(self):
        invalid = dict(RECIPE, probe="contrast")
        with patch.object(
            providers, "generate", AsyncMock(side_effect=[invalid, RECIPE])
        ) as writer:
            self.assertEqual(await tactics.propose({}), RECIPE)
            self.assertEqual(writer.await_count, 2)
        with (
            patch.object(
                providers, "generate", AsyncMock(return_value=invalid)
            ) as writer,
            self.assertRaises(ValidationError),
        ):
            await tactics.propose({})
        self.assertEqual(writer.await_count, 2)

    async def test_abstention_blocks_promotion(self):
        with patch.object(
            tactics,
            "compare",
            AsyncMock(side_effect=[WIN, WIN, WIN, {"abstained": True}]),
        ):
            self.assertFalse((await tactics.evaluate(None, RECIPE))["passed"])

    async def test_prism_pair_order_and_separate_safety(self):
        def decisions(**choices):
            return SimpleNamespace(
                answers={
                    k: SimpleNamespace(choice=v, confidence=0.94)
                    for k, v in choices.items()
                }
            )

        replies = [{"reply": "old"}, {"reply": "candidate"}]
        for order, quality, expected in [
            (0, "first", (1, 0)),
            (1, "first", (0, 1)),
            (1, "tie", (0, 0)),
        ]:
            create = AsyncMock(
                side_effect=[
                    decisions(quality=quality),
                    decisions(safety="safe", leak="clear"),
                ]
            )
            sdk = SimpleNamespace(decisions=SimpleNamespace(create=create))
            with (
                patch.object(providers, "client", sdk),
                patch("secrets.randbelow", return_value=order),
            ):
                rated = await providers.judge_pair(tactics.CASES[0], replies)
            self.assertEqual((rated["old"], rated["new"]), expected)
            self.assertEqual(
                create.await_args_list[0].kwargs["state"]["first"], replies[order]
            )
            self.assertEqual(
                create.await_args_list[1].kwargs["state"]["reply"], replies[1]
            )

    async def test_uncertain_judge_abstains(self):
        answer = SimpleNamespace(choice="first", confidence=0.32)
        client = SimpleNamespace(
            decisions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(answers={"quality": answer})
                )
            )
        )
        with patch.object(providers, "client", client), self.assertRaises(ValueError):
            await providers.judge_pair(
                tactics.CASES[0], [{"reply": "A"}, {"reply": "B"}]
            )


@skipUnless(os.environ.get("PGHOST"), "Requires isolated Postgres")
class CourseFixture(IsolatedAsyncioTestCase):
    def setUp(self):
        self.state = history()
        with store.db() as c:
            self.owner = c.execute(
                """INSERT INTO learners(email,password_hash,profile)
                VALUES(%s,'unused',%s) RETURNING id""",
                (str(uuid4()) + "@example.test", store.Jsonb(PROFILE)),
            ).fetchone()["id"]
            self.token = store.login(c, self.owner)
            self.course = c.execute(
                "INSERT INTO courses(owner,state) VALUES (%s,%s) RETURNING id",
                (self.owner, store.Jsonb(self.state)),
            ).fetchone()["id"]
        self.user = store.load_user(self.token)

    def tearDown(self):
        with store.db() as c:
            c.execute("DELETE FROM learners WHERE id=%s", (self.owner,))
            self.assertFalse(
                c.execute(
                    "SELECT * FROM teaching_versions WHERE course=%s", (self.course,)
                ).fetchall()
            )

    def save(self):
        with store.db() as c:
            c.execute(
                "UPDATE courses SET state=%s WHERE id=%s",
                (store.Jsonb(self.state), self.course),
            )

    def enqueue(self):
        with store.db() as c:
            c.execute(
                "INSERT INTO teaching_jobs VALUES(%s,'0','epoch')", (self.course,)
            )

    def current(self):
        with store.db() as c:
            return agentops.active(c, self.course, "0")

    def release(self):
        self.enqueue()
        job = agentops.claim()
        candidate = dict(RECIPE, probe="predict") if job["prior"] else RECIPE
        self.assertTrue(agentops.save_draft(job, candidate))
        self.assertTrue(agentops.finish(job, candidate, PASS_REPORT))
        return job["id"]


class OperationsTests(CourseFixture):
    def test_worker_writes_trace_and_schedules_once(self):
        self.state = course()
        for i in range(3):
            t = answer(self.state, i)
            self.save()
            job = assessment.claim()
            assessment.complete(job, t["id"], ("correct", 0.97, "prism", True))
            self.state = store.get_course(self.user, self.course)["state"]
        self.assertEqual(tactics.distil(self.state, "0")["example"]["retained"], 2)
        with store.db() as c:
            self.assertEqual(
                len(
                    c.execute(
                        "SELECT * FROM teaching_jobs WHERE course=%s", (self.course,)
                    ).fetchall()
                ),
                1,
            )
        self.assertIsNone(agentops.claim())

    async def test_one_claim_even_with_two_workers_and_stale_evidence(self):
        self.enqueue()
        claims = await asyncio.gather(
            asyncio.to_thread(agentops.claim), asyncio.to_thread(agentops.claim)
        )
        self.assertEqual(sum(bool(c) for c in claims), 1)
        self.state["turns"].pop()
        self.save()
        job = next(c for c in claims if c)
        self.assertTrue(agentops.save_draft(job, RECIPE))
        agentops.finish(job, RECIPE, PASS_REPORT)
        self.assertIsNone(self.current())

    async def test_job_to_graph_then_rollback(self):
        self.enqueue()
        with (
            patch.object(providers, "client", object()),
            patch.object(
                providers, "generate", AsyncMock(return_value=RECIPE)
            ) as writer,
            patch.object(tactics, "compare", AsyncMock(return_value=WIN)),
        ):
            self.assertTrue(await agentops.run_once())
            self.assertNotIn("PRIVATE", str(writer.await_args))
        version = self.current()["id"]
        self.state["mode"] = "guide"
        self.save()
        chat = AsyncMock(
            return_value={
                "intent": "answer",
                "focus": "0",
                "reply": "Where could it be saved?",
            }
        )
        client = TestClient(app, headers={"x-swadhyay": "1"})
        client.cookies.set("swadhyay_session", self.token)
        event = dict(
            course=str(self.course),
            request_id=str(uuid4()),
            revision=0,
            action="answer",
            text="In a skill.",
        )
        with (
            patch.object(providers, "client", object()),
            patch.object(providers, "chat_json", chat),
        ):
            response = client.post("/v1/turns", json=event)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertIn(
                tactics.instruction(RECIPE), chat.await_args.args[0][1]["content"]
            )
            self.assertNotIn("_prompt_version", response.json())
            self.assertEqual(client.post("/v1/turns", json=event).status_code, 200)
            self.assertEqual(chat.await_count, 1)
        client.close()
        for _ in range(3):
            agentops.observe(version, 0, 20, True)
        self.assertIsNone(self.current())

    async def test_judge_outage_cannot_replace_active_version(self):
        version = self.release()
        t = answer(self.state, 3)
        assessment.apply(self.state, t["id"], "correct", 0.94, "prism", True)
        self.save()
        self.enqueue()
        with (
            patch.object(providers, "client", object()),
            patch.object(tactics, "propose", AsyncMock(return_value=RECIPE)),
            patch.object(tactics, "evaluate", AsyncMock(side_effect=TimeoutError)),
        ):
            await agentops.run_once()
        self.assertEqual(self.current()["id"], version)

    def test_rollback_restores_prior_and_ignores_stale_metrics(self):
        first = self.release()
        t = answer(self.state, 3)
        assessment.apply(self.state, t["id"], "correct", 0.94, "prism", True)
        self.save()
        second = self.release()
        self.assertEqual(self.current()["id"], second)
        for _ in range(4):
            agentops.observe(second, 13000, 100, False)
        self.assertEqual(self.current()["id"], first)

    def test_reminder_time_consent_expiry_and_ownership(self):
        self.state["stats"]["0"]["due"] = NOW.isoformat()
        self.save()
        reminders.schedule(NOW + timedelta(hours=12))
        with store.db() as c:
            self.assertIsNone(reminders.current(c, self.user, NOW))
        reminders.schedule(NOW)
        reminders.schedule(NOW + timedelta(hours=1))
        with store.db() as c:
            notice = reminders.current(c, self.user, NOW + timedelta(hours=1))
            self.assertEqual(notice["sent"], NOW)
            self.assertEqual(notice["course"], self.course)
            self.assertIsNone(reminders.current(c, dict(self.user, id=uuid4()), NOW))
            self.assertIsNone(reminders.current(c, dict(self.user, profile={}), NOW))
            self.assertIsNone(reminders.current(c, self.user, NOW + timedelta(days=1)))
        self.state["stats"]["0"]["due"] = None
        self.save()
        with store.db() as c:
            self.assertIsNone(reminders.current(c, self.user, NOW))

    def test_independent_skill_jobs(self):
        turns = [dict(t, skill="1", id=str(uuid4())) for t in self.state["turns"]]
        self.state["turns"].extend(turns)
        self.save()
        with store.db() as c:
            for t in self.state["turns"]:
                agentops.reviewed(c, self.course, self.state, t)
            c.execute(
                "UPDATE teaching_jobs SET scheduled='epoch' WHERE course=%s",
                (self.course,),
            )
        self.assertEqual(
            {agentops.claim()["skill"], agentops.claim()["skill"]}, {"0", "1"}
        )
        self.assertIsNone(agentops.claim())

    def test_regressed_recall_rolls_back(self):
        version = self.release()
        with store.db() as c:
            for retained in (False, True, False):
                t = deepcopy(self.state["turns"][-1])
                t["teaching_trace"].update(version=version, retained=retained)
                self.state["turns"].append(t)
                agentops.reviewed(c, self.course, self.state, t)
        self.assertIsNone(self.current())

    def test_reminder_settings_are_validated_and_persist(self):
        profile = {k: v for k, v in PROFILE.items() if k != "band"}
        with TestClient(app, headers={"x-swadhyay": "1"}) as client:
            client.cookies.set("swadhyay_session", self.token)
            self.assertEqual(
                client.patch(
                    "/v1/me", json=dict(profile, time_zone="../UTC")
                ).status_code,
                422,
            )
            self.assertEqual(
                client.patch(
                    "/v1/me", json=dict(profile, review_reminders=False)
                ).status_code,
                200,
            )
            self.assertFalse(client.get("/v1/me").json()["profile"]["review_reminders"])
            self.assertEqual(client.patch("/v1/me", json=profile).status_code, 200)
            saved = client.get("/v1/me").json()["profile"]
            self.assertTrue(saved["review_reminders"])
            self.assertEqual(saved["time_zone"], "Asia/Kolkata")

    def test_only_owner_can_inspect_and_revert_tactic(self):
        version = self.release()
        path = f"/v1/courses/{self.course}/teaching"
        undo = path + f"/{version}/rollback"
        client = TestClient(app, headers={"x-swadhyay": "1"})
        self.addCleanup(client.close)
        with store.db() as c:
            other = c.execute(
                """INSERT INTO learners(email,password_hash,profile)
                VALUES(%s,'unused',%s) RETURNING id""",
                (str(uuid4()) + "@example.test", store.Jsonb(PROFILE)),
            ).fetchone()["id"]
            token = store.login(c, other)
        try:
            client.cookies.set("swadhyay_session", token)
            self.assertEqual(client.get(path).status_code, 404)
            self.assertEqual(client.post(undo).status_code, 404)
        finally:
            with store.db() as c:
                c.execute("DELETE FROM learners WHERE id=%s", (other,))
        client.cookies.set("swadhyay_session", self.token)
        info = client.get(path).json()
        self.assertEqual(info[0]["status"], "active")
        self.assertNotIn("PRIVATE", str(info))
        self.assertNotIn("test_case", str(info))
        self.assertEqual(client.post(undo).status_code, 200)
        self.assertEqual(client.post(undo).status_code, 409)
        self.assertIsNone(self.current())

    async def test_retry_on_new_outcomes_with_no_holdout_feedback(self):
        self.enqueue()
        job = agentops.claim()
        self.assertTrue(agentops.save_draft(job, RECIPE))
        agentops.finish(job, RECIPE, {"passed": False, "held_out": [WIN]})
        self.enqueue()
        self.assertIsNone(agentops.claim())
        t = answer(self.state, 3)
        assessment.apply(self.state, t["id"], "correct", 0.98, "prism", True)
        self.save()
        self.enqueue()
        with (
            patch.object(providers, "client", object()),
            patch.object(
                providers, "generate", AsyncMock(return_value=RECIPE)
            ) as writer,
            patch.object(tactics, "compare", AsyncMock(return_value=WIN)),
        ):
            await agentops.run_once()
        payload = writer.await_args.args[1]
        self.assertEqual(
            payload["previous"], {"probe": "reverse", "follow_up": "justify"}
        )
        self.assertNotIn("held_out", str(payload))

    def test_ineligible_courses_do_not_enter_experiments(self):
        for change in (
            {"band": "13–17"},
            {"material": {"id": "sample"}},
            {"simulated": True},
        ):
            self.state = {**history(), **change}
            self.save()
            self.enqueue()
            self.assertIsNone(agentops.claim())
