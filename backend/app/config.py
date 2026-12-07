"""App settings, read from environment variables (or a local .env file)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # the backend/ folder
load_dotenv(BASE_DIR / ".env")

DATABASE_PATH = BASE_DIR / os.getenv("DATABASE_PATH", "data/carcare.db")
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174").split(",")
    if o.strip()
]
DEMO_OTP = os.getenv("DEMO_OTP", "1234")

# Claude (optional), for Ask Copilot and warning-light photos.
# Without a key, Ask Copilot uses simple rules and photo reading is off.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
AI_MODEL = os.getenv("AI_MODEL", "claude-opus-5-5")
# Free alternative: a Google Gemini key from aistudio.google.com. Used only when there is no Claude key.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip()

# Real email and SMS (optional). Messages always go to the on-screen outbox; with these set,
# messages to YOUR demo email/phone (DEMO_EMAIL / DEMO_PHONE) are also really sent.
# Nothing is ever sent to the made-up demo customers.
DEMO_EMAIL = os.getenv("DEMO_EMAIL", "").strip()
DEMO_PHONE = os.getenv("DEMO_PHONE", "").strip()
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").replace(" ", "")   # Gmail shows app passwords with spaces
EMAIL_FROM = os.getenv("EMAIL_FROM", "").strip() or SMTP_USER
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_FROM = os.getenv("TWILIO_FROM", "").strip()
