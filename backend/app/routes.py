import logging
import os
import secrets
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from . import (
    agentops,
    curriculum,
    harness,
    mail,
    materials,
    providers,
    reminders,
    store,
    tutor,
)
from .languages import Language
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
    language: Language
    level: Literal["starter", "regular", "advanced"] = "regular"
    interests: str = Field(default="", max_length=120)
    supervised: bool = False
    review_reminders: bool = Field(False, strict=True)
    time_zone: str = Field("UTC", max_length=80)

    @field_validator("time_zone")
    @classmethod
    def valid_zone(cls, zone):
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Unknown time zone") from None
        return zone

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
    material_id: UUID | None = None
    first_page: int | None = Field(default=None, ge=1)
    last_page: int | None = Field(default=None, ge=1)
    language: Language | None = None
    topic: str = Field(default="", max_length=500)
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
        reminder = reminders.current(c, user)
        courses = c.execute(
            """SELECT id,modified,state->>'title' title, state->'stats' stats,
            state->'material' material, state->>'mode' AS mode, state->'ended' ended, state->'placing' placing
            FROM courses WHERE owner=%s ORDER BY modified DESC""",
            (user["id"],),
        ).fetchall()
    for course in courses:
        course["metrics"] = harness.metrics(course["stats"])
        course["stats"] = harness.public_stats(course["stats"])
    return {
        "profile": {**user["profile"], "email": user["email"]},
        "courses": courses,
        "reminder": reminder,
        "ai": bool(providers.client),
    }


@router.get("/me/reminder")
def review_notice(user: User):
    with db() as c:
        return reminders.current(c, user)


@router.patch("/me")
def settings(data: Profile, user: User):
    profile = data.safe(user["profile"]["band"])
    for key in ("review_reminders", "time_zone"):
        if key not in data.model_fields_set and key in user["profile"]:
            profile[key] = user["profile"][key]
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
    return {
        "profile": user["profile"],
        "courses": data,
        "materials": materials.library(user, export=True),
    }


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


@router.post("/materials", status_code=202)
async def upload_material(request: Request, user: User):
    return await materials.upload(request, user)


@router.get("/materials")
def library(user: User):
    return {"materials": materials.library(user)}


@router.get("/materials/{mid}")
def material(mid: UUID, user: User):
    return materials.get(user, mid)


@router.get("/materials/{mid}/pages/{number}")
def material_page(mid: UUID, number: int, user: User):
    row = materials.get(user, mid, pages=True)
    if row["status"] != "ready":
        raise HTTPException(409, "Material is not ready.")
    if not 1 <= number <= row["page_count"]:
        raise HTTPException(404, "Page not found.")
    return row["pages"][number - 1]


class DeleteMaterial(BaseModel):
    delete_lessons: bool = False


@router.delete("/materials/{mid}")
def delete_material(mid: UUID, user: User, data: DeleteMaterial | None = None):
    return materials.remove(user, mid, data and data.delete_lessons)


@router.post("/courses")
async def create(data: Topic, user: User):
    store.limit("plans:" + str(user["id"]), 8)
    topic = data.topic.strip()
    if not data.material_id and (
        len(topic) < 2 or data.first_page is not None or data.last_page is not None
    ):
        raise HTTPException(422, "Choose a material or enter a topic.")
    ref = None
    pages = None
    if data.material_id:
        ref, pages = materials.selection(
            user, data.material_id, data.first_page, data.last_page
        )
        topic = topic or "Help me understand the main ideas of these selected pages."
    profile = {
        **user["profile"],
        "language": data.language or user["profile"]["language"],
    }
    if pages:
        profile["_pages"] = pages
    try:
        plan = await curriculum.plan(
            topic,
            profile,
            profile["language"],
            data.mode == "quick",
            pages=pages,
        )
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Learning map unavailable (%s)", type(exc).__name__
        )
        raise HTTPException(
            503,
            "Could not build a lesson from this material. Try a smaller page range."
            if pages
            else "Could not build a course. Try another topic or the built-in physics lesson.",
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
    if ref:
        state.update(
            material=ref,
            topic=topic,
            skill_sources=plan["skill_sources"],
            citations=[plan["skill_sources"][state["skill"]]],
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
        if providers.client:
            state["placing"] = False
    with db() as c:
        if (
            ref
            and not c.execute(
                "SELECT id FROM materials WHERE owner=%s AND id=%s FOR KEY SHARE",
                (user["id"], data.material_id),
            ).fetchone()
        ):
            raise HTTPException(404, "Material was removed.")
        row = c.execute(
            """INSERT INTO courses(owner,state,material_id)
            SELECT owner,%s,%s FROM login_sessions WHERE token=%s AND expires>now() RETURNING id,revision,recent,state""",
            (Jsonb(state), data.material_id, user["token"]),
        ).fetchone()
    if not row:
        raise HTTPException(401)
    return public(row, user)


@router.get("/courses/{course}")
def lesson(course: UUID, user: User):
    return public(store.get_course(user, course), user)


@router.get("/courses/{course}/teaching")
def teaching_history(course: UUID, user: User, skill: harness.Skill | None = None):
    with db() as c:
        if not c.execute(
            "SELECT 1 FROM courses WHERE id=%s AND owner=%s", (course, user["id"])
        ).fetchone():
            raise HTTPException(404, "Lesson not found")
        return c.execute(
            """SELECT id,skill,created,status,prior,reason,report,evidence,attempt,
                CASE WHEN status='retrying' THEN lease_until END AS retry_at,
                recipe-'test_case' AS tactic,calls,errors,tokens,latency_ms
            FROM teaching_versions WHERE course=%s AND (%s::text IS NULL OR skill=%s)
                ORDER BY id DESC LIMIT 50""",
            (course, skill, skill),
        ).fetchall()


@router.post("/courses/{course}/teaching/{version}/rollback")
def revert_tactic(course: UUID, version: int, user: User):
    with db() as c:
        if not c.execute(
            """SELECT 1 FROM courses c JOIN teaching_versions v ON c.id=v.course
            WHERE c.id=%s AND c.owner=%s AND v.id=%s FOR UPDATE OF c""",
            (course, user["id"], version),
        ).fetchone():
            raise HTTPException(404, "Teaching version not found")
        if not agentops.rollback(c, version, "reverted by learner"):
            raise HTTPException(409, "Teaching version is no longer active")
    return {"ok": True}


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
    profile = {**user["profile"], "_course": row["id"]}
    if ref := row["state"].get("material"):
        if not providers.client and event.action not in {
            "end",
            "clear_preferences",
            "dismiss_idea",
            "forget",
            "finish_review",
        }:
            raise HTTPException(503, "Studying materials requires the tutor service.")
        _, pages = materials.selection(
            user, ref["id"], ref["first_page"], ref["last_page"]
        )
        profile = {**profile, "_pages": pages}
    try:
        state = await harness.step(
            row["state"],
            event,
            profile=profile,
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
