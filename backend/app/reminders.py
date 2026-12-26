"""Durable opt-in reminders. No outbound email, unattended lessons or model calls."""

import asyncio
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import store

log = logging.getLogger(__name__)


def allowed(profile, now):
    if not profile.get("review_reminders"):
        return False
    local = now.astimezone(ZoneInfo(profile["time_zone"]))
    return 8 <= local.hour < 21


def schedule(now=None):
    now = now or datetime.now(timezone.utc)
    with store.db() as c:
        # Take a fresh consent snapshot. An opt-out always hides existing notices.
        owners = c.execute("""SELECT id,profile FROM learners
            WHERE profile->>'review_reminders'='true' FOR UPDATE SKIP LOCKED""").fetchall()
        for user in owners:
            profile = user["profile"]
            if not allowed(profile, now):
                continue
            c.execute(
                """
              INSERT INTO review_notices(owner,course,skill,due,sent)
              SELECT owner,id,skill,(stat->>'due')::timestamptz,%s FROM courses
              CROSS JOIN LATERAL jsonb_each(state->'stats') AS entry(skill,stat)
              WHERE owner=%s AND state->>'simulated'='false'
                AND (stat->>'due')::timestamptz <= %s
              ORDER BY (stat->>'due')::timestamptz,id,skill LIMIT 1
              ON CONFLICT(owner) DO UPDATE SET course=excluded.course,
                skill=excluded.skill,due=excluded.due,sent=excluded.sent
              WHERE review_notices.sent <= excluded.sent - interval '24 hours'
                AND (review_notices.course,review_notices.skill,review_notices.due)
                 IS DISTINCT FROM (excluded.course,excluded.skill,excluded.due)
            """,
                (now, user["id"], now),
            )


def current(c, user, now=None):
    now = now or datetime.now(timezone.utc)
    if not allowed(user["profile"], now):
        return None
    # Resolve against current state, including completed reviews, resets and edits.
    notice = c.execute(
        """
        SELECT r.course, r.skill, r.sent FROM review_notices r
        JOIN courses c ON c.id=r.course AND r.owner=c.owner
        WHERE r.owner=%s AND r.sent <= %s AND r.sent > %s - interval '24 hours'
        AND c.state->>'simulated'='false'
        AND (c.state->'stats'->r.skill->>'due')::timestamptz=r.due
    """,
        (user["id"], now, now),
    ).fetchone()
    return notice


async def worker():
    while True:
        try:
            await asyncio.to_thread(schedule)
        except Exception as exc:
            log.warning("Review scheduler failed (%s)", type(exc).__name__)
        await asyncio.sleep(60)
