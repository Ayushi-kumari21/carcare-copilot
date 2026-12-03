"""CarCare Copilot backend: the FastAPI app.

Run it from the backend/ folder with:
    uvicorn app.main:app --reload
Then open http://localhost:8000/docs to see and try every endpoint.
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app import nhtsa
from app.db import EXPECTED_TABLES, get_db, init_db, list_tables
from app.privacy import mask_email
from app.vin import is_valid_vin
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


# =========================================================
# Public layer: anyone can call these, no OTP needed.
# Only public NHTSA data leaves here, plus a masked email.
# =========================================================

@app.get("/api/vehicle/{vin}", tags=["public"])
def lookup_vehicle(vin: str, db=Depends(get_db)):
    """Public car specs and safety recalls for a VIN (live from NHTSA, or our saved copy)."""
    vin = vin.strip().upper()
    if len(vin) != 17 or any(c in "IOQ" for c in vin) or not vin.isalnum():
        raise HTTPException(422, "Not a valid VIN. A VIN has 17 letters and numbers, without I, O or Q.")
    if not is_valid_vin(vin):
        raise HTTPException(422, "This VIN looks mistyped (its check digit doesn't match). Please check it.")

    try:
        car, recalls, source = nhtsa.lookup(db, vin)
    except nhtsa.VinNotFound:
        raise HTTPException(404, "NHTSA doesn't recognise this VIN.")
    except nhtsa.NhtsaUnavailable:
        raise HTTPException(503, "Can't reach NHTSA right now, and we have no saved copy of this car. Try again shortly.")

    owner = None
    if car["customer_id"] is not None:
        owner = db.execute("SELECT email FROM customers WHERE id = ?", (car["customer_id"],)).fetchone()

    # Built field by field on purpose: nothing private (name, odometer, history) can slip in.
    return {
        "vin": car["vin"],
        "year": car["year"],
        "make": car["make"],
        "model": car["model"],
        "trim": car["trim"],
        "engine": car["engine"],
        "bodyClass": car["body_class"],
        "plant": car["plant"],
        "recalls": [
            {"campaign": r["campaign"], "component": r["component"],
             "headline": nhtsa.headline(r["summary"]),
             "summary": r["summary"], "remedy": r["remedy"]}
            for r in recalls
        ],
        "hasOwner": owner is not None,
        "maskedEmail": mask_email(owner["email"]) if owner else None,
        "source": source,
        "fetchedAt": car["nhtsa_fetched_at"],
    }
