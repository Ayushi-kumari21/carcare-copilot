"""CarCare Copilot backend: the FastAPI app.

Run it from the backend/ folder with:
    uvicorn app.main:app --reload
Then open http://localhost:8000/docs to see and try every endpoint.
"""
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app import config
from app import ai, alerts, auth, bookings, notify, copilot, dealer, deferrals, demo, dms, health_card, nhtsa, warning_lights
from app.db import EXPECTED_TABLES, get_db, init_db, list_tables
from app.privacy import mask_email, mask_phone
from app.schedule import create_default_items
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
    version="1.0.0",
    lifespan=lifespan,
    openapi_tags=[
        {"name": "system", "description": "Is the server up?"},
        {"name": "public", "description": "No login: VIN lookup with recalls, service centers."},
        {"name": "auth", "description": "OTP login (demo code 1234) and sign-up. Returns a Bearer token."},
        {"name": "private", "description": "Owner only: click Authorize and paste the token first."},
        {"name": "demo", "description": "Demo controls: Simulate Time and Reset Demo."},
        {"name": "dealer", "description": "Dealer console data. store = apex, prime or all."},
    ],
)

# Let the React apps (customer app, dealer console) call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],   # the app reads it to show the lockout countdown
)


@app.get("/api/health-check", tags=["system"])
def health_check(db=Depends(get_db)):
    """Quick check that the server and database are working."""
    missing = sorted(EXPECTED_TABLES - list_tables(db))
    return {
        "status": "ok" if not missing else "degraded",
        "service": "carcare-copilot-backend",
        "database": "ok" if not missing else f"missing tables: {missing}",
        "realMessages": notify.status(),     # is real email / SMS switched on?
        "ai": ai.provider() or "off",        # which AI answers Techy: claude, gemini or off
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


# =========================================================
# Ownership check (OTP). Public endpoints that hand out a token.
# =========================================================

def _clean_vin(vin: str) -> str:
    vin = vin.strip().upper()
    if not is_valid_vin(vin):
        raise HTTPException(422, "Not a valid VIN.")
    return vin


class SendOtpIn(BaseModel):
    vin: str


class VerifyOtpIn(BaseModel):
    vin: str
    code: str


class SignupIn(BaseModel):
    vin: str
    name: str = Field(min_length=1, max_length=80)
    email: str
    phone: str | None = None
    # Optional: the owner can add/update mileage inside the app later (PUT /odometer).
    odometer: int | None = Field(default=None, ge=0, le=500_000)
    # Optional: preferred service center, changeable in the app later (PUT /service-center).
    dealerId: str | None = None          # defaults to Apex Honda


class ServiceCenterIn(BaseModel):
    dealerId: str


class OdometerIn(BaseModel):
    odometer: int = Field(ge=0, le=500_000)


@app.post("/api/auth/send-otp", tags=["auth"])
def send_otp(body: SendOtpIn, db=Depends(get_db)):
    """Send the verification code to the owner's email (recorded in the outbox)."""
    vin = _clean_vin(body.vin)
    customer = auth.owner_of(db, vin)
    if customer is None:
        raise HTTPException(404, "This car isn't set up on CarCare yet. Please create your profile first.")
    auth.ensure_not_locked(vin)   # no new code while the car is locked
    auth.record_otp_message(db, customer)
    return {"sentTo": mask_email(customer["email"]), "demoCode": config.DEMO_OTP}


@app.post("/api/auth/verify-otp", tags=["auth"])
def verify_otp(body: VerifyOtpIn, db=Depends(get_db)):
    """Check the code. Returns a token to send as 'Authorization: Bearer <token>'."""
    vin = _clean_vin(body.vin)
    token = auth.check_code(db, vin, body.code)
    expires = (datetime.now() + auth.TOKEN_LIFETIME).isoformat(timespec="seconds")
    return {"token": token, "expiresAt": expires}


@app.post("/api/auth/signup", tags=["auth"], status_code=201)
def signup(body: SignupIn, db=Depends(get_db)):
    """Register the owner of a car that has no owner yet, then send the code."""
    vin = _clean_vin(body.vin)
    if not auth.valid_email(body.email):
        raise HTTPException(422, "Please enter a valid email address.")
    dealer_id = body.dealerId or "apex"
    if db.execute("SELECT 1 FROM dealers WHERE id = ?", (dealer_id,)).fetchone() is None:
        raise HTTPException(422, "Unknown service center.")

    car = db.execute("SELECT * FROM vehicles WHERE vin = ?", (vin,)).fetchone()
    if car is None:
        # Not looked up yet: get its public specs from NHTSA first.
        try:
            nhtsa.lookup(db, vin)
        except nhtsa.VinNotFound:
            raise HTTPException(404, "NHTSA doesn't recognise this VIN.")
        except nhtsa.NhtsaUnavailable:
            raise HTTPException(503, "Can't reach NHTSA right now. Try again shortly.")
        car = db.execute("SELECT * FROM vehicles WHERE vin = ?", (vin,)).fetchone()
    if car["customer_id"] is not None:
        # Stops a stranger who read the VIN off the windshield from taking over the car.
        raise HTTPException(409, "This car is already set up on CarCare. Please sign in with the code we send.")

    odometer = body.odometer
    estimated = odometer is None
    if estimated:
        # Not given: estimate ~12,000 miles a year until the owner enters it in the app.
        today = date.fromisoformat(db.execute("SELECT today FROM app_clock").fetchone()["today"])
        odometer = max(0, (today.year - (car["year"] or today.year) + 1) * 12000)

    cur = db.execute(
        "INSERT INTO customers (name, email, phone, dealer_id, created_at) VALUES (?,?,?,?,?)",
        (body.name.strip(), body.email.strip(), (body.phone or "").strip() or None, dealer_id,
         datetime.now().isoformat(timespec="seconds")))
    db.execute("UPDATE vehicles SET customer_id = ?, odometer_mi = ?, odometer_estimated = ? WHERE vin = ?",
               (cur.lastrowid, odometer, int(estimated), vin))
    create_default_items(db, vin, odometer)
    customer = auth.owner_of(db, vin)
    auth.record_otp_message(db, customer)
    return {"maskedEmail": mask_email(customer["email"]), "otpSent": True, "demoCode": config.DEMO_OTP}


# =========================================================
# Private layer: needs a valid token for this VIN.
# =========================================================

@app.get("/api/vehicle/{vin}/owner", tags=["private"])
def owner_profile(vin: str, session=Depends(auth.require_owner), db=Depends(get_db)):
    """The verified owner's profile and preferred service center."""
    row = db.execute(
        """SELECT c.name, c.email, c.phone, d.id AS dealer_id, d.name AS dealer_name,
                  v.odometer_mi, v.odometer_estimated
           FROM vehicles v JOIN customers c ON c.id = v.customer_id JOIN dealers d ON d.id = c.dealer_id
           WHERE v.vin = ?""",
        (session["vin"],)).fetchone()
    return {
        "name": row["name"],
        "email": mask_email(row["email"]),
        "phone": mask_phone(row["phone"]),
        "serviceCenter": {"id": row["dealer_id"], "name": row["dealer_name"]},
        "odometer": row["odometer_mi"],
        "odometerEstimated": bool(row["odometer_estimated"]),
    }


@app.put("/api/vehicle/{vin}/odometer", tags=["private"])
def update_odometer(vin: str, body: OdometerIn, session=Depends(auth.require_owner), db=Depends(get_db)):
    """The owner enters their current mileage (from the dashboard)."""
    car = db.execute("SELECT odometer_mi, odometer_estimated, odometer_before FROM vehicles WHERE vin = ?",
                     (session["vin"],)).fetchone()
    was_estimated = bool(car["odometer_estimated"])
    # Real odometers never go backwards. A guessed one can be corrected either way, and the owner can
    # fix a typo in their own last entry (down to the reading before it).
    floor = car["odometer_before"] if car["odometer_before"] is not None else car["odometer_mi"]
    if not was_estimated and body.odometer < floor:
        raise HTTPException(422, f"Mileage can't go down. Your last reading was {floor:,} mi.")
    correcting = car["odometer_before"] is not None and body.odometer < car["odometer_mi"]
    before = car["odometer_before"] if correcting else (None if was_estimated else car["odometer_mi"])
    db.execute("UPDATE vehicles SET odometer_mi = ?, odometer_estimated = 0, odometer_before = ? WHERE vin = ?",
               (body.odometer, before, session["vin"]))
    if was_estimated:
        # Service items were guessed from the old estimate: redo them with the real mileage.
        db.execute("DELETE FROM vehicle_items WHERE vin = ?", (session["vin"],))
        create_default_items(db, session["vin"], body.odometer)
    return {"odometer": body.odometer, "odometerEstimated": False}



@app.get("/api/service-centers", tags=["public"])
def service_centers(db=Depends(get_db)):
    """All dealerships the customer can choose as their service center."""
    rows = db.execute("SELECT * FROM dealers ORDER BY distance_mi").fetchall()
    return [
        {"id": r["id"], "name": r["name"], "address": r["address"],
         "phone": r["phone"], "distance": f"{r['distance_mi']} mi"}
        for r in rows
    ]


@app.put("/api/vehicle/{vin}/service-center", tags=["private"])
def change_service_center(vin: str, body: ServiceCenterIn, session=Depends(auth.require_owner), db=Depends(get_db)):
    """The owner picks their preferred service center.

    This is the customer's choice, like picking a favourite store, so there is nothing to verify.
    Past bookings and declines keep the dealer where they happened, so history is preserved.
    """
    dealer = db.execute("SELECT id, name FROM dealers WHERE id = ?", (body.dealerId,)).fetchone()
    if dealer is None:
        raise HTTPException(422, "Unknown service center.")
    db.execute("UPDATE customers SET dealer_id = ? WHERE id = ?", (dealer["id"], session["customer_id"]))
    # Active "safe until" reminders now come from the new service center.
    db.execute("UPDATE deferral_contracts SET dealer_id = ? WHERE vin = ? AND status = 'active'",
               (dealer["id"], session["vin"]))
    return {"serviceCenter": {"id": dealer["id"], "name": dealer["name"]}}


@app.get("/api/vehicle/{vin}/health", tags=["private"])
def vehicle_health(vin: str, session=Depends(auth.require_owner), db=Depends(get_db)):
    """The car-health card: every service item with urgency, the safety lock,
    cost of skipping (1/3/6 months) and budget options. Also sends any urgency alerts the car
    is owed (email + SMS by urgency) and lists them in `alerts` for the banner."""
    card = health_card.build(db, session["vin"])
    alerts.send_due(db, session["vin"], card)
    card["alerts"] = alerts.recent(db, session["vin"], card)
    # Which messages really go out (the rest are only shown in the Outbox), so the app words it honestly.
    card["delivery"] = notify.really_sends(auth.owner_of(db, session["vin"]))
    return card


@app.get("/api/vehicle/{vin}/items/{item_id}/options", tags=["private"])
def item_budget_options(
    vin: str,
    item_id: str,
    budget: int | None = Query(default=None, ge=0, le=100_000, description="Budget cap in dollars"),
    session=Depends(auth.require_owner),
    db=Depends(get_db),
):
    """Budget-smart options for one item: which fit the budget, and an honest recommendation."""
    result = health_card.budget_options(db, session["vin"], item_id, budget)
    if result is None:
        raise HTTPException(404, "This car has no such service item.")
    return result


# ---------- Step 8: "Not now" -> decline + deferral contract ----------

class DeclineIn(BaseModel):
    reason: Literal["cost", "trust", "time"] = Field(
        description="cost = Too costly, trust = Not sure it's needed, time = Bad timing")


@app.post("/api/vehicle/{vin}/items/{item_id}/decline", status_code=201, tags=["private"])
def decline_item(vin: str, item_id: str, body: DeclineIn, session=Depends(auth.require_owner), db=Depends(get_db)):
    """Customer tapped "Not now": save why, create a "safe until" contract, and answer with a matching fix.
    Locked safety items are refused (409)."""
    try:
        return deferrals.decline(db, session["vin"], item_id, body.reason)
    except deferrals.DeferError as e:
        raise HTTPException(e.status, e.message)


@app.get("/api/vehicle/{vin}/deferrals", tags=["private"])
def list_deferrals(vin: str, session=Depends(auth.require_owner), db=Depends(get_db)):
    """Everything this car's owner has put off, active ones first."""
    return deferrals.list_contracts(db, session["vin"])


@app.delete("/api/vehicle/{vin}/deferrals/{contract_id}", tags=["private"])
def cancel_deferral(vin: str, contract_id: int, session=Depends(auth.require_owner), db=Depends(get_db)):
    """Customer changed their mind: cancel the contract, the item goes back to normal."""
    try:
        return deferrals.cancel(db, session["vin"], contract_id)
    except deferrals.DeferError as e:
        raise HTTPException(e.status, e.message)



# ---------- Step 9: one-tap booking and the outbox ----------

class BookingItemIn(BaseModel):
    itemId: str
    optionId: str | None = Field(default=None, description="e.g. 'oem', 'after', 'value'. Empty = best quality.")


class BookingIn(BaseModel):
    slot: str = Field(description="A slot id from GET /slots, e.g. 2026-12-04T09:00")
    items: list[BookingItemIn] = Field(min_length=1, max_length=10)
    pickup: bool = Field(default=False, description="Free pickup and drop-off at home (driver comes 30 min before).")
    replaces: str | None = Field(default=None, description="To change a booking's time: the id of the booking to move.")


def _booking_call(fn, *args):
    try:
        return fn(*args)
    except bookings.BookingError as e:
        raise HTTPException(e.status, e.message)


@app.get("/api/vehicle/{vin}/slots", tags=["private"])
def booking_slots(vin: str, session=Depends(auth.require_owner), db=Depends(get_db)):
    """Free times at the owner's service center for the next 7 open days (closed Sundays)."""
    return bookings.free_slots(db, session["vin"])


@app.post("/api/vehicle/{vin}/bookings", status_code=201, tags=["private"])
def create_booking(vin: str, body: BookingIn, session=Depends(auth.require_owner), db=Depends(get_db)):
    """Book items into a slot. Prices come from the dealer's price list. Items the owner had put off
    turn their promise into 'converted' (and the decline into 'recovered')."""
    return _booking_call(bookings.book, db, session["vin"], body.slot, [i.model_dump() for i in body.items],
                         body.pickup, body.replaces)


@app.get("/api/vehicle/{vin}/bookings", tags=["private"])
def list_bookings(vin: str, session=Depends(auth.require_owner), db=Depends(get_db)):
    """The owner's bookings, upcoming first."""
    return bookings.list_bookings(db, session["vin"])


@app.delete("/api/vehicle/{vin}/bookings/{booking_id}", tags=["private"])
def cancel_booking(vin: str, booking_id: str, session=Depends(auth.require_owner), db=Depends(get_db)):
    """Cancel a confirmed booking. Frees the slot and undoes 'came back'."""
    return _booking_call(bookings.cancel, db, session["vin"], booking_id)


@app.get("/api/vehicle/{vin}/outbox", tags=["private"])
def owner_outbox(vin: str, session=Depends(auth.require_owner), db=Depends(get_db)):
    """Every email and SMS sent to this owner, newest first (shown on screen in the demo)."""
    return bookings.outbox(db, session["vin"])



# ---------- Warning-light lookup (samples, or a photo read by Claude) ----------

class WarningLightIn(BaseModel):
    sampleId: str | None = Field(default=None, description="One of the sample lights, e.g. check-engine, oil, tpms")
    image: str | None = Field(default=None, max_length=7_500_000,
                              description="A dashboard photo as a data URL (data:image/jpeg;base64,...), max 5 MB")


@app.get("/api/warning-lights", tags=["public"])
def warning_light_catalog():
    """Every warning light we can explain, with meaning, what to do and a typical cost."""
    return warning_lights.catalog()


@app.post("/api/warning-light", tags=["public"])
def warning_light(body: WarningLightIn):
    """Explain a warning light: pick a sample, or send a photo (read by Claude, needs ANTHROPIC_API_KEY).
    Claude can only choose from our list, so the meaning, action and price always come from us."""
    try:
        return warning_lights.identify(body.sampleId, body.image)
    except warning_lights.LightError as e:
        raise HTTPException(e.status, e.message)


# ---------- Ask Copilot (Claude, with a simple-rules fallback) ----------

class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=500, examples=["Can I wait on my brakes?"])


