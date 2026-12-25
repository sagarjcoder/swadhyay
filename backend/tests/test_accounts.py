"""Integration checks with generated accounts and no provider calls."""

import os
import secrets
from unittest import TestCase, skipUnless
from uuid import uuid4
from unittest.mock import patch
from app import mail, store, providers, voice

from app.main import app
from fastapi.testclient import TestClient


@skipUnless(os.getenv("PGHOST"), "Needs a local Compose database")
class AccountTest(TestCase):
    def setUp(self):
        offline = patch.object(providers, "client", None)
        offline.start()
        self.addCleanup(offline.stop)

    def code(self, client, email, purpose, guardian=None):
        with patch.object(mail, "deliver") as sent:
            res = client.post(
                "/v1/codes",
                json=dict(email=email, purpose=purpose, guardian_email=guardian),
            )
            self.assertEqual(res.status_code, 200)
            return sent.call_args.args[2]

    def test_ownership_retry_and_deletion(self):
        clients = []
        try:
            for i in range(2):
                client = TestClient(app, headers={"x-swadhyay": "1"})
                credentials = {
                    "email": secrets.token_hex(12) + "@example.com",
                    "password": secrets.token_urlsafe(20),
                }
                profile = {
                    "name": "Learner",
                    "age": 28,
                    "language": "en",
                    "goal": "Study mechanics",
                    "background": "Student",
                }
                signed_up = client.post(
                    "/v1/signup",
                    json={
                        **credentials,
                        "profile": profile,
                    },
                )
                self.assertEqual(signed_up.status_code, 200)
                clients.append((client, credentials))
                self.assertNotIn("age", client.get("/v1/me").json()["profile"])
            (first, login), (other, _) = clients
            course = first.post(
                "/v1/courses", json={"topic": "Newton’s third law"}
            ).json()
            path = "/v1/courses/" + course["id"]
            event = dict(
                course=course["id"], revision=0, action="hint", request_id=str(uuid4())
            )
            self.assertEqual(other.get(path).status_code, 404)
            self.assertEqual(other.post("/v1/turns", json=event).status_code, 404)
            for _ in range(2):
                updated = first.post("/v1/turns", json=event).json()
                self.assertEqual(updated["revision"], 1)
                self.assertEqual(len(updated["turns"]), 1)
            event["request_id"] = str(uuid4())
            self.assertEqual(first.post("/v1/turns", json=event).status_code, 409)
            with patch.object(providers, "client", object()):
                self.assertEqual(other.post(path + "/voice").status_code, 404)
                ticket = first.post("/v1/voice").json()["ticket"]
                redeemed = voice.redeem(ticket)
                self.assertIsNone(redeemed["course"])
                self.assertNotIn("cards", voice.state(redeemed)["state"])
                self.assertIsNone(voice.redeem(ticket))
                unused = first.post(path + "/voice").json()["ticket"]
            first.post("/v1/logout")
            self.assertIsNone(voice.state(redeemed))
            self.assertIsNone(voice.redeem(unused))
            self.assertEqual(first.post("/v1/voice").status_code, 401)
            self.assertEqual(first.get(path).status_code, 401)
            self.assertEqual(first.post("/v1/login", json=login).status_code, 200)
            self.assertEqual(first.get(path).json()["revision"], 1)
            self.assertEqual(other.get("/v1/export").json()["courses"], [])
        finally:
            for client, credentials in clients:
                if client.get("/v1/me").status_code == 401:
                    client.post("/v1/login", json=credentials)
                deleted = client.request(
                    "DELETE", "/v1/me", json={"password": credentials["password"]}
                )
                self.assertEqual(deleted.status_code, 200)
                self.assertEqual(client.get("/v1/me").status_code, 401)
                client.close()

    def test_supervision_recovery_and_revocation(self):
        client = TestClient(app, headers={"x-swadhyay": "1"})
        address = secrets.token_hex(10) + "@example.com"
        guardian = "guardian" + address
        original = secrets.token_urlsafe(18)
        new = secrets.token_urlsafe(18)
        profile = dict(
            name="Sam",
            age=10,
            language="hi",
            goal="Science",
            background="School",
            supervised=True,
            interests="Books",
        )
        data = dict(email=address, password=original, profile=profile)
        self.assertEqual(client.post("/v1/signup", json=data).status_code, 422)
        self.assertEqual(
            client.post(
                "/v1/codes",
                json=dict(email=address, purpose="guardian", guardian_email=address),
            ).status_code,
            422,
        )
        pin = self.code(client, address, "guardian", guardian)
        data.update(
            guardian_email=guardian,
            guardian_code=str((int(pin) + 1) % 10**8).zfill(8),
        )
        self.assertEqual(client.post("/v1/signup", json=data).status_code, 400)
        data.update(guardian_code=pin)
        self.assertEqual(client.post("/v1/signup", json=data).status_code, 200)
        try:
            self.assertEqual(client.post("/v1/signup", json=data).status_code, 400)
            self.assertNotIn(guardian, client.get("/v1/export").text)
            self.assertEqual(
                client.patch("/v1/me", json={**profile, "age": 24}).status_code, 403
            )
            self.assertEqual(
                client.get(
                    "/v1/me", headers={"origin": "https://other.example.org"}
                ).status_code,
                403,
            )
            lesson = client.post(
                "/v1/courses", json={"topic": "Newton’s third law"}
            ).json()
            self.assertEqual(lesson["case"], 1)
            self.assertEqual(client.patch("/v1/me", json=profile).status_code, 200)
            reset = dict(
                email=address, password=new, code=self.code(client, address, "reset")
            )
            self.assertEqual(
                client.post("/v1/reset-password", json=reset).status_code, 200
            )
            self.assertEqual(client.get("/v1/me").status_code, 401)
            self.assertEqual(
                client.post("/v1/reset-password", json=reset).status_code, 400
            )
            self.assertEqual(
                client.post(
                    "/v1/login", json=dict(email=address, password=original)
                ).status_code,
                401,
            )
            self.assertEqual(
                client.post(
                    "/v1/login", json=dict(email=address, password=new)
                ).status_code,
                200,
            )
        finally:
            with store.db() as c:
                c.execute("DELETE FROM learners WHERE email=%s", (address,))
            client.close()

    def test_direct_access_and_reset_lockout(self):
        client = TestClient(app, headers={"x-swadhyay": "1"})
        email = secrets.token_hex(10) + "@example.com"
        credentials = dict(email=email, password=secrets.token_urlsafe(16))
        profile = dict(
            name="R", age=26, language="en", goal="Learn", background="Teacher"
        )
        try:
            with patch.object(mail, "deliver") as sent:
                created = client.post(
                    "/v1/signup", json=dict(**credentials, profile=profile)
                )
                self.assertEqual(created.status_code, 200)
                self.assertEqual(client.get("/v1/me").status_code, 200)
                self.assertEqual(
                    client.post(
                        "/v1/signup", json=dict(**credentials, profile=profile)
                    ).status_code,
                    409,
                )
                self.assertEqual(
                    client.post(
                        "/v1/codes", json=dict(email=email, purpose="verify")
                    ).status_code,
                    422,
                )
                client.post("/v1/logout")
                self.assertEqual(
                    client.post("/v1/login", json=credentials).json(), {"ok": True}
                )
                self.assertEqual(client.get("/v1/me").status_code, 200)
                sent.assert_not_called()

            def reset(pin):
                return client.post(
                    "/v1/reset-password", json=dict(**credentials, code=pin)
                )

            pin = self.code(client, email, "reset")
            wrong = str((int(pin) + 1) % 10**8).zfill(8)
            for _ in range(5):
                self.assertEqual(reset(wrong).status_code, 400)
            self.assertEqual(reset(pin).status_code, 400)
            pin = self.code(client, email, "reset")
            with store.db() as c:
                c.execute(
                    "UPDATE mailbox_checks SET expires=now() WHERE bucket=%s",
                    (mail.bucket(email, "reset"),),
                )
            self.assertEqual(reset(pin).status_code, 400)
        finally:
            with store.db() as c:
                c.execute("DELETE FROM learners WHERE email=%s", (email,))
            client.close()

    def test_reply_style_owned_persistent_reversible_and_not_scored(self):
        clients = []
        try:
            for i in range(2):
                client = TestClient(app, headers={"x-swadhyay": "1"})
                credentials = dict(
                    email=secrets.token_hex(12) + "@example.com",
                    password=secrets.token_urlsafe(20),
                )
                profile = dict(
                    name="Tester",
                    age=23,
                    language="en",
                    goal="Study",
                    background="Student",
                )
                self.assertEqual(
                    client.post(
                        "/v1/signup", json=dict(**credentials, profile=profile)
                    ).status_code,
                    200,
                )
                clients.append((client, credentials))
            (first, login), (other, _) = clients

            def course(client):
                return client.post(
                    "/v1/courses", json=dict(topic="Newton's third law")
                ).json()

            before = course(first)
            event = dict(
                course=before["id"],
                request_id=str(uuid4()),
                revision=0,
                action="answer",
                channel="voice",
                text="Start and end each sentence with P I K A",
            )
            update = first.post("/v1/turns", json=event).json()
            self.assertTrue(update["notice"].startswith("Pika "))
            self.assertEqual(update["turns"], [])
            self.assertEqual(update["stats"], before["stats"])
            self.assertTrue(update["question"].endswith(" Pika?"))
            self.assertEqual(first.post("/v1/turns", json=event).json()["revision"], 1)
            self.assertNotIn("Pika", course(other)["question"])
            self.assertEqual(first.patch("/v1/me", json=profile).status_code, 200)
            first.post("/v1/logout")
            self.assertEqual(first.post("/v1/login", json=login).status_code, 200)
            second = course(first)
            self.assertTrue(second["opening"].startswith("Pika "))
            self.assertTrue(second["opening"].endswith(" Pika."))
            with patch.object(providers, "client", object()):
                token = first.post("/v1/courses/" + second["id"] + "/voice").json()[
                    "ticket"
                ]
                ticket = voice.redeem(token)
                spoken = voice.speech_text(ticket, voice.state(ticket)["state"], True)
                self.assertEqual(spoken, second["opening"] + " " + second["question"])
            undo = dict(
                event,
                course=second["id"],
                request_id=str(uuid4()),
                text="Stop saying Pika",
            )
            self.assertNotIn(
                "Pika", first.post("/v1/turns", json=undo).json()["question"]
            )
            # A stale write cannot restore the previous preference.
            self.assertEqual(
                first.post(
                    "/v1/turns", json=dict(event, request_id=str(uuid4()))
                ).status_code,
                409,
            )
            self.assertNotIn(
                "Pika", first.get("/v1/courses/" + before["id"]).json()["question"]
            )
        finally:
            for client, credentials in clients:
                client.request(
                    "DELETE", "/v1/me", json={"password": credentials["password"]}
                )
                client.close()

    def test_lesson_worker_edits_and_practice_restore(self):
        from app import assessment
        from uuid import UUID

        client = TestClient(app, headers={"x-swadhyay": "1"})
        self.addCleanup(client.close)
        email = secrets.token_hex(10) + "@example.com"
        password = secrets.token_urlsafe(18)
        response = client.post(
            "/v1/signup",
            json=dict(
                email=email,
                password=password,
                profile=dict(
                    name="T", age=25, language="en", goal="Study", background="Engineer"
                ),
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.addCleanup(client.request, "DELETE", "/v1/me", json={"password": password})
        reply = dict(
            intent="background", focus="force", reply="What do you know about forces?"
        )
        with (
            patch.object(providers, "client", object()),
            patch.object(providers, "chat_json", return_value=reply),
        ):
            lesson = client.post(
                "/v1/courses", json={"topic": "Newton's third law"}
            ).json()
            path = "/v1/courses/" + lesson["id"]

            def send(action, **extra):
                payload = dict(
                    course=lesson["id"],
                    revision=lesson["revision"],
                    request_id=str(uuid4()),
                    action=action,
                    **extra,
                )
                response = client.post("/v1/turns", json=payload)
                self.assertEqual(response.status_code, 200, response.text[:160])
                lesson.update(response.json())
                self.assertEqual(
                    client.post("/v1/turns", json=payload).json()["revision"],
                    lesson["revision"],
                )

            def lease():
                # Scope the lease to this synthetic lesson even on a shared test DB.
                with store.db() as conn:
                    return conn.execute(
                        "UPDATE courses SET assessment_lease=now()+interval '50 seconds' WHERE id=%s RETURNING id,state,assessment_lease",
                        (UUID(lesson["id"]),),
                    ).fetchone()

            send("answer", text="I have studied mechanics.", channel="voice")
            reply.update(intent="answer", reply="How do the forces compare?")
            send("answer", text="The truck pushes harder.")
            stale = lease()
            old = lesson["turns"][-1]["id"]
            send("correct", text="Equal and opposite.")
            assessment.complete(stale, old, ("wrong", 0.98, "prism"))
            state = client.get(path).json()
            self.assertIsNone(state["stats"]["force"]["level"])
            self.assertEqual(state["pending_count"], 1)
            job = lease()
            active = lesson["turns"][-1]["id"]
            send("review")
            assessment.complete(job, active, ("correct", 0.98, "prism"))
            send("finish_review")
            self.assertEqual(lesson["pending_count"], 0)
            self.assertEqual(lesson["stats"]["force"]["level"], 3)
            self.assertEqual(lesson["placement"][0]["result"], "correct")
            self.assertEqual(lesson["skill"], "objects")
            self.assertNotIn(
                "question",
                client.get("/v1/me").json()["courses"][0]["stats"]["force"]["proof"],
            )
            self.assertEqual(client.get(path).json()["revision"], lesson["revision"])
