"""Short-lived, purpose-bound mailbox challenges. Codes never travel in URLs."""

import os
import secrets
import smtplib
import ssl
from email.message import EmailMessage

from fastapi import HTTPException
from pydantic import BaseModel, EmailStr, Field

from . import store


class Proof(BaseModel):
    guardian_email: EmailStr | None = None
    guardian_code: str | None = Field(None, pattern=r"^[0-9]{8}$")


def deliver(address, purpose, code):
    message = EmailMessage()
    message["From"] = os.getenv("SMTP_FROM", "Swadhyay <study@swadhyay.test>")
    message["To"] = address
    message["Subject"] = {
        "reset": "Reset your Swadhyay password",
        "guardian": "Guardian approval for Swadhyay",
    }[purpose]
    consent = (
        "A learner requested your supervision. Enter the guardian code yourself only if you "
        "are their parent or guardian and agree to supervise. The service stores study progress "
        "and sends lesson text and optional live audio to Sarvam. Do not forward this code.\n"
        "अभिभावक की सहमति और देखरेख आवश्यक है। यदि आप सहमत हैं तभी यह कोड खुद दर्ज करें।\n"
        if purpose == "guardian"
        else "Enter this code in Swadhyay. Never share it.\n"
    )
    message.set_content(
        f"{consent}\n{code}\n\nExpires in 10 minutes. Ignore this email if you did not request it.\nयह कोड 10 मिनट के लिए मान्य है।"
    )
    host = os.getenv("SMTP_HOST", "inbox")
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "1025")), timeout=7) as smtp:
        if host != "inbox":
            smtp.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)


def bucket(email, purpose, guardian=None):
    return store.digest(f"{email.lower()}:{purpose}:{(guardian or '').lower()}")


def issue(email, purpose, guardian=None):
    recipient = (guardian or email).lower()
    store.limit("mail:" + recipient, 5, 600)
    key = bucket(email, purpose, guardian)
    code = f"{secrets.randbelow(10**8):08d}"
    with store.db() as c:
        c.execute("DELETE FROM mailbox_checks WHERE expires<=now()")
        c.execute(
            """INSERT INTO mailbox_checks(bucket,proof) VALUES(%s,%s)
            ON CONFLICT(bucket) DO UPDATE SET proof=excluded.proof, attempts=0,
            expires=now()+interval '10 minutes'""",
            (key, store.digest(key + code)),
        )
    try:
        deliver(recipient, purpose, code)
    except (OSError, smtplib.SMTPException):
        raise HTTPException(503, "Mail unavailable. Please retry.") from None


def consume(email, purpose, code, guardian=None):
    if not code:
        raise HTTPException(422, "Code required")
    key = bucket(email, purpose, guardian)
    with store.db() as c:
        row = c.execute(
            """SELECT proof,attempts FROM mailbox_checks WHERE bucket=%s
                     AND expires>now() FOR UPDATE""",
            (key,),
        ).fetchone()
        if (
            row
            and row["attempts"] < 5
            and secrets.compare_digest(row["proof"], store.digest(key + code))
        ):
            c.execute("DELETE FROM mailbox_checks WHERE bucket=%s", (key,))
            return
        if row:
            c.execute(
                "UPDATE mailbox_checks SET attempts=attempts+1 WHERE bucket=%s", (key,)
            )
    raise HTTPException(400, "Invalid or expired code")


def approval(email, proof):
    if not proof.guardian_email or proof.guardian_email.lower() == email.lower():
        raise HTTPException(422, "A separate guardian email is required")
    consume(email, "guardian", proof.guardian_code, proof.guardian_email)
    return store.digest(proof.guardian_email.lower())


def local_inbox():
    return os.getenv("SMTP_HOST", "inbox") == "inbox"