@app.post("/api/vehicle/{vin}/ask", tags=["private"])
def ask_copilot(vin: str, body: AskIn, session=Depends(auth.require_owner), db=Depends(get_db)):
    """Ask Copilot about your own car. Answers only from this car's record and lists its sources.
    With ANTHROPIC_API_KEY set, Claude writes the answer (and every number is checked against the record);
    without it, simple rules answer."""
    return copilot.ask(db, session["vin"], body.question)


# ---------- Step 10: demo controls ----------

class SimulateIn(BaseModel):
    days: int = Field(default=45, ge=1, le=365)


@app.get("/api/demo/clock", tags=["demo"])
def demo_clock(db=Depends(get_db)):
    """The app's own date (moves with Simulate Time; real time is untouched)."""
    return demo.clock(db)


@app.post("/api/demo/simulate-time", tags=["demo"])
def simulate_time(body: SimulateIn = SimulateIn(), db=Depends(get_db)):
    """Jump N days ahead: cars drive, promises expire and send reminders, past bookings complete."""
    return demo.simulate(db, body.days)


@app.post("/api/demo/reset", tags=["demo"])
def reset_demo():
    """Put the whole demo back to the start, dated today. Everyone has to log in again."""
    return demo.reset_demo()



# ---------- Step 11: dealer console ----------

