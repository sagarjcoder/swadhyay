"""Integration checks with generated accounts and no provider calls."""

import os
import secrets
from unittest import TestCase, skipUnless
from uuid import uuid4
from unittest.mock import patch
from app import store, providers, voice

from app.main import app
from fastapi.testclient import TestClient


@skipUnless(os.getenv("PGHOST"), "Needs a local Compose database")
class AccountTest(TestCase):
    def setUp(self):
        offline = patch.object(providers, "client", None)
        offline.start()
        self.addCleanup(offline.stop)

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

    def test_signup_login_and_age_changes(self):
        client = TestClient(app, headers={"x-swadhyay": "1"})
        credentials = dict(
            email=secrets.token_hex(10) + "@example.com",
            password=secrets.token_urlsafe(18),
        )
        profile = dict(name="Sam", language="hi", goal="Science", background="School")
        data = dict(**credentials, profile={**profile, "age": 10})
        try:
            self.assertEqual(client.post("/v1/signup", json=data).status_code, 200)
            self.assertEqual(client.post("/v1/signup", json=data).status_code, 409)
            self.assertEqual(
                client.get("/v1/me", headers={"origin": "https://other.example.org"}).status_code,
                403,
            )
            self.assertEqual(client.post("/v1/logout").status_code, 200)
            self.assertEqual(client.get("/v1/me").status_code, 401)
            wrong = {**credentials, "password": secrets.token_urlsafe(18)}
            self.assertEqual(client.post("/v1/login", json=wrong).status_code, 401)
            self.assertEqual(client.post("/v1/login", json=credentials).json(), {"ok": True})
            stored = client.get("/v1/me").json()["profile"]
            self.assertEqual(stored["band"], "under 13")
            self.assertNotIn("age", stored)
            self.assertNotIn("supervised", stored)
            lesson = client.post(
                "/v1/courses", json={"topic": "Newton’s third law"}
            ).json()
            self.assertEqual(lesson["case"], 1)
            for age, band in [(15, "13–17"), (24, "18+"), (None, "18+"), (10, "under 13")]:
                response = client.patch("/v1/me", json={**profile, "age": age})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(client.get("/v1/me").json()["profile"]["band"], band)
        finally:
            with store.db() as c:
                c.execute("DELETE FROM learners WHERE email=%s", (credentials["email"],))
            client.close()

    def test_removed_account_endpoints(self):
        client = TestClient(app, headers={"x-swadhyay": "1"})
        self.addCleanup(client.close)
        for endpoint in ("/v1/codes", "/v1/reset-password"):
            self.assertEqual(client.post(endpoint, json={}).status_code, 404)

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
