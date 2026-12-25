"""Private study materials. The pending row is a durable, leased Document AI job."""

import asyncio
import hashlib
import logging
import re
from pathlib import PurePosixPath
from urllib.parse import unquote

from fastapi import HTTPException, Request
from psycopg.types.json import Jsonb

from . import providers, store
from .languages import LOCALES

log = logging.getLogger(__name__)
MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 20
MAX_TEXT = 180_000
FORMATS = {
    "application/pdf": ((".pdf",), b"%PDF-"),
    "image/png": ((".png",), b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": ((".jpeg", ".jpg"), b"\xff\xd8\xff"),
}
META = """m.id,m.name,m.mime,m.size_bytes,m.source_language,m.content_type,
    m.status,m.error,m.created,m.page_count,m.blank_pages,
    (SELECT count(*) FROM courses WHERE material_id=m.id AND owner=m.owner) AS lesson_count"""


def filename(header, mime):
    if mime not in FORMATS:
        raise HTTPException(415, "Choose a PDF, PNG or JPEG.")
    name = PurePosixPath(unquote(header).replace(chr(92), "/")).name.strip()
    if (
        not name
        or len(name) > 180
        or not name.lower().endswith(FORMATS[mime][0])
        or re.search(r"[\x00-\x1f\x7f]", name)
    ):
        raise HTTPException(422, "Provide a matching filename of up to 180 characters.")
    return name


async def upload(request: Request, user):
    if not providers.client:
        raise HTTPException(503, "Document AI needs a Sarvam API key.")
    mime = request.headers.get("content-type", "").split(";")[0].lower()
    name = filename(request.headers.get("x-file-name", ""), mime)
    lang = request.headers.get("x-source-language", "auto")
    kind = request.headers.get("x-content-type", "mixed")
    if (
        lang not in {"auto", *LOCALES}
        or lang == "mix"
        or kind not in ("printed", "handwritten", "mixed")
    ):
        raise HTTPException(422, "Check the document language and writing type.")
    await asyncio.to_thread(store.limit, "material:" + str(user["id"]), 12)
    content = bytearray()
    async for part in request.stream():
        if len(content) + len(part) > MAX_BYTES:
            raise HTTPException(413, "Choose a file up to 10 MiB.")
        content.extend(part)
    if not content.startswith(FORMATS[mime][1]) or len(content) < 32:
        raise HTTPException(415, "The file is empty or does not match its format.")
    return await asyncio.to_thread(
        enqueue, user, name, mime, lang, kind, bytes(content)
    )


def enqueue(user, name, mime, lang, kind, content):
    fingerprint = hashlib.sha256(content).hexdigest()
    with store.db() as c:
        # Serialize concurrent retries and cap storage per learner.
        if not c.execute(
            """SELECT l.id FROM learners l JOIN login_sessions s ON l.id=s.owner
            WHERE l.id=%s AND s.token=%s AND s.expires>now() FOR UPDATE OF l""",
            (user["id"], user["token"]),
        ).fetchone():
            raise HTTPException(401, "Sign in again")
        existing = c.execute(
            f"""SELECT {META} FROM materials m WHERE owner=%s
            AND fingerprint=%s AND source_language=%s AND content_type=%s
            AND status!='failed'""",
            (user["id"], fingerprint, lang, kind),
        ).fetchone()
        if existing:
            return existing
        if (
            c.execute(
                "SELECT count(*) AS n FROM materials WHERE owner=%s", (user["id"],)
            ).fetchone()["n"]
            >= 50
        ):
            raise HTTPException(409, "Your library is full. Remove a file first.")
        row = c.execute(
            """INSERT INTO materials
            (owner,name,mime,size_bytes,source_language,content_type,raw,fingerprint)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (
                user["id"],
                name,
                mime,
                len(content),
                lang,
                kind,
                content,
                fingerprint,
            ),
        ).fetchone()
    return get(user, row["id"])


def library(user, *, export=False):
    with store.db() as c:
        return c.execute(
            f"""SELECT {META}{",m.pages" if export else ""} FROM materials m
            WHERE m.owner=%s ORDER BY m.created DESC""",
            (user["id"],),
        ).fetchall()


def get(user, mid, *, pages=False):
    with store.db() as c:
        row = c.execute(
            f"""SELECT {META}{",m.pages" if pages else ""} FROM materials m
            WHERE m.id=%s AND m.owner=%s""",
            (mid, user["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Material not found.")
    return row


def selection(user, mid, start=None, end=None):
    row = get(user, mid, pages=True)
    if row["status"] != "ready":
        raise HTTPException(409, "Material is not ready.")
    first = start if start is not None else 1
    last = end if end is not None else row["page_count"]
    if not 1 <= first <= last <= row["page_count"]:
        raise HTTPException(422, "Select a page range within the document.")
    pages = [p for p in row["pages"] if first <= p["page"] <= last and p["text"]]
    if not pages:
        raise HTTPException(422, "No readable text on the selected pages.")
    ref = dict(
        id=str(mid),
        name=row["name"],
        page_count=row["page_count"],
        first_page=first,
        last_page=last,
    )
    return ref, pages


def remove(user, mid, delete_lessons):
    with store.db() as c:
        row = c.execute(
            "SELECT id FROM materials WHERE id=%s AND owner=%s FOR UPDATE",
            (mid, user["id"]),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Material not found.")
        count = c.execute(
            "SELECT count(*) AS n FROM courses WHERE material_id=%s AND owner=%s",
            (mid, user["id"]),
        ).fetchone()["n"]
        if count and not delete_lessons:
            raise HTTPException(
                409,
                "This material has linked lessons. Confirm deletion of the lessons too.",
            )
        c.execute("DELETE FROM materials WHERE id=%s AND owner=%s", (mid, user["id"]))
    return {"ok": True, "deleted_lessons": count}


class Unreadable(Exception):
    pass


def read_pages(result):
    if len(result.documents) != 1:
        raise Unreadable("incomplete")
    doc = result.documents[0]
    if doc.partial or doc.status != "completed" or not 1 <= doc.page_count <= MAX_PAGES:
        raise Unreadable("incomplete")
    pages = []
    total = 0
    for page in sorted(doc.pages, key=lambda p: p.page_num):
        if page.page_num != len(pages) + 1 or page.status != "completed":
            raise Unreadable("incomplete")
        blocks = sorted(page.blocks, key=lambda b: b.reading_order)
        text = "\n\n".join(
            b.text.strip() for b in blocks if b.text and b.text.strip()
        ).replace("\x00", "")
        total += len(text)
        if total > MAX_TEXT:
            raise Unreadable("too_much_text")
        pages.append({"page": page.page_num, "text": text})
    if len(pages) != doc.page_count:
        raise Unreadable("incomplete")
    if not any(any(c.isalnum() for c in p["text"]) for p in pages):
        raise Unreadable("no_text")
    return pages


def claim():
    with store.db() as c:
        return c.execute("""UPDATE materials m SET lease=now()+interval '2 minutes'
            WHERE id=(SELECT id FROM materials WHERE status IN ('queued','processing')
                AND lease<=now() ORDER BY lease,created FOR UPDATE SKIP LOCKED LIMIT 1)
            RETURNING m.*,now()-created AS age,
            (SELECT profile->>'band' FROM learners WHERE id=m.owner) AS band""").fetchone()


def save(job, status, *, job_id=None, pages=None, error=None, delay=0, failures=0):
    # A lease compare-and-set prevents stale workers from publishing or reviving deleted data.
    with store.db() as c:
        c.execute(
            """UPDATE materials SET status=%s,job_id=%s,
              raw=CASE WHEN %s='queued' THEN raw ELSE NULL END,
              pages=%s,page_count=%s,blank_pages=%s,error=%s,failures=%s,
              lease=now()+%s*interval '1 second'
            WHERE id=%s AND lease=%s""",
            (
                status,
                job_id,
                status,
                Jsonb(pages) if pages else None,
                len(pages) if pages else None,
                [p["page"] for p in pages or [] if not p["text"]],
                error,
                failures,
                delay,
                job["id"],
                job["lease"],
            ),
        )


async def advance(job):
    if job["age"].total_seconds() > 1800:
        return await asyncio.to_thread(save, job, "failed", error="timeout")
    api = providers.client.doc_ai
    if not job["job_id"]:
        lang = job["source_language"]
        options = (
            {}
            if lang == "auto"
            else {"language": ("od" if lang == "or" else lang) + "-IN"}
        )
        # Pass an opaque name. The learner's original filename stays local.
        remote = await api.parse(
            file=[("source" + FORMATS[job["mime"]][0][0], job["raw"], job["mime"])],
            idempotency_key=str(job["id"]),
            content_type=job["content_type"],
            output_format="json",
            **options,
        )
        return await asyncio.to_thread(
            save, job, "processing", job_id=remote.job_id, delay=3
        )
    status = (await api.get_status(job_id=job["job_id"])).status
    if status in ("failed", "rejected", "partially_completed"):
        raise Unreadable(
            "incomplete" if status == "partially_completed" else "parse_failed"
        )
    if status != "completed":
        return await asyncio.to_thread(
            save, job, "processing", job_id=job["job_id"], delay=4
        )
    pages = read_pages(await api.get_results(job_id=job["job_id"]))
    if job["band"] != "18+":
        text = "\n".join(p["text"] for p in pages)
        for offset in range(0, len(text), 18000):
            if not await providers.suitable_for_learner(
                job["band"], text[offset : offset + 18000]
            ):
                raise Unreadable("supervised_review")
    await asyncio.to_thread(save, job, "ready", pages=pages)


async def process(job):
    try:
        async with asyncio.timeout(95):
            await advance(job)
    except Unreadable as exc:
        await asyncio.to_thread(save, job, "failed", error=str(exc))
    except Exception as exc:
        code = getattr(exc, "status_code", None)
        log.warning("Material processing failed (%s, %s)", type(exc).__name__, code)
        if code in (400, 413, 415, 422):
            return await asyncio.to_thread(save, job, "failed", error="invalid_file")
        if job["failures"] >= 3 or code in (401, 402, 403):
            return await asyncio.to_thread(
                save, job, "failed", error="provider_unavailable"
            )
        await asyncio.to_thread(
            save,
            job,
            job["status"],
            job_id=job["job_id"],
            failures=job["failures"] + 1,
            delay=5 * 2 ** job["failures"],
        )


async def worker():
    while True:
        try:
            job = await asyncio.to_thread(claim) if providers.client else None
            if job:
                await process(job)
            else:
                await asyncio.sleep(1)
        except Exception as exc:
            log.warning("Material queue unavailable (%s)", type(exc).__name__)
            await asyncio.sleep(3)
