import asyncio
import os
import re
import secrets
from contextlib import asynccontextmanager
from typing import Literal

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import agentops, assessment, materials, reminders, routes, store


def proxy_credential():
    secret = os.getenv("API_SHARED_SECRET")
    # The local Compose stack has no credential. Never silently disable it on the VPS.
    if secret is None and os.getenv("SECURE_COOKIE") != "true":
        return None
    if not re.fullmatch(r"[0-9a-f]{64}", secret or ""):
        raise RuntimeError("Set API_SHARED_SECRET to 64 lowercase hex characters")
    return f"Bearer {secret}".encode("ascii")


PROXY_CREDENTIAL = proxy_credential()


@asynccontextmanager
async def startup(app):
    with store.db() as c:
        c.execute(store.SCHEMA)
    tasks = [
        asyncio.create_task(fn())
        for fn in (
            assessment.worker,
            materials.worker,
            reminders.worker,
            agentops.worker,
        )
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="Swadhyay", version="0.2.0", lifespan=startup)


@app.get("/v1/health")
def health():
    try:
        with psycopg.connect(connect_timeout=2) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error:
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "ok"}


class Prediction(BaseModel):
    language: Literal["en", "hi"]
    answer: Literal["truck", "bike", "equal"]


# A first exercise that runs without a model key.
FOLLOW_UPS = {
    "en": {
        "bike": "The bike changes speed more. Could its smaller mass explain that, even if the forces are equal?",
        "truck": "Imagine a force sensor on each vehicle at the point of contact. What would make the truck’s sensor read higher?",
        "equal": "If the forces are equal, why does the bicycle change speed more than the truck?",
    },
    "hi": {
        "bike": "साइकिल की चाल ज़्यादा बदलती है। अगर दोनों पर बराबर बल लगे, तो क्या कम द्रव्यमान इसकी वजह हो सकता है?",
        "truck": "टक्कर की जगह दोनों पर बल मापने वाले सेंसर लगे हैं। ट्रक का सेंसर ज़्यादा बल क्यों दिखाएगा?",
        "equal": "अगर दोनों पर बराबर बल लगता है, तो साइकिल की चाल ट्रक से ज़्यादा क्यों बदलती है?",
    },
}


@app.post("/v1/lessons/forces/prediction")
def follow_up(prediction: Prediction):
    return {"question": FOLLOW_UPS[prediction.language][prediction.answer]}


app.include_router(routes.router)


@app.middleware("http")
async def private_data(request: Request, call_next):
    if PROXY_CREDENTIAL is not None:
        values = request.headers.getlist("authorization")
        if len(values) != 1 or not secrets.compare_digest(
            values[0].encode("latin-1"), PROXY_CREDENTIAL
        ):
            return JSONResponse(
                {"detail": "API authorization required"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
            )
    origin = request.headers.get("origin")
    if origin and origin not in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(","):
        return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    limit = (
        materials.MAX_BYTES
        if request.method == "POST" and request.url.path == "/v1/materials"
        else 16000
    )
    if int(request.headers.get("content-length", "0")) > limit:
        return JSONResponse({"detail": "Request too large"}, status_code=413)
    if (
        request.method not in {"GET", "HEAD"}
        and request.url.path != "/v1/lessons/forces/prediction"
    ):
        if request.headers.get("x-swadhyay") != "1":
            return JSONResponse({"detail": "Missing client header"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response
