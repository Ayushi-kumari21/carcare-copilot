"""Real email/SMS: only to the demo contact, only when configured, never breaks a request."""
import httpx
import pytest

from app import config, notify
from app.seed import SARAH_VIN

ME = "me@gmail.com"
MY_PHONE = "+91 98765 43210"


@pytest.fixture
def sent(monkeypatch):
    """Switch sending on (fake Gmail + Twilio) with Sarah = me, and capture what goes out."""
    out = []
    monkeypatch.setattr(config, "DEMO_EMAIL", ME)
    monkeypatch.setattr(config, "DEMO_PHONE", MY_PHONE)
    monkeypatch.setattr(config, "SMTP_USER", "team@gmail.com")
    monkeypatch.setattr(config, "SMTP_PASSWORD", "app-password")
    monkeypatch.setattr(config, "TWILIO_ACCOUNT_SID", "AC123")
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", "tok")
    monkeypatch.setattr(config, "TWILIO_FROM", "+15550001111")
    monkeypatch.setattr(notify, "send_email", lambda to, subject, body: out.append(("email", to, body)))
    monkeypatch.setattr(notify, "send_sms", lambda to, body: out.append(("sms", to, body)))
    return out


def make_sarah_me(client):
    from app.db import connect
    db = connect()
    db.execute("UPDATE customers SET email = ?, phone = ? WHERE name = 'Sarah Miller'", (ME, MY_PHONE))
    db.commit()


def login(client):
    t = client.post("/api/auth/verify-otp", json={"vin": SARAH_VIN, "code": "1234"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


def outbox(client, h):
    return client.get(f"/api/vehicle/{SARAH_VIN}/outbox", headers=h).json()


def test_off_by_default_nothing_sent(client):
    assert client.get("/api/health-check").json()["realMessages"] == {"email": False, "sms": False}
    client.post("/api/auth/send-otp", json={"vin": SARAH_VIN})
    assert outbox(client, login(client))[0]["status"] == "recorded"


def test_otp_email_really_sent_to_demo_contact(client, sent):
    make_sarah_me(client)
    assert client.get("/api/health-check").json()["realMessages"] == {"email": True, "sms": True}
    client.post("/api/auth/send-otp", json={"vin": SARAH_VIN})
    assert sent and sent[0][0] == "email" and sent[0][1] == ME and "1234" in sent[0][2]
    assert outbox(client, login(client))[0]["status"] == "sent"


def test_booking_sends_email_and_sms(client, sent):
    make_sarah_me(client)
    h = login(client)
    slot = client.get(f"/api/vehicle/{SARAH_VIN}/slots", headers=h).json()["days"][0]["slots"][0]["id"]
    r = client.post(f"/api/vehicle/{SARAH_VIN}/bookings", headers=h,
                    json={"slot": slot, "items": [{"itemId": "brakes"}]})
    assert r.status_code == 201
    assert {c for c, *_ in sent} == {"email", "sms"}
    assert all(m["status"] == "sent" for m in outbox(client, h) if m["kind"] == "booking")


def test_made_up_customers_never_get_real_messages(client, sent):
    # Sarah keeps her fake example.com address: nothing goes out, even with sending on.
    client.post("/api/auth/send-otp", json={"vin": SARAH_VIN})
    assert sent == []
    assert outbox(client, login(client))[0]["status"] == "recorded"


def test_failed_send_keeps_the_app_working(client, sent, monkeypatch):
    make_sarah_me(client)

    def boom(to, subject, body):
        raise OSError("no internet")
    monkeypatch.setattr(notify, "send_email", boom)
    r = client.post("/api/auth/send-otp", json={"vin": SARAH_VIN})
    assert r.status_code == 200
    assert outbox(client, login(client))[0]["status"] == "failed"


def test_reset_demo_sends_nothing(client, sent):
    client.post("/api/demo/reset")
    assert sent == []


def test_sms_request_shape(monkeypatch):
    calls = []

    class R:
        def raise_for_status(self):
            pass
    monkeypatch.setattr(config, "TWILIO_ACCOUNT_SID", "AC123")
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", "tok")
    monkeypatch.setattr(config, "TWILIO_FROM", "+15550001111")
    monkeypatch.setattr(httpx, "post", lambda url, **kw: calls.append((url, kw)) or R())
    notify.send_sms("+91 98765-43210", "hi")
    url, kw = calls[0]
    assert url.endswith("/Accounts/AC123/Messages.json")
    assert kw["data"] == {"From": "+15550001111", "To": "+919876543210", "Body": "hi"}
    assert kw["auth"] == ("AC123", "tok")


def test_email_uses_gmail_ssl_login(monkeypatch):
    seen = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            seen["server"] = (host, port)
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def login(self, user, pw):
            seen["login"] = (user, pw)
        def send_message(self, msg):
            seen["msg"] = (msg["From"], msg["To"], msg["Subject"], msg.get_content().strip())
    monkeypatch.setattr(config, "SMTP_USER", "team@gmail.com")
    monkeypatch.setattr(config, "SMTP_PASSWORD", "abcdabcdabcdabcd")
    monkeypatch.setattr(config, "EMAIL_FROM", "team@gmail.com")
    monkeypatch.setattr(notify.smtplib, "SMTP_SSL", FakeSMTP)
    notify.send_email(ME, "Your code", "Code is 1234")
    assert seen["server"] == ("smtp.gmail.com", 465)
    assert seen["login"] == ("team@gmail.com", "abcdabcdabcdabcd")
    assert seen["msg"] == ("CarCare Copilot <team@gmail.com>", ME, "Your code", "Code is 1234")
