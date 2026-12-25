"""Document AI contract and integration. Never send fixtures to a real provider."""

import os
from datetime import timedelta
from types import SimpleNamespace as Obj
from unittest import IsolatedAsyncioTestCase, TestCase, skipUnless
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app import assessment, grounding, materials, providers, store
from app.main import app

PAGES = [
    {"page": 1, "text": "The first page stays private."},
    {"page": 2, "text": "The test pond holds thirty litres."},
]
REF = {"page": 2, "quote": "thirty litres"}


def plan():
    return dict(
        title="Pond",
        skills=[
            dict(
                title=f"Capacity {i}",
                example="A pond holds thirty litres.",
                answer="Thirty litres.",
                hint="Look at the pond.",
                rubric="Check capacity.",
                probe=(
                    "How much water?",
                    "What unit is used?",
                    "Which pond?",
                    "What does it hold?",
                )[i],
                citation=REF,
            )
            for i in range(4)
        ],
    )


def parse_result():
    def block(i, txt):
        return Obj(reading_order=i, text=txt)

    return Obj(
        documents=[
            Obj(
                partial=False,
                status="completed",
                page_count=2,
                pages=[
                    Obj(
                        page_num=2,
                        status="completed",
                        blocks=[block(2, "second"), block(1, "first")],
                    ),
                    Obj(page_num=1, status="completed", blocks=[]),
                ],
            )
        ]
    )


class ParsingTest(IsolatedAsyncioTestCase):
    def test_page_and_block_order_and_blank_pages(self):
        result = parse_result()
        self.assertEqual(
            materials.read_pages(result),
            [{"page": 1, "text": ""}, {"page": 2, "text": "first\n\nsecond"}],
        )
        result.documents[0].pages.pop()
        with self.assertRaisesRegex(materials.Unreadable, "incomplete"):
            materials.read_pages(result)

    def test_incomplete_empty_and_oversized_results(self):
        result = parse_result()
        doc = result.documents[0]
        doc.partial = True
        with self.assertRaisesRegex(materials.Unreadable, "incomplete"):
            materials.read_pages(result)
        doc.partial = False
        doc.pages[0].blocks = []
        with self.assertRaisesRegex(materials.Unreadable, "no_text"):
            materials.read_pages(result)
        with (
            patch.object(materials, "MAX_TEXT", 2),
            self.assertRaisesRegex(materials.Unreadable, "too_much_text"),
        ):
            materials.read_pages(parse_result())

    def test_only_verbatim_sentences_get_automatic_links(self):
        matched = grounding.validate_reply(
            [], PAGES, "The test pond holds thirty litres. How much is left?"
        )
        self.assertEqual(matched[0].page, 2)
        self.assertEqual(
            grounding.validate_reply([], PAGES, "The test pond holds eighty litres."),
            [],
        )

    def test_retrieval_and_evidence_validation(self):
        pages = [
            dict(
                page=i, text="ordinary text " * 180 + "rareword" + str(i) + " . " * 500
            )
            for i in range(1, 21)
        ]
        snippets = grounding.select(pages, "Find rareword19 on page 19")
        self.assertEqual({s["page"] for s in snippets}, set(range(1, 21)))
        self.assertLessEqual(sum(len(s["text"]) for s in snippets), 18000)
        cite = grounding.Citation(page=19, quote="rareword19")
        self.assertIsNotNone(grounding.verify(cite, snippets))
        self.assertIsNone(
            grounding.verify(cite.model_copy(update={"page": 18}), snippets)
        )
        self.assertIsNone(
            grounding.verify(cite.model_copy(update={"quote": "fake"}), snippets)
        )

    async def test_job_submission_uses_stable_id_and_private_filename(self):
        job = dict(
            id=uuid4(),
            source_language="or",
            mime="image/png",
            raw=b"test",
            content_type="mixed",
            job_id=None,
            age=timedelta(),
        )
        doc = Obj(parse=AsyncMock(return_value=Obj(job_id="job")))
        with (
            patch.object(providers, "client", Obj(doc_ai=doc)),
            patch.object(materials, "save") as save,
        ):
            await materials.process(job)
            self.assertEqual(doc.parse.await_args.kwargs["language"], "od-IN")
            self.assertEqual(
                doc.parse.await_args.kwargs["idempotency_key"], str(job["id"])
            )
            self.assertEqual(doc.parse.await_args.kwargs["file"][0][0], "source.png")
            save.assert_called_once_with(job, "processing", job_id="job", delay=3)

    async def test_supervised_filter_rejects_before_publication(self):
        doc = Obj(
            get_status=AsyncMock(return_value=Obj(status="completed")),
            get_results=AsyncMock(return_value=parse_result()),
        )
        job = dict(band="under 13", job_id="job", age=timedelta())
        with (
            patch.object(providers, "client", Obj(doc_ai=doc)),
            patch.object(providers, "suitable_for_learner", return_value=False),
            patch.object(materials, "save") as save,
        ):
            await materials.process(job)
            save.assert_called_once_with(job, "failed", error="supervised_review")

    async def test_grading_receives_the_question_evidence(self):
        t = dict(id="turn", skill="0", question="How much?", text="30", citations=[REF])
        s = dict(
            cards={"0": dict(rubric="Check capacity.")},
            material={"id": "example"},
            turns=[t],
        )
        with patch.object(
            providers, "assess", return_value=("correct", 0.92)
        ) as assess:
            await assessment.evaluate(s, t)
            self.assertIn("thirty litres", assess.await_args.args[2])


