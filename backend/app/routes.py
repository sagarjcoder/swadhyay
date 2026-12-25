import logging
import os
import secrets
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from . import curriculum, harness, providers, store, mail, tutor
from .store import Jsonb, db

router = APIRouter(prefix="/v1")
passwords = PasswordHasher()
dummy = passwords.hash(secrets.token_hex(16))
COOKIE = "swadhyay_session"


class Credentials(mail.Proof):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class PasswordReset(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    code: str = Field(pattern=r"^[0-9]{8}$")


class Profile(mail.Proof):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=50)
    age: int | None = Field(None, ge=1, le=120)
    background: str = Field(max_length=100)
    goal: str = Field(min_length=1, max_length=150)
    language: Literal["en", "hi", "mix"]
    level: Literal["starter", "regular", "advanced"] = "regular"
    interests: str = Field(default="", max_length=120)
    supervised: bool = False

    def safe(self, previous=None):
        if self.age is None and not previous:
            raise HTTPException(422, "Age required")
        age = self.age
        band = (
            previous
            if age is None
            else ("under 13" if age < 13 else "13–17" if age < 18 else "18+")
        )
        if band != "18+" and not self.supervised:
            raise HTTPException(422, "A parent or guardian must supervise this account")
        return dict(
            **self.model_dump(exclude={"age", "guardian_email", "guardian_code"}),
            band=band,
        )


class Signup(Credentials):
    profile: Profile


class Topic(BaseModel):
    language: Literal["en", "hi", "mix"] | None = None
    topic: str = Field(min_length=2, max_length=500)
    mode: Literal["guide", "student", "quick"] = "guide"


class Password(BaseModel):
    password: str = Field(min_length=10, max_length=128)


def current(request: Request):
    user = store.load_user(request.cookies.get(COOKIE, ""))
    if user["profile"]["band"] != "18+" and not user["guardian_digest"]:
        raise HTTPException(401, "Guardian approval required")
    return user


User = Annotated[dict, Depends(current)]


def session_response(response, token):
    response.set_cookie(
        COOKIE,
        token,
        max_age=2592000,
        httponly=True,
        samesite="lax",
        secure=os.getenv("SECURE_COOKIE") == "true",
    )
    return {"ok": True}


def check_password(encoded, password):
    try:
        passwords.verify(encoded, password)
    except VerificationError:
        raise HTTPException(401, "Incorrect email or password") from None


class Challenge(BaseModel):
    email: EmailStr
    purpose: Literal["reset", "guardian"]
    guardian_email: EmailStr | None = None


@router.post("/codes")
def codes(request: Challenge):
    email = request.email.lower()
    store.limit("mail/global", 50)
    if request.purpose == "guardian":
        if not request.guardian_email or request.guardian_email.lower() == email:
            raise HTTPException(422, "A separate guardian email is required")
        mail.issue(email, "guardian", request.guardian_email)
    else:
        store.limit("request-reset:" + email, 5, 600)
        with db() as c:
            found = c.execute(
                "SELECT 1 FROM learners WHERE email=%s",
                (email,),
            ).fetchone()
        if found:
            mail.issue(email, "reset")
    return {"ok": True, "local_inbox": mail.local_inbox()}


@router.post("/reset-password")
def reset_password(data: PasswordReset):
    email = data.email.lower()
    mail.consume(email, "reset", data.code)
    with db() as c:
        row = c.execute(
            """UPDATE learners SET password_hash=%s WHERE email=%s
               RETURNING id""",
            (passwords.hash(data.password), email),
        ).fetchone()
        if not row:
            raise HTTPException(400, "Invalid or expired code")
        c.execute("DELETE FROM login_sessions WHERE owner=%s", (row["id"],))
    return {"ok": True}


