"""A one-use ticket opens a duplex audio channel for topic selection or a lesson."""

import asyncio
import base64
import json
import logging
import os
import time
from contextlib import suppress

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from sarvamai.types.realtime_audio_input import RealtimeAudioInput

from .languages import LOCALES
from . import controls, harness, providers, store

app = FastAPI(title="Swadhyay speech")
log = logging.getLogger(__name__)


@app.get("/health")
def health():
    return {"status": "ok", "configured": bool(providers.client)}


def redeem(key):
    with store.db() as c:
        return c.execute(
            """DELETE FROM voice_tickets WHERE ticket=%s AND expires>now()
                         RETURNING token,course""",
            (store.digest(key),),
        ).fetchone()


def state(ticket):
    with store.db() as c:
        if ticket["course"] is None:
            # A pre-lesson ticket grants only transcription and a fixed greeting.
            return c.execute(
                """SELECT 0 AS revision, jsonb_build_object(
                     'ended',false,'language',l.profile->>'language','reply_style',l.profile->'reply_style') AS state
                     FROM login_sessions s JOIN learners l ON l.id=s.owner
                     WHERE s.token=%s AND s.expires>now()""",
                (ticket["token"],),
            ).fetchone()
        return c.execute(
            """SELECT c.state || jsonb_build_object('reply_style',l.profile->'reply_style') as state,c.revision FROM courses c
            JOIN learners l ON l.id=c.owner
            JOIN login_sessions s ON c.owner=s.owner WHERE c.id=%s AND s.token=%s
            AND s.expires>now()""",
            (ticket["course"], ticket["token"]),
        ).fetchone()


def spoken_message(lesson):
    if lesson.get("notice"):
        return (
            lesson["notice"]
            if lesson.get("ended")
            else lesson["notice"] + " " + lesson["question"]
        )
    if lesson.get("opening"):
        return lesson["opening"] + " " + lesson["question"]
    last = lesson["turns"][-1] if lesson["turns"] else {}
    note = lesson.get("quick") or last.get("spoken_note", last.get("note", ""))
    if last.get("language") and last["language"] != lesson["language"]:
        note = lesson.get("quick", "")
    if last.get("placement_end") and "spoken_note" not in last:
        note = ""
    return (note + " " + lesson["question"]).strip()


def speech_text(ticket, snapshot, live):
    if ticket["course"] is None:
        greeting = LOCALES[snapshot["language"]].greeting
        return controls.format_reply(greeting, snapshot.get("reply_style"))
    lesson = harness.view(snapshot, snapshot.get("reply_style"))
    text = spoken_message(lesson)
    # In a call, ask the question only once when the clue already invites an answer.
    last = lesson["turns"][-1] if lesson["turns"] else {}
    if (
        live
        and last.get("result") == "hint"
        and last.get("note", "").endswith("?")
        and text.startswith(last["note"])
    ):
        return last["note"]
    return text


async def valid_revision(ticket, revision):
    row = await asyncio.to_thread(state, ticket)
    if row and row["revision"] == revision and not row["state"]["ended"]:
        return row["state"]
    return None


async def read_aloud(ws, ticket, revision, generation, live=False, language=None):
    snapshot = await valid_revision(ticket, revision)
    if not snapshot:
        await ws.send_json({"event": "silent", "id": generation})
        return
    if ticket["course"] is None and isinstance(language, str) and language in LOCALES:
        snapshot = {**snapshot, "language": language}
    locale = LOCALES[snapshot["language"]]
    if not locale.speech:
        await ws.send_json({"event": "silent", "id": generation})
        return
    params = dict(
        text=speech_text(ticket, snapshot, live)[:900],
        model="bulbul:v4-flash",
        speaker="aparna_en_edtech"
        if snapshot["language"] == "en"
        else "aparna_hi_customer",
        language_code=locale.speech,
        speech_sample_rate=24000,
    )
    started = False
    if live:
        try:
            # Network packet boundaries need not align with 16-bit PCM samples.
            async with asyncio.timeout(14):
                remainder = b""
                stream = providers.client.text_to_speech.convert_stream(
                    **params, output_audio_codec="linear16"
                )
                checked_at = 0.0
                async for chunk in stream:
                    # Coalesce revision checks for packets arriving in the same burst.
                    if time.monotonic() - checked_at >= 0.2:
                        if not await valid_revision(ticket, revision):
                            await ws.send_json({"event": "silent", "id": generation})
                            return
                        checked_at = time.monotonic()
                    chunk = remainder + chunk
                    size = len(chunk) // 2 * 2
                    remainder = chunk[size:]
                    for offset in range(0, size, 15360):
                        data = chunk[offset : min(size, offset + 15360)]
                        started = True
                        await ws.send_json(
                            {
                                "event": "pcm",
                                "id": generation,
                                "audio": base64.b64encode(data).decode(),
                            }
                        )
                if started:
                    await ws.send_json({"event": "complete", "id": generation})
                    return
        except Exception:
            # A partial stream must never replay the entire reply over the learner.
            if started:
                await ws.send_json({"event": "silent", "id": generation})
                return
    try:
        async with asyncio.timeout(12):
            result = await providers.client.text_to_speech.convert(
                **params, output_audio_codec="wav"
            )
        if await valid_revision(ticket, revision):
            await ws.send_json(
                {"event": "audio", "audio": result.audios[0], "id": generation}
            )
        else:
            await ws.send_json({"event": "silent", "id": generation})
    except Exception:
        await ws.send_json({"event": "silent", "id": generation})