@skipUnless(os.getenv("PGHOST"), "Needs Compose PostgreSQL")
class MaterialRoutesTest(TestCase):
    def setUp(self):
        mock = patch.object(providers, "client", object())
        mock.start()
        self.addCleanup(mock.stop)
        self.user = self.account()
        self.other = self.account()
        with store.db() as conn:
            row = conn.execute(
                """INSERT INTO materials(owner,name,mime,size_bytes,source_language,content_type,fingerprint,status,pages,page_count)
                VALUES(%s,'file.pdf','application/pdf',100,'en','printed','test','ready',%s,2) RETURNING id""",
                (self.owner, store.Jsonb(PAGES)),
            ).fetchone()
        self.mid = str(row["id"])
        self.path = "/v1/materials/" + self.mid

    def account(self):
        client = TestClient(app, headers={"x-swadhyay": "1"})
        email = str(uuid4()) + "@example.com"
        result = client.post(
            "/v1/signup",
            json=dict(
                email=email,
                password="temporary-password",
                profile=dict(
                    name="Learner",
                    age=22,
                    goal="Study",
                    background="Engineer",
                    language="en",
                ),
            ),
        )
        self.assertEqual(result.status_code, 200)
        with store.db() as conn:
            owner = conn.execute(
                "SELECT id FROM learners WHERE email=%s", (email,)
            ).fetchone()["id"]
        if not hasattr(self, "owner"):
            self.owner = owner

        def cleanup():
            with store.db() as conn:
                conn.execute("DELETE FROM learners WHERE id=%s", (owner,))
            client.close()

        self.addCleanup(cleanup)
        return client

    def test_bad_uploads_and_limits(self):
        headers = {"content-type": "image/png", "x-file-name": "notes.png"}
        self.assertEqual(
            self.user.post(
                "/v1/materials", content=b"wrong type" * 10, headers=headers
            ).status_code,
            415,
        )
        with patch.object(materials, "MAX_BYTES", 60):
            self.assertEqual(
                self.user.post(
                    "/v1/materials", content=b"x" * 61, headers=headers
                ).status_code,
                413,
            )
        self.assertEqual(
            self.user.post("/v1/courses", content=b"x" * 17000).status_code, 413
        )
        self.assertEqual(
            self.user.post(
                "/v1/courses", json={"material_id": self.mid, "last_page": 5}
            ).status_code,
            422,
        )

    def test_isolation_and_preview(self):
        self.assertEqual(self.user.get(self.path + "/pages/2").json(), PAGES[1])
        self.assertNotIn("pages", self.user.get(self.path).json())
        self.assertNotIn("raw", self.user.get(self.path).json())
        self.assertEqual(self.other.get("/v1/materials").json()["materials"], [])
        self.assertEqual(self.other.get(self.path).status_code, 404)
        self.assertEqual(self.other.get(self.path + "/pages/2").status_code, 404)
        self.assertEqual(
            self.other.post("/v1/courses", json={"material_id": self.mid}).status_code,
            404,
        )
        self.assertEqual(self.other.delete(self.path).status_code, 404)
        self.assertEqual(
            self.user.get("/v1/export").json()["materials"][0]["pages"], PAGES
        )

    def test_scope_turns_reset_resume_and_delete(self):
        decision = dict(
            intent="help", focus="0", reply="It holds thirty litres.", citations=[REF]
        )
        with (
            patch.object(providers, "generate", return_value=plan()) as planner,
            patch.object(providers, "chat_json", return_value=decision) as chat,
        ):
            res = self.user.post(
                "/v1/courses",
                json={
                    "topic": "Newton's third law",
                    "material_id": self.mid,
                    "first_page": 2,
                },
            )
            self.assertEqual(res.status_code, 200, res.text[:90])
            self.assertEqual(planner.await_args.args[1]["passages"], PAGES[1:])
            state = res.json()
            self.assertEqual(state["skill_sources"]["0"], REF)

            def step(action, **extra):
                resp = self.user.post(
                    "/v1/turns",
                    json=dict(
                        course=state["id"],
                        revision=state["revision"],
                        request_id=str(uuid4()),
                        action=action,
                        **extra,
                    ),
                )
                self.assertEqual(resp.status_code, 200, resp.text[:90])
                state.update(resp.json())
                self.assertEqual(state["material"]["first_page"], 2)
                self.assertNotIn("_pages", resp.text)
                self.assertNotIn("first page stays private", resp.text)

            step("answer", channel="voice", text="What does it hold?")
            self.assertEqual(state["turns"][-1]["citations"], [REF])
            step("correct", text="Please explain.")
            step("review")
            step("finish_review")
            step("end")
            step("resume")
            step("reset")
            self.assertIn("thirty litres", str(chat.await_args))
            self.assertNotIn("first page stays private", str(chat.await_args_list))
        self.assertEqual(
            self.user.get("/v1/me").json()["courses"][0]["material"]["id"], self.mid
        )
        self.assertEqual(self.user.delete(self.path).status_code, 409)
        self.assertEqual(
            self.user.request(
                "DELETE", self.path, json={"delete_lessons": True}
            ).json()["deleted_lessons"],
            1,
        )
        self.assertEqual(self.user.get("/v1/courses/" + state["id"]).status_code, 404)
        self.assertEqual(self.user.get(self.path).status_code, 404)
