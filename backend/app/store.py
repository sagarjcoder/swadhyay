"""Postgres is shared by the API and voice worker. Every lesson is owner-scoped."""

import hashlib
import secrets
from contextlib import contextmanager

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA = """
CREATE TABLE IF NOT EXISTS learners (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL UNIQUE, password_hash text NOT NULL,
    profile jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE learners ADD COLUMN IF NOT EXISTS guardian_digest text;
CREATE TABLE IF NOT EXISTS mailbox_checks (
    bucket text PRIMARY KEY,proof text NOT NULL, attempts int NOT NULL DEFAULT 0,
    expires timestamptz NOT NULL DEFAULT now()+interval '10 minutes'
);
CREATE TABLE IF NOT EXISTS login_sessions (
    token text PRIMARY KEY, owner uuid NOT NULL REFERENCES learners ON DELETE CASCADE,
    expires timestamptz NOT NULL DEFAULT now() + interval '30 days'
);
CREATE TABLE IF NOT EXISTS courses (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner uuid NOT NULL REFERENCES learners ON DELETE CASCADE,
    state jsonb NOT NULL, revision integer NOT NULL DEFAULT 0, modified timestamptz DEFAULT now(),
    recent uuid[] NOT NULL DEFAULT '{}'
);
ALTER TABLE courses ADD COLUMN IF NOT EXISTS assessment_lease timestamptz NOT NULL DEFAULT 'epoch';
ALTER TABLE courses ADD COLUMN IF NOT EXISTS assessment_turn text;
ALTER TABLE courses ADD COLUMN IF NOT EXISTS assessment_attempts integer NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS pending_assessments ON courses(modified)
    WHERE state @? '$.turns[*] ? (@.assessment == "pending")';
CREATE INDEX IF NOT EXISTS courses_owner ON courses(owner,modified DESC);
CREATE TABLE IF NOT EXISTS materials (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner uuid NOT NULL REFERENCES learners ON DELETE CASCADE,
    name text NOT NULL, mime text NOT NULL, size_bytes integer NOT NULL,
    source_language text NOT NULL, content_type text NOT NULL, fingerprint text NOT NULL,
    status text NOT NULL DEFAULT 'queued', error text, raw bytea, job_id text, pages jsonb,
    page_count integer, blank_pages integer[] NOT NULL DEFAULT '{}',
    created timestamptz NOT NULL DEFAULT now(), lease timestamptz NOT NULL DEFAULT now(),
    failures integer NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS materials_owner ON materials(owner,created DESC);
CREATE INDEX IF NOT EXISTS materials_queue ON materials(lease) WHERE status IN ('queued','processing');
ALTER TABLE courses ADD COLUMN IF NOT EXISTS material_id uuid REFERENCES materials(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS courses_material ON courses(material_id);
CREATE TABLE IF NOT EXISTS voice_tickets (
    ticket text PRIMARY KEY, token text NOT NULL REFERENCES login_sessions ON DELETE CASCADE,
    course uuid REFERENCES courses ON DELETE CASCADE,
    expires timestamptz NOT NULL DEFAULT now() + interval '30 seconds'
);
-- A live call can start before the learner has named a topic.
ALTER TABLE voice_tickets ALTER COLUMN course DROP NOT NULL;
CREATE TABLE IF NOT EXISTS review_notices (
    owner uuid PRIMARY KEY REFERENCES learners ON DELETE CASCADE,
    course uuid REFERENCES courses ON DELETE SET NULL, skill text NOT NULL,
    due timestamptz NOT NULL, sent timestamptz NOT NULL
);
-- One remembered deadline per skill, independent of the current Home notice.
CREATE TABLE IF NOT EXISTS reminded_skills (
    course uuid REFERENCES courses ON DELETE CASCADE,
    skill text NOT NULL, due timestamptz NOT NULL,
    PRIMARY KEY(course,skill)
);
-- Preserve pre-upgrade notification history without overwriting newer deadlines.
INSERT INTO reminded_skills(course,skill,due)
    SELECT course,skill,due FROM review_notices WHERE course IS NOT NULL
    ON CONFLICT(course,skill) DO NOTHING;
CREATE TABLE IF NOT EXISTS teaching_versions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    course uuid NOT NULL REFERENCES courses ON DELETE CASCADE, skill text NOT NULL,
    created timestamptz NOT NULL DEFAULT now(), prior bigint, evidence jsonb NOT NULL,
    recipe jsonb, report jsonb, status text NOT NULL DEFAULT 'testing',
    calls int NOT NULL DEFAULT 0, errors int NOT NULL DEFAULT 0, tokens bigint NOT NULL DEFAULT 0,
    latency_ms bigint NOT NULL DEFAULT 0, strikes int NOT NULL DEFAULT 0, reason text
);
ALTER TABLE teaching_versions ADD COLUMN IF NOT EXISTS attempt integer NOT NULL DEFAULT 1;
ALTER TABLE teaching_versions ADD COLUMN IF NOT EXISTS lease_until timestamptz;
CREATE INDEX IF NOT EXISTS teaching_recovery ON teaching_versions(lease_until)
    WHERE status IN ('testing','retrying');
CREATE UNIQUE INDEX IF NOT EXISTS active_tactic ON teaching_versions(course,skill)
    WHERE status='active';
CREATE INDEX IF NOT EXISTS teaching_history ON teaching_versions(course,created DESC);
CREATE TABLE IF NOT EXISTS teaching_jobs (
    course uuid REFERENCES courses ON DELETE CASCADE,
    skill text NOT NULL, scheduled timestamptz NOT NULL,
    PRIMARY KEY(course,skill)
);
CREATE INDEX IF NOT EXISTS teaching_due ON teaching_jobs(scheduled);
CREATE TABLE IF NOT EXISTS limits (
    bucket text PRIMARY KEY, count int NOT NULL, expires timestamptz NOT NULL
);
"""


