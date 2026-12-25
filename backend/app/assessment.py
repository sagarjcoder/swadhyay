"""Deferred, ordered assessment. A pending turn is its own durable job."""

import asyncio
import logging
from datetime import datetime

from psycopg.types.json import Jsonb

from . import curriculum, harness, providers, store

log = logging.getLogger(__name__)


def apply(s, turn_id, result, confidence, engine):
    """Only touch the evidence fields. Preserve replies, focus, language and revision."""
    for snapshot in ("undo", "paused"):
        if s.get(snapshot):
            apply(s[snapshot], turn_id, result, confidence, engine)
    for t in s["turns"]:
        if t["id"] != turn_id or t.get("assessment") != "pending":
            continue
        t.update(result=result, confidence=confidence, assessment=engine)
        # Evaluate the concept being answered, even if the tutor has moved on.
        evidence = dict(
            s,
            skill=t["skill"],
            case=t["case"],
            mode=t["mode"],
            simulated=t["simulated"],
        )
        harness.record(evidence, t, datetime.fromisoformat(t["at"]))
        return True
    return False


def merge(s, latest):
    # A foreground model request may have been in flight while the worker finished.
    pending = {t["id"] for t in s["turns"] if t.get("assessment") == "pending"}
    for t in latest["turns"]:
        if t["id"] in pending and t["assessment"] != "pending":
            apply(s, t["id"], t["result"], t.get("confidence"), t["assessment"])


def claim():
    with store.db() as c:
        return c.execute("""UPDATE courses SET assessment_lease=now()+interval '50 seconds'
          WHERE id=(SELECT id FROM courses WHERE assessment_lease<=now()
            AND state @? '$.turns[*] ? (@.assessment == "pending")'
            ORDER BY modified FOR UPDATE SKIP LOCKED LIMIT 1)
          RETURNING id,state,assessment_lease""").fetchone()


def complete(job, turn_id, result):
    with store.db() as c:
        row = c.execute(
            "SELECT state FROM courses WHERE id=%s AND assessment_lease=%s FOR UPDATE",
            (job["id"], job["assessment_lease"]),
        ).fetchone()
        if not row:
            return
        state = row["state"]
        # An edit, reset or deletion can invalidate the original turn.
        apply(state, turn_id, *result)
        c.execute(
            "UPDATE courses SET state=%s,assessment_lease='epoch' WHERE id=%s",
            (Jsonb(state), job["id"]),
        )


async def evaluate(s, t):
    card = s["cards"][t["skill"]]
    index = next(i for i, x in enumerate(s["turns"]) if x["id"] == t["id"])
    recent = [
        {k: x.get(k, "") for k in ("question", "text", "note")}
        for x in s["turns"][max(0, index - 3) : index]
    ]
    rubric = card["rubric"]
    if t.get("transfer"):
        rubric += (
            " Require reasoning on an original example, beyond repeating a definition."
        )
    result, confidence = await providers.assess(t["question"], t["text"], rubric)
    if result == "unclear" and not t.get("transfer"):
        review = await providers.review_answer(
            dict(
                topic=s["title"],
                question=t["question"],
                answer=t["text"],
                rubric=rubric,
                age_band=s["band"],
                language=curriculum.LANG[t["language"]],
                recent=recent,
            )
        )
        if review:
            return review[0], None, "105b"
    return result, confidence, "prism" if confidence is not None else "ungraded"


async def worker():
    while True:
        try:
            job = await asyncio.to_thread(claim)
            if not job:
                await asyncio.sleep(1)
                continue
            s = job["state"]
            turn = next(t for t in s["turns"] if t.get("assessment") == "pending")
            try:
                async with asyncio.timeout(30):
                    result = await evaluate(s, turn)
            except Exception as exc:
                log.warning("Assessment unavailable (%s)", type(exc).__name__)
                result = ("unclear", None, "ungraded")
            await asyncio.to_thread(complete, job, turn["id"], result)
        except Exception as exc:
            log.warning("Assessment queue unavailable (%s)", type(exc).__name__)
            await asyncio.sleep(3)