@router.post("/signup")
def signup(data: Signup, response: Response):
    store.limit("signup", 20)
    profile = data.profile.safe()
    guardian = mail.approval(data.email, data) if profile["band"] != "18+" else None
    try:
        with db() as c:
            row = c.execute(
                """INSERT INTO learners(email,password_hash,profile,guardian_digest)
                VALUES (%s,%s,%s,%s) RETURNING id""",
                (
                    data.email.lower(),
                    passwords.hash(data.password),
                    Jsonb(profile),
                    guardian,
                ),
            ).fetchone()
            token = store.login(c, row["id"])
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Account already exists") from None
    return session_response(response, token)


@router.post("/login")
def login(data: Credentials, response: Response):
    store.limit("login:" + data.email.lower(), 10, 300)
    with db() as c:
        row = c.execute(
            "SELECT * FROM learners WHERE email=%s", (data.email.lower(),)
        ).fetchone()
        check_password(row["password_hash"] if row else dummy, data.password)
        if not row:
            raise HTTPException(401)
        needs_guardian = row["profile"]["band"] != "18+" and not row["guardian_digest"]
        if needs_guardian:
            if not data.guardian_code:
                return {"guardian": True}
            guardian = mail.approval(data.email, data)
            c.execute(
                "UPDATE learners SET guardian_digest=%s WHERE id=%s",
                (guardian, row["id"]),
            )
        token = store.login(c, row["id"])
    return session_response(response, token)


@router.post("/logout")
def logout(user: User, response: Response):
    with db() as c:
        c.execute("DELETE FROM login_sessions WHERE token=%s", (user["token"],))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def home(user: User):
    with db() as c:
        courses = c.execute(
            """SELECT id,modified,state->>'title' title, state->'stats' stats,
            state->>'mode' AS mode, state->'ended' ended, state->'placing' placing
            FROM courses WHERE owner=%s ORDER BY modified DESC""",
            (user["id"],),
        ).fetchall()
    for course in courses:
        course["metrics"] = harness.metrics(course["stats"])
    return {
        "profile": {**user["profile"], "email": user["email"]},
        "courses": courses,
        "ai": bool(providers.client),
    }


@router.patch("/me")
def settings(data: Profile, user: User):
    profile = data.safe(user["profile"]["band"])
    guardian = user["guardian_digest"]
    if profile["band"] != user["profile"]["band"]:
        if guardian and (
            not data.guardian_email
            or store.digest(data.guardian_email.lower()) != guardian
        ):
            raise HTTPException(403, "Original guardian approval required")
        guardian = mail.approval(user["email"], data)
        if profile["band"] == "18+":
            guardian = None
    with db() as c:
        c.execute(
            "UPDATE learners SET profile=%s::jsonb || jsonb_build_object('reply_style',coalesce(profile->'reply_style','{}'::jsonb),'learning_preferences',coalesce(profile->'learning_preferences','[]'::jsonb)),guardian_digest=%s WHERE id=%s",
            (Jsonb(profile), guardian, user["id"]),
        )
        c.execute(
            """UPDATE courses SET revision=revision+1,
            state=(CASE WHEN state ? 'paused' THEN (state->'paused') || jsonb_build_object(
                   'cards',state->'translations'->(state->'paused'->>'language'),'translations',state->'translations')
                    ELSE state END - 'undo') || %s::jsonb WHERE owner=%s""",
            (
                Jsonb(
                    {
                        k: profile[k]
                        for k in ("band", "background", "goal", "level", "interests")
                    }
                ),
                user["id"],
            ),
        )
    return {"ok": True}


@router.get("/export")
def export(user: User):
    with db() as c:
        data = c.execute(
            "SELECT id, state, modified FROM courses WHERE owner=%s", (user["id"],)
        ).fetchall()
    return {"profile": user["profile"], "courses": data}


@router.delete("/me")
def remove(data: Password, user: User, response: Response):
    with db() as c:
        saved = c.execute(
            "SELECT password_hash FROM learners WHERE id=%s", (user["id"],)
        ).fetchone()
        check_password(saved["password_hash"], data.password)
        c.execute(
            "DELETE FROM mailbox_checks WHERE bucket=%s",
            (mail.bucket(user["email"], "reset"),),
        )
        c.execute("DELETE FROM learners WHERE id=%s", (user["id"],))
    response.delete_cookie(COOKIE)
    return {"ok": True}


