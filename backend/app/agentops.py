"""Persistent teaching experiments. Short transactions, no model calls under locks."""

import asyncio
import logging

from psycopg.types.json import Jsonb

from . import providers, store, tactics

log = logging.getLogger(__name__)


def active(c, course, skill, *, lock=False):
    return c.execute(
        """SELECT id,recipe,prior FROM teaching_versions
        WHERE course=%s AND skill=%s AND status='active'"""
        + (" FOR UPDATE" if lock else ""),
        (course, skill),
    ).fetchone()


def rollback(c, version, reason):
    # The partial unique index enforces one active version per course/skill.
    row = c.execute(
        """UPDATE teaching_versions SET status='rolled_back',reason=%s
        WHERE id=%s AND status='active' RETURNING course,skill,prior""",
        (reason, version),
    ).fetchone()
    if row and row["prior"]:
        c.execute(
            """UPDATE teaching_versions SET status='active',strikes=0
            WHERE id=%s AND course=%s AND skill=%s AND status='superseded'""",
            (row["prior"], row["course"], row["skill"]),
        )
    return bool(row)


def observe(version, tokens, elapsed, failed):
    """Telemetry is operational, never part of a learner's grade."""
    with store.db() as c:
        row = c.execute(
            """UPDATE teaching_versions SET calls=calls+1,errors=errors+%s,
            tokens=tokens+%s,latency_ms=latency_ms+%s,
            strikes=CASE WHEN %s THEN strikes+1 ELSE 0 END
            WHERE id=%s AND status='active' RETURNING strikes""",
            (
                int(failed),
                tokens,
                elapsed,
                failed or tokens > 12000 or elapsed > 20000,
                version,
            ),
        ).fetchone()
        if row and row["strikes"] >= 3:
            rollback(c, version, "three consecutive errors or budget overruns")


def reviewed(c, course, state, turn):
    if "teaching_trace" not in turn:
        return
    skill = turn["skill"]
    version = turn["teaching_trace"]["version"]
    if version:
        samples = [
            r["retained"]
            for r in tactics.traces(state, skill)
            if r["version"] == version
        ]
        if len(samples) >= 3 and sum(samples[-3:]) < 2:
            rollback(c, version, "delayed recall regressed")
            return
    if eligible(state) and tactics.distil(state, skill):
        c.execute(
            """INSERT INTO teaching_jobs(course,skill,scheduled)
            VALUES(%s,%s,date_trunc('day',now()-interval '2 hours','UTC')+interval '26 hours')
            ON CONFLICT(course,skill) DO NOTHING""",
            (course, skill),
        )


def eligible(state):
    return (
        state["band"] == "18+" and not state["simulated"] and not state.get("material")
    )


def claim():
    with store.db() as c:
        # A crashed worker may leave an incomplete report. Never release it.
        c.execute("""UPDATE teaching_versions SET status='rejected',reason='evaluation timed out'
            WHERE status='testing' AND created<now()-interval '5 minutes'""")
        row = c.execute("""SELECT c.id,c.state,j.skill FROM courses c JOIN teaching_jobs j ON j.course=c.id
            WHERE j.scheduled<=now() ORDER BY j.scheduled FOR UPDATE OF c,j SKIP LOCKED LIMIT 1""").fetchone()
        if not row:
            return None
        course, state, skill = row["id"], row["state"], row["skill"]
        c.execute(
            "DELETE FROM teaching_jobs WHERE course=%s AND skill=%s", (course, skill)
        )
        if not eligible(state) or skill not in state["order"]:
            return None
        evidence = tactics.distil(state, skill)
        if not evidence:
            return None
        last = c.execute(
            """SELECT evidence,recipe FROM teaching_versions
            WHERE course=%s AND skill=%s ORDER BY id DESC LIMIT 1""",
            (course, skill),
        ).fetchone()
        if last and last["evidence"] == evidence:
            return None
        parent = active(c, course, skill) or {}
        job = c.execute(
            """INSERT INTO teaching_versions(course,skill,evidence,prior)
            VALUES (%s,%s,%s,%s) RETURNING *""",
            (course, skill, Jsonb(evidence), parent.get("id")),
        ).fetchone()
        job["baseline"] = parent.get("recipe")
        job["previous"] = last["recipe"] if last else None
        return job


def finish(job, recipe, report):
    with store.db() as c:
        row = c.execute(
            "SELECT state FROM courses WHERE id=%s FOR UPDATE", (job["course"],)
        ).fetchone()
        if not row:
            return
        version = c.execute(
            "SELECT * FROM teaching_versions WHERE id=%s AND status='testing' FOR UPDATE",
            (job["id"],),
        ).fetchone()
        if not version:
            return
        current = active(c, job["course"], job["skill"], lock=True) or {}
        state = row["state"]
        publish = bool(
            report["passed"]
            and recipe
            and eligible(state)
            and current.get("id") == version["prior"]
            and tactics.distil(state, job["skill"]) == version["evidence"]
        )
        if publish and current:
            c.execute(
                "UPDATE teaching_versions SET status='superseded' WHERE id=%s",
                (current["id"],),
            )
        c.execute(
            """UPDATE teaching_versions SET status=%s,recipe=%s,report=%s,reason=%s WHERE id=%s""",
            (
                "active" if publish else "rejected",
                Jsonb(recipe),
                Jsonb(report),
                None
                if publish
                else report.get("error", "gate failed or stale evidence"),
                job["id"],
            ),
        )


async def run_once():
    if not providers.client:
        return False
    job = await asyncio.to_thread(claim)
    if not job:
        return False
    recipe = None
    try:
        async with asyncio.timeout(150):
            recipe = await tactics.propose(job["evidence"], job["previous"])
            report = await tactics.evaluate(job["baseline"], recipe)
    except Exception as exc:
        report = {"passed": False, "error": type(exc).__name__}
    await asyncio.to_thread(finish, job, recipe, report)
    return True


async def worker():
    while True:
        try:
            busy = await run_once()
        except Exception as exc:
            log.warning("Teaching evaluation unavailable (%s)", type(exc).__name__)
            busy = False
        await asyncio.sleep(5 if busy else 60)
