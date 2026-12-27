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


# The timeout bounds one run. The longer database lease gives the final write
# time to finish and fences out a worker returning after a restart.
MAX_ATTEMPTS = 2
RUN_TIMEOUT = 150


def _previous_recipe(c, job):
    previous = c.execute(
        """SELECT recipe FROM teaching_versions
        WHERE course=%s AND skill=%s AND id<%s ORDER BY id DESC LIMIT 1""",
        (job["course"], job["skill"], job["id"]),
    ).fetchone()
    return previous["recipe"] if previous else None


def _recover(c):
    row = c.execute("""SELECT v.*, c.state FROM teaching_versions v
        JOIN courses c ON c.id=v.course
        WHERE v.status IN ('testing','retrying')
          AND coalesce(v.lease_until,v.created+interval '5 minutes')<=now()
        ORDER BY v.lease_until NULLS FIRST,v.id
        FOR UPDATE OF c,v SKIP LOCKED LIMIT 1""").fetchone()
    if not row:
        return None
    state = row.pop("state")
    current = active(c, row["course"], row["skill"], lock=True) or {}
    reason = None
    if row["attempt"] >= MAX_ATTEMPTS:
        reason = "evaluation retry limit reached"
    elif (
        not eligible(state)
        or row["skill"] not in state["order"]
        or current.get("id") != row["prior"]
        or tactics.distil(state, row["skill"]) != row["evidence"]
    ):
        reason = "lesson or baseline changed before retry"
    if reason:
        c.execute(
            """UPDATE teaching_versions SET status='rejected',
            lease_until=NULL,reason=%s WHERE id=%s""",
            (reason, row["id"]),
        )
        return None

    job = c.execute(
        """UPDATE teaching_versions SET status='testing',
        attempt=attempt+1,lease_until=clock_timestamp()+interval '5 minutes',reason=NULL
        WHERE id=%s RETURNING *""",
        (row["id"],),
    ).fetchone()
    job["baseline"] = current.get("recipe")
    job["previous"] = _previous_recipe(c, job)
    return job


def claim():
    with store.db() as c:
        if job := _recover(c):
            return job
        # A second review can enqueue new work while evaluation is running.
        # Leave it queued until the previous attempt reaches a terminal state.
        row = c.execute("""SELECT c.id,c.state,j.skill FROM courses c JOIN teaching_jobs j ON j.course=c.id
            WHERE j.scheduled<=now() AND NOT EXISTS (
                SELECT 1 FROM teaching_versions v
                WHERE v.course=c.id AND v.skill=j.skill AND v.status IN ('testing','retrying')
            )
            ORDER BY j.scheduled,c.id,j.skill FOR UPDATE OF c,j SKIP LOCKED LIMIT 1""").fetchone()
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
        parent = active(c, course, skill, lock=True) or {}
        job = c.execute(
            """INSERT INTO teaching_versions(course,skill,evidence,prior,lease_until)
            VALUES (%s,%s,%s,%s,clock_timestamp()+interval '5 minutes') RETURNING *""",
            (course, skill, Jsonb(evidence), parent.get("id")),
        ).fetchone()
        job["baseline"] = parent.get("recipe")
        job["previous"] = last["recipe"] if last else None
        return job


def _identity(job):
    return job["id"], job["course"], job["skill"], job["attempt"]


def save_draft(job, recipe):
    """Freeze the candidate before making the first comparison."""
    clean = tactics.Recipe.model_validate(recipe).model_dump()
    with store.db() as c:
        return bool(
            c.execute(
                """UPDATE teaching_versions SET recipe=%s
            WHERE id=%s AND course=%s AND skill=%s AND attempt=%s
              AND status='testing' AND recipe IS NULL AND lease_until>clock_timestamp()""",
                (Jsonb(clean), *_identity(job)),
            ).rowcount
        )


def defer(job):
    with store.db() as c:
        return bool(
            c.execute(
                """UPDATE teaching_versions SET status='retrying',
            reason='transient provider failure',lease_until=clock_timestamp()+interval '2 minutes'
            WHERE id=%s AND course=%s AND skill=%s AND attempt=%s
              AND status='testing' AND lease_until>clock_timestamp() AND attempt<%s""",
                (*_identity(job), MAX_ATTEMPTS),
            ).rowcount
        )


def finish(job, recipe, report):
    """Recheck the candidate, all verdicts and the current lesson under lock."""
    with store.db() as c:
        row = c.execute(
            "SELECT state FROM courses WHERE id=%s FOR UPDATE", (job["course"],)
        ).fetchone()
        if not row:
            return False
        current = active(c, job["course"], job["skill"], lock=True) or {}
        version = c.execute(
            """SELECT * FROM teaching_versions
            WHERE id=%s AND course=%s AND skill=%s AND attempt=%s
              AND status='testing' AND lease_until>clock_timestamp() FOR UPDATE""",
            _identity(job),
        ).fetchone()
        if not version:
            return False
        state = row["state"]
        reason = None
        if not isinstance(report, dict):
            report = {"passed": False, "error": "invalid report"}
        if report.get("passed") is not True:
            reason = report.get("error") or "gate failed"
        elif not tactics.passes(report.get("held_out"), report.get("smoke")):
            reason = "invalid gate results"
        elif not recipe or version["recipe"] != recipe:
            reason = "candidate changed or missing"
        elif (
            current.get("id") != version["prior"]
            or current.get("recipe") != job["baseline"]
        ):
            reason = "baseline changed"
        elif current and tactics.instruction(current["recipe"]) == tactics.instruction(
            recipe
        ):
            reason = "unchanged tactic"
        elif (
            not eligible(state)
            or job["skill"] not in state["order"]
            or tactics.distil(state, job["skill"]) != version["evidence"]
        ):
            reason = "stale evidence"

        if reason is None and current:
            c.execute(
                "UPDATE teaching_versions SET status='superseded' WHERE id=%s",
                (current["id"],),
            )
        c.execute(
            """UPDATE teaching_versions SET status=%s,report=%s,reason=%s,
            lease_until=NULL WHERE id=%s""",
            (
                "active" if reason is None else "rejected",
                Jsonb(report),
                reason,
                job["id"],
            ),
        )
        return reason is None


def transient(exc):
    import httpx

    status = getattr(exc, "status_code", None)
    return isinstance(exc, (TimeoutError, ConnectionError, httpx.TransportError)) or (
        isinstance(status, int) and (status == 429 or 500 <= status < 600)
    )


async def run_once():
    if not providers.client:
        return False
    job = await asyncio.to_thread(claim)
    if not job:
        return False
    recipe = job["recipe"]
    try:
        async with asyncio.timeout(RUN_TIMEOUT):
            if recipe is None:
                recipe = await tactics.propose(job["evidence"], job["previous"])
                if not await asyncio.to_thread(save_draft, job, recipe):
                    return True
            report = await tactics.evaluate(job["baseline"], recipe)
    except Exception as exc:
        if transient(exc) and await asyncio.to_thread(defer, job):
            return True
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