def public(row, user):
    return dict(
        id=row["id"],
        revision=row["revision"],
        preferences=user["profile"].get("learning_preferences", []),
        decoration=user["profile"].get("reply_style", {}),
        **harness.view(row["state"], user["profile"].get("reply_style")),
    )


@router.post("/courses")
async def create(data: Topic, user: User):
    store.limit("plans:" + str(user["id"]), 8)
    topic = data.topic.strip()
    if len(topic) < 2:
        raise HTTPException(422)
    profile = {
        **user["profile"],
        "language": data.language or user["profile"]["language"],
    }
    try:
        plan = await curriculum.plan(
            topic, profile, profile["language"], data.mode == "quick"
        )
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Learning map unavailable (%s)", type(exc).__name__
        )
        raise HTTPException(
            503,
            "Could not build a course. Try another topic or the built-in physics lesson.",
        ) from None
    if plan["kind"] == "generated" and not await providers.suitable_for_learner(
        profile["band"], plan
    ):
        raise HTTPException(
            422, "Unable to confirm this lesson is suitable for supervised study"
        )
    state = harness.fresh(
        plan,
        profile,
        "student" if data.mode == "student" else "guide",
        introduction=data.mode == "guide",
    )
    if providers.client and data.mode != "quick":
        try:
            await tutor.begin(state, profile, topic)
        except tutor.TutorUnavailable:
            # The validated curriculum supplies a safe introduction if the model is busy.
            state["topic"] = topic
    if data.mode == "quick":
        state["quick"] = harness.tr(
            state["language"], state["cards"][state["skill"]]["answer"]
        )
        state["support"] = "reveal"
    with db() as c:
        row = c.execute(
            """INSERT INTO courses(owner,state)
            SELECT owner,%s FROM login_sessions WHERE token=%s AND expires>now() RETURNING id,revision,recent,state""",
            (Jsonb(state), user["token"]),
        ).fetchone()
    if not row:
        raise HTTPException(401)
    return public(row, user)


@router.get("/courses/{course}")
def lesson(course: UUID, user: User):
    return public(store.get_course(user, course), user)


@router.delete("/courses/{course}")
def delete_course(course: UUID, user: User):
    with db() as c:
        c.execute("DELETE FROM courses WHERE owner=%s AND id=%s", (user["id"], course))
    return {"ok": True}


@router.post("/turns")
async def turn(event: harness.Event, user: User):
    row = store.get_course(user, event.course)
    if event.request_id in row["recent"]:
        return public(row, user)
    if event.revision != row["revision"]:
        raise HTTPException(409, "Lesson changed")
    store.limit("turn:" + str(user["id"]), 45)
    try:
        state = await harness.step(
            row["state"],
            event,
            profile=user["profile"],
            style=user["profile"].get("reply_style"),
        )
    except tutor.TutorUnavailable:
        raise HTTPException(503, "The tutor could not respond. Please retry.") from None
    except ValueError:
        raise HTTPException(422, "Unable to apply this change") from None
    except TimeoutError:
        raise HTTPException(503, "Translation unavailable") from None
    return public(store.commit(user, event, state), user)


@router.post("/courses/{course}/voice")
def grant(course: UUID, user: User):
    if store.get_course(user, course)["state"]["ended"]:
        raise HTTPException(409, "Resume the lesson first")
    return voice_ticket(user, course)


@router.post("/voice")
def introduction(user: User):
    return voice_ticket(user, None)


def voice_ticket(user, course):
    if not providers.client:
        raise HTTPException(503, "Voice is unavailable")
    store.limit("voice:" + str(user["id"]), 10)
    ticket = secrets.token_urlsafe(32)
    with db() as c:
        c.execute("DELETE FROM voice_tickets WHERE expires <= now()")
        c.execute(
            "INSERT INTO voice_tickets(ticket,token,course) VALUES (%s,%s,%s)",
            (store.digest(ticket), user["token"], course),
        )
    return {"ticket": ticket}
