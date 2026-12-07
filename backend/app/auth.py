"""Ownership check: OTP codes, session tokens, and the "require token" lock.

Flow:
  existing owner : send-otp -> verify-otp -> token
  new car        : signup   -> verify-otp -> token
Every private endpoint uses `require_owner`, which checks the token belongs to
the VIN in the URL. For the demo the code is always DEMO_OTP (1234).
"""
import re
import secrets
import sqlite3
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import config, notify
from app.db import get_db

TOKEN_LIFETIME = timedelta(hours=2)
MAX_WRONG_CODES = 5
LOCKOUT = timedelta(minutes=5)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Wrong-code counter per VIN: {vin: (wrong_count, locked_until)}.
# Kept in memory: it resets when the server restarts, which is fine for a prototype.
_wrong_codes: dict[str, tuple[int, datetime | None]] = {}

# Reads "Authorization: Bearer <token>". Also adds the "Authorize" button on /docs.
_bearer = HTTPBearer(auto_error=False, description="Paste the token from /api/auth/verify-otp")


def _now() -> datetime:
    # Real time, not the demo clock: Simulate Time should not log Sarah out.
    return datetime.now()


def _stamp(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def owner_of(db: sqlite3.Connection, vin: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT c.* FROM customers c JOIN vehicles v ON v.customer_id = c.id WHERE v.vin = ?",
        (vin,),
    ).fetchone()


def record_otp_message(db: sqlite3.Connection, customer: sqlite3.Row) -> None:
    """Put the 'your code is ...' email in the outbox."""
    cur = db.execute(
        "INSERT INTO outbox (customer_id, dealer_id, channel, to_addr, subject, body, urgency, kind, status, created_at) "
        "VALUES (?, ?, 'email', ?, ?, ?, NULL, 'otp', 'recorded', ?)",
        (customer["id"], customer["dealer_id"], customer["email"],
         "Your CarCare Copilot code",
         f"Your CarCare Copilot verification code is {config.DEMO_OTP} (demo code). "
         "If you didn't ask for this, you can ignore this email.",
         _stamp(_now())),
    )
    notify.deliver(db, cur.lastrowid)


def seconds_locked(vin: str) -> int:
    """Seconds left on this VIN's lockout (0 = not locked)."""
    _, locked_until = _wrong_codes.get(vin, (0, None))
    if not locked_until:
        return 0
    return max(0, int((locked_until - _now()).total_seconds() + 0.999))


def _locked_error(seconds: int, message: str | None = None) -> HTTPException:
    minutes = max(1, round(seconds / 60))
    return HTTPException(
        429, message or f"Too many wrong codes. Try again in about {minutes} minute(s).",
        headers={"Retry-After": str(seconds)},
    )


def ensure_not_locked(vin: str) -> None:
    """Refuse while the VIN is locked. The lock lives on the server, so refreshing
    the page or starting the VIN lookup again does not clear it."""
    left = seconds_locked(vin)
    if left:
        raise _locked_error(left)


def check_code(db: sqlite3.Connection, vin: str, code: str) -> str:
    """Verify the code for this VIN and return a new session token."""
    now = _now()
    ensure_not_locked(vin)
    wrong, _ = _wrong_codes.get(vin, (0, None))

    customer = owner_of(db, vin)
    if customer is None:
        raise HTTPException(404, "No owner is registered for this VIN yet. Please sign up first.")

    if code.strip() != config.DEMO_OTP:
        wrong += 1
        if wrong >= MAX_WRONG_CODES:
            _wrong_codes[vin] = (0, now + LOCKOUT)
            raise _locked_error(int(LOCKOUT.total_seconds()),
                                "Too many wrong codes. This car is locked for 5 minutes.")
        _wrong_codes[vin] = (wrong, None)
        raise HTTPException(401, f"Wrong code. Try {config.DEMO_OTP} for the demo.")

    _wrong_codes.pop(vin, None)
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO sessions (token, vin, customer_id, created_at, expires_at) VALUES (?,?,?,?,?)",
        (token, vin, customer["id"], _stamp(now), _stamp(now + TOKEN_LIFETIME)),
    )
    return token


def require_owner(
    vin: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db=Depends(get_db),
) -> sqlite3.Row:
    """FastAPI dependency for private endpoints whose URL contains {vin}.

    Needs the header:  Authorization: Bearer <token>
    The token must be valid, not expired, and belong to this VIN.
    Returns the session row (vin, customer_id).
    """
    if credentials is None or not credentials.credentials:
        raise HTTPException(401, "Please verify ownership with the code first.")
    token = credentials.credentials.strip()
    session = db.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
    if session is None:
        raise HTTPException(401, "Your session is not valid. Please verify again.")
    if datetime.fromisoformat(session["expires_at"]) < _now():
        raise HTTPException(401, "Your session has expired. Please verify again.")
    if session["vin"] != vin.strip().upper():
        raise HTTPException(403, "This session is for a different car.")
    return session


def valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(email or ""))