@contextmanager
def db():
    with psycopg.connect(connect_timeout=4, row_factory=dict_row) as connection:
        yield connection


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def limit(bucket, maximum, seconds=60):
    with db() as c:
        c.execute("DELETE FROM limits WHERE expires <= now()")
        r = c.execute(
            """INSERT INTO limits VALUES(%s,1,now()+%s * interval '1 second')
            ON CONFLICT(bucket) DO UPDATE SET count=limits.count+1 RETURNING count""",
            (digest(bucket), seconds),
        ).fetchone()
    if r["count"] > maximum:
        raise HTTPException(
            429,
            "Please wait before trying again",
            headers={"Retry-After": str(seconds)},
        )


def load_user(token):
    with db() as c:
        row = c.execute(
            """SELECT l.id,l.email,l.profile,l.guardian_digest,s.token FROM login_sessions s
            JOIN learners l ON s.owner=l.id WHERE token=%s AND expires>now()""",
            (digest(token),),
        ).fetchone()
    if not row:
        raise HTTPException(401, "Sign in again")
    return row


def login(c, user_id):
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM login_sessions WHERE expires <= now()")
    c.execute(
        "INSERT INTO login_sessions(token,owner) VALUES (%s,%s)",
        (digest(token), user_id),
    )
    return token


def get_course(user, course):
    with db() as c:
        row = c.execute(
            "SELECT id,revision,recent,state FROM courses WHERE id=%s AND owner=%s",
            (course, user["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Lesson not found")
    return row


def commit(user, event, state):
    from . import assessment

    patch = {}
    for key, field in (
        ("style_change", "reply_style"),
        ("preferences_change", "learning_preferences"),
    ):
        if key in state:
            patch[field] = state.pop(key)
    with db() as c:
        current = c.execute(
            "SELECT state FROM courses WHERE id=%s AND owner=%s AND revision=%s FOR UPDATE",
            (event.course, user["id"], event.revision),
        ).fetchone()
        if current:
            assessment.merge(state, current["state"])
        row = c.execute(
            """UPDATE courses SET state=%s, revision=revision+1, modified=now(),
            recent=array_prepend(%s, recent[1:31])
            WHERE id=%s AND owner=%s AND revision=%s
            AND EXISTS (SELECT 1 FROM login_sessions WHERE token=%s AND owner=%s AND expires>now())
            RETURNING id,revision,recent,state""",
            (
                Jsonb(state),
                event.request_id,
                event.course,
                user["id"],
                event.revision,
                user["token"],
                user["id"],
            ),
        ).fetchone()
        # A correction can replace the first pending answer. Keep a lease on
        # an earlier answer if only the tail of the queue changed.
        if row and (
            event.action == "reset"
            or (
                event.action == "correct"
                and assessment.first_pending(current["state"])
                != assessment.first_pending(state)
            )
        ):
            c.execute(
                """UPDATE courses SET assessment_lease='epoch',
                assessment_turn=NULL, assessment_attempts=0 WHERE id=%s""",
                (event.course,),
            )
        if row and event.action == "reset":
            # Keep the account's 24-hour limit, but prevent startup from
            # importing a retired deadline after the lesson is reset.
            c.execute(
                "UPDATE review_notices SET course=NULL WHERE owner=%s AND course=%s",
                (user["id"], event.course),
            )
            c.execute("DELETE FROM reminded_skills WHERE course=%s", (event.course,))
            c.execute("DELETE FROM teaching_jobs WHERE course=%s", (event.course,))
            c.execute("DELETE FROM teaching_versions WHERE course=%s", (event.course,))
        # Only the winning revision changes account preferences. A retry or a
        # conflict must never reapply an old preference from another course.
        if row and patch:
            c.execute(
                "UPDATE learners SET profile=profile || %s::jsonb WHERE id=%s",
                (Jsonb(patch), user["id"]),
            )
            user["profile"].update(patch)
    if not row:
        row = get_course(user, event.course)
        if event.request_id not in row["recent"]:
            raise HTTPException(409, "Lesson changed. Reload and try again.")
    return row