Store = Literal["apex", "prime", "all"]
STORE_HELP = "apex, prime, or all (All Regional Stores)"


@app.get("/api/dealer/stores", tags=["dealer"])
def dealer_stores(db=Depends(get_db)):
    """Options for the dealer switcher."""
    return dealer.stores(db)


@app.get("/api/dealer/summary", tags=["dealer"])
def dealer_summary(store: Store = Query(default="all", description=STORE_HELP), db=Depends(get_db)):
    """The big numbers: upcoming bookings, money recovered and recoverable, honesty score, active promises."""
    return dealer.summary(db, store)


@app.get("/api/dealer/bookings", tags=["dealer"])
def dealer_inbox(store: Store = Query(default="all", description=STORE_HELP),
                 status: Literal["all", "confirmed", "completed", "cancelled"] = "all",
                 limit: int = Query(default=50, ge=1, le=500), db=Depends(get_db)):
    """Booking inbox: upcoming first, then the most recent. Reminder comebacks carry a badge."""
    return dealer.inbox(db, store, status, limit)


@app.get("/api/dealer/declines", tags=["dealer"])
def dealer_declines(store: Store = Query(default="all", description=STORE_HELP), db=Depends(get_db)):
    """Why customers said "Not now": by reason, by item, outcomes, and the latest 10."""
    return dealer.declines(db, store)


