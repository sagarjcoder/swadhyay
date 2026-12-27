"""Durable, opt-in in-app reminders. Scanning never invokes a model."""

import asyncio
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg

from . import store

log = logging.getLogger(__name__)
BATCH_SIZE = 64


def allowed(profile, now):
    if profile.get("review_reminders") is not True:
        return False
    try:
        zone = ZoneInfo(profile["time_zone"])
    except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError, OSError):
        # Missing or invalid local time is never permission to send.
        return False
    return 8 <= now.astimezone(zone).hour < 21


def _notify(c, owner, now):
    # The latest notice enforces the rolling account limit, even if its course
    # was deleted. Per-skill deadlines stop the oldest overdue item starving
    # every subsequent review (or two items alternating indefinitely).
    return c.execute(
        """
        WITH candidates AS (
            SELECT c.id,entry.skill,
                CASE WHEN pg_input_is_valid(entry.stat->>'due','timestamptz')
                    THEN (entry.stat->>'due')::timestamptz END AS due
            FROM courses c
            CROSS JOIN LATERAL jsonb_each(CASE
                WHEN jsonb_typeof(c.state->'stats')='object' THEN c.state->'stats'
                ELSE '{}'::jsonb END) AS entry(skill,stat)
            WHERE c.owner=%s AND c.state->>'simulated'='false'
        ),
        sent AS (
            INSERT INTO review_notices(owner,course,skill,due,sent)
            SELECT %s,d.id,d.skill,d.due,%s FROM candidates d
            LEFT JOIN reminded_skills r ON (r.course,r.skill)=(d.id,d.skill)
            WHERE d.due<=%s AND isfinite(d.due) AND r.due IS DISTINCT FROM d.due
            ORDER BY d.due,d.id,d.skill LIMIT 1
            ON CONFLICT(owner) DO UPDATE SET course=excluded.course,
                skill=excluded.skill,due=excluded.due,sent=excluded.sent
            WHERE review_notices.sent <= excluded.sent - interval '24 hours'
            RETURNING course,skill,due
        )
        INSERT INTO reminded_skills(course,skill,due)
        SELECT course,skill,due FROM sent
        ON CONFLICT(course,skill) DO UPDATE SET due=excluded.due
        """,
        (owner, owner, now, now),
    ).rowcount


def schedule(now=None):
    now = now or datetime.now(timezone.utc)
    after = None
    count = 0
    while True:
        with store.db() as c:
            # Commit between batches so account edits need not wait on a full sweep.
            owners = c.execute(
                """SELECT l.id,l.profile FROM learners l
                WHERE l.profile->'review_reminders'='true'::jsonb
                  AND (%s::uuid IS NULL OR l.id>%s)
                  AND NOT EXISTS (
                      SELECT 1 FROM review_notices n
                      WHERE n.owner=l.id AND n.sent>%s - interval '24 hours')
                ORDER BY l.id LIMIT %s FOR UPDATE OF l SKIP LOCKED""",
                (after, after, now, BATCH_SIZE),
            ).fetchall()
            for user in owners:
                if allowed(user["profile"], now):
                    try:
                        with c.transaction():
                            count += _notify(c, user["id"], now)
                    except (psycopg.DataError, psycopg.IntegrityError) as exc:
                        log.warning("Skipping invalid review (%s)", type(exc).__name__)
        if len(owners) < BATCH_SIZE:
            return count
        after = owners[-1]["id"]


def current(c, user, now=None):
    now = now or datetime.now(timezone.utc)
    if not allowed(user["profile"], now):
        return None
    # Recheck consent and time zone in case a settings update won the race
    # after authentication. Never return the rest of the account profile.
    notice = c.execute(
        """
        SELECT r.course,r.skill,r.sent,l.profile FROM review_notices r
        JOIN courses c ON c.id=r.course AND r.owner=c.owner
        JOIN learners l ON l.id=r.owner
        WHERE r.owner=%s AND r.sent<=%s AND r.sent>%s-interval '24 hours'
            AND c.state->>'simulated'='false'
            AND CASE WHEN pg_input_is_valid(c.state->'stats'->r.skill->>'due','timestamptz')
                THEN (c.state->'stats'->r.skill->>'due')::timestamptz END=r.due
    """,
        (user["id"], now, now),
    ).fetchone()
    if notice and allowed(notice.pop("profile"), now):
        return notice
    return None


async def worker():
    while True:
        try:
            await asyncio.to_thread(schedule)
        except Exception as exc:
            log.warning("Review scheduler failed (%s)", type(exc).__name__)
        await asyncio.sleep(60)