async def relay(ws, channel, ticket, live=False):
    player = None
    began = time.monotonic()
    audio_bytes = 0
    requests = 0
    try:
        while True:
            item = await ws.receive()
            if item["type"] == "websocket.disconnect":
                break
            if item.get("bytes"):
                audio_bytes += len(item["bytes"])
                if audio_bytes > 64000 * (time.monotonic() - began + 2):
                    return
                audio = base64.b64encode(item["bytes"]).decode()
                await channel.send_realtime_audio_input(RealtimeAudioInput(audio=audio))
                continue
            cmd = json.loads(item["text"])
            if player:
                player.cancel()
            if cmd.get("event") == "speak":
                requests += 1
                if requests > 12 + (time.monotonic() - began) / 2 or not all(
                    type(cmd.get(k)) == int for k in ("revision", "id")
                ):
                    return
                player = asyncio.create_task(
                    read_aloud(
                        ws,
                        ticket,
                        cmd["revision"],
                        cmd["id"],
                        live,
                        cmd.get("language"),
                    )
                )
    finally:
        if player:
            player.cancel()
            await asyncio.gather(player, return_exceptions=True)


async def listen(ws, channel):
    async for packet in channel:
        name = getattr(packet, "event", "")
        if name in {"transcript.partial", "transcript.final", "vad.speech_start"}:
            message = {"event": name, "text": getattr(packet, "text", "")}
            detected = str(getattr(packet, "language", "")).lower().split("-")[0]
            if detected == "od":
                detected = "or"
            if name == "transcript.final" and detected in LOCALES:
                message["language"] = detected
            await ws.send_json(message)
        elif name == "error":
            break


async def watch(ticket):
    while True:
        await asyncio.sleep(5)
        row = await asyncio.to_thread(state, ticket)
        if not row or row["state"]["ended"]:
            return


@app.websocket("/voice")
async def voice(ws: WebSocket):
    origin = ws.headers.get("origin")
    if origin and origin not in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(","):
        await ws.close(code=1008)
        return
    await ws.accept()
    tasks = []
    try:
        data = await asyncio.wait_for(ws.receive_json(), 6)
        ticket = await asyncio.to_thread(redeem, data["ticket"])
        live = data.get("mode") == "call"
        row = await asyncio.to_thread(state, ticket) if ticket else None
        if not row or row["state"]["ended"] or not providers.client:
            return
        async with asyncio.timeout(900):
            async with providers.client.speech_to_text_realtime_streaming.connect(
                model="saaras:v4",
                language_code="auto",
                mode="transcribe" if live else "codemix",
                encoding="linear16",
                sample_rate="16000",
                silence_duration_ms="650" if live else "900",
            ) as channel:
                await ws.send_json({"event": "ready"})
                tasks = [
                    asyncio.create_task(task)
                    for task in (
                        relay(ws, channel, ticket, live),
                        listen(ws, channel),
                        watch(ticket),
                    )
                ]
                try:
                    await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        log.info("Audio session closed (%s)", type(exc).__name__)
    finally:
        with suppress(RuntimeError, WebSocketDisconnect):
            await ws.close()