@app.get("/api/dealer/honesty", tags=["dealer"])
def dealer_honesty(store: Store = Query(default="all", description=STORE_HELP), db=Depends(get_db)):
    """Of the "safe until" promises that ended, how many customers came back."""
    return dealer.honesty(db, store)


@app.get("/api/dealer/promises", tags=["dealer"])
def dealer_promises(store: Store = Query(default="all", description=STORE_HELP), db=Depends(get_db)):
    """Active "safe until" promises, soonest first (who gets a reminder next)."""
    return dealer.promises(db, store)


@app.get("/api/dealer/calls", tags=["dealer"])
def dealer_calls(store: Store = Query(default="all", description=STORE_HELP), db=Depends(get_db)):
    """Call today: owners with a critical safety alert that still isn't booked. The advisor phones them."""
    return dealer.call_list(db, store)


class CallIn(BaseModel):
    outcome: Literal["booked", "call_back", "no_answer", "declined"]


@app.post("/api/dealer/calls/{alert_id}", tags=["dealer"])
def dealer_record_call(alert_id: int, body: CallIn, db=Depends(get_db)):
    """Log the advisor's call. 'booked' books the item on the call (first free time, free pickup) and, like
    'declined', takes the owner off the list; the others keep them on it."""
    result = _booking_call(dealer.record_call, db, alert_id, body.outcome)
    if result is None:
        raise HTTPException(404, "No critical alert with that id.")
    return result


@app.get("/api/dealer/roi-defaults", tags=["dealer"])
def dealer_roi(store: Store = Query(default="all", description=STORE_HELP), db=Depends(get_db)):
    """Starting values for the ROI calculator sliders."""
    return dealer.roi_defaults(db, store)


@app.get("/api/dealer/data-sources", tags=["dealer"])
def dealer_data_sources(store: Store = Query(default="all", description=STORE_HELP), db=Depends(get_db)):
    """Where the app's data comes from (DMS, NHTSA, email, AI), and the latest appointments
    sent to the dealer's scheduler. The DMS connector uses sample data in this prototype."""
    return dms.sources(db, store)
