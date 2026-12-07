"""Real email (SMTP, e.g. Gmail) and SMS (Twilio) for outbox messages.

Every message is first saved in the outbox, so the demo always shows it on screen.
If email/SMS settings are in .env AND the message is addressed to your own demo
email/phone (DEMO_EMAIL / DEMO_PHONE), it is also really sent, and its status becomes
'sent' (or 'failed'). Made-up demo customers never get anything. A failed send never
breaks the request: the message just stays in the outbox.
"""
import re
import smtplib
import sqlite3
from email.message import EmailMessage

import httpx

from app import config

TIMEOUT = 10


def _digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def email_ready() -> bool:
    return bool(config.SMTP_USER and config.SMTP_PASSWORD and config.DEMO_EMAIL)


def sms_ready() -> bool:
    return bool(config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_FROM and config.DEMO_PHONE)


def _is_demo_contact(channel: str, to: str) -> bool:
    if channel == "email":
        return bool(config.DEMO_EMAIL) and to.strip().lower() == config.DEMO_EMAIL.lower()
    return bool(config.DEMO_PHONE) and _digits(to) == _digits(config.DEMO_PHONE)


def send_email(to: str, subject: str | None, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = f"CarCare Copilot <{config.EMAIL_FROM}>"
    msg["To"] = to
    msg["Subject"] = subject or "CarCare Copilot"
    msg.set_content(body)
    if config.SMTP_PORT == 465:
        server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=TIMEOUT)
    else:
        server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=TIMEOUT)
        server.starttls()
    with server:
        server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.send_message(msg)


def send_sms(to: str, body: str) -> None:
    r = httpx.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_ACCOUNT_SID}/Messages.json",
        auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
        data={"From": config.TWILIO_FROM, "To": "+" + _digits(to), "Body": body},
        timeout=TIMEOUT,
    )
    r.raise_for_status()


def deliver(db: sqlite3.Connection, outbox_id: int) -> str:
    """Really send one outbox message if it's for the demo contact and sending is set up.
    Returns the message's status: 'recorded' (not sent), 'sent' or 'failed'."""
    row = db.execute("SELECT * FROM outbox WHERE id = ?", (outbox_id,)).fetchone()
    if row is None or not _is_demo_contact(row["channel"], row["to_addr"]):
        return "recorded"
    ready = email_ready() if row["channel"] == "email" else sms_ready()
    if not ready:
        return "recorded"
    try:
        if row["channel"] == "email":
            send_email(row["to_addr"], row["subject"], row["body"])
        else:
            send_sms(row["to_addr"], row["body"])
        status = "sent"
    except (OSError, smtplib.SMTPException, httpx.HTTPError):
        status = "failed"
    db.execute("UPDATE outbox SET status = ? WHERE id = ?", (status, outbox_id))
    return status


def status() -> dict:
    """What's switched on (for the health check). Never shows passwords."""
    return {"email": email_ready(), "sms": sms_ready()}


def really_sends(customer) -> dict:
    """Which channels really reach this customer (only the demo contact, and only when set up).
    The app uses it so it never claims a text or email was sent when it only went to the Outbox."""
    return {
        "email": email_ready() and _is_demo_contact("email", customer["email"] or ""),
        "sms": sms_ready() and _is_demo_contact("sms", customer["phone"] or ""),
    }
