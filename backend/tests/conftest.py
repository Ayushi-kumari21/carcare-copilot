"""Test setup: every test run uses a fresh, throwaway database file."""
import os
import tempfile
from datetime import date
from pathlib import Path

import pytest

# Must be set before the app is imported, so config picks it up.
_tmp_dir = tempfile.mkdtemp(prefix="carcare-test-")
os.environ["DATABASE_PATH"] = str(Path(_tmp_dir) / "test.db")
os.environ.pop("DEMO_EMAIL", None)
# Tests never send real email/SMS, even if your .env has the settings.
for _k in ("SMTP_USER", "SMTP_PASSWORD", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"):
    os.environ[_k] = ""
os.environ.pop("DEMO_PHONE", None)
os.environ["ANTHROPIC_API_KEY"] = ""   # tests never call Claude; AI parts are mocked


@pytest.fixture
def client():
    """A test client on a freshly reset demo database."""
    from fastapi.testclient import TestClient

    from app import nhtsa
    from app.main import app
    from app.seed import reset

    nhtsa._last_failure = None

    reset(today=date(2026, 12, 2))
    with TestClient(app) as c:
        yield c
