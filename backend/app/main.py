"""CarCare Copilot backend: the FastAPI app.

Run it from the backend/ folder with:
    uvicorn app.main:app --reload
Then open http://localhost:8000/docs to see and try every endpoint.
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.db import EXPECTED_TABLES, get_db, init_db, list_tables
from app.seed import seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI):
    # On startup: make sure the database file and all tables exist,
    # and load the demo data the first time.
    init_db()
    seed_if_empty()
    yield


app = FastAPI(
    title="CarCare Copilot API",
    description="Honest car-care advice for owners, and decline intelligence for dealers.",
    version="0.1.0",
    lifespan=lifespan,
)

# Let the React apps (customer app, dealer console) call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health-check", tags=["system"])
def health_check(db=Depends(get_db)):
    """Quick check that the server and database are working."""
    missing = sorted(EXPECTED_TABLES - list_tables(db))
    return {
        "status": "ok" if not missing else "degraded",
        "service": "carcare-copilot-backend",
        "database": "ok" if not missing else f"missing tables: {missing}",
    }
