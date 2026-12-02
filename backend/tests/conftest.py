"""Test setup: every test run uses a fresh, throwaway database file."""
import os
import tempfile
from pathlib import Path

# Must be set before the app is imported, so config picks it up.
_tmp_dir = tempfile.mkdtemp(prefix="carcare-test-")
os.environ["DATABASE_PATH"] = str(Path(_tmp_dir) / "test.db")
