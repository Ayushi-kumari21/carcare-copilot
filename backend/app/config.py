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
