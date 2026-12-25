from typing import Literal

import psycopg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Swadhyay", version="0.1.0")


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
