# CarCare Copilot: Backend

FastAPI + SQLite API for the customer app and the dealer console.

## Run it on your laptop

Needs Python 3.10 or newer.

```bash
cd backend
python -m venv .venv
# Windows:      .venv\Scripts\activate
# Mac / Linux:  source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # Windows: copy .env.example .env
uvicorn app.main:app --reload
```

- API: http://localhost:8000
- Interactive docs (try every endpoint in the browser): http://localhost:8000/docs
- Quick check: http://localhost:8000/api/health-check should return `{"status": "ok"}`

**Building a frontend?** Read [API.md](API.md): every endpoint with real example answers.
**Running the demo?** Follow [DEMO.md](DEMO.md).

## Claude (optional)

Ask Copilot and the warning-light photo reader use Claude. To switch them on, put your Claude API key in `.env` as
`ANTHROPIC_API_KEY=...` (never commit `.env`, never paste the key in chat).
Without it everything still works: Ask Copilot answers from simple rules and the 3 warning-light
samples work; only photo reading is off.

Free option: with no Claude key, set `GEMINI_API_KEY` instead (free from https://aistudio.google.com, no card).
Gemini then reads the photos and writes Techy's answers, under the same rules.

## Real email and SMS (optional)

Every message (login code, booking, "safe until", reminder) always shows in the on-screen outbox.
You can also have the ones for **your own** email and phone really sent. Made-up demo customers never get anything.
Put these in `backend/.env`, then restart the server and press **Reset demo** (so Sarah gets your email and phone):

```
DEMO_EMAIL=you@gmail.com
DEMO_PHONE=+91 98765 43210

# Email, free with Gmail: turn on 2-Step Verification, then make an app password
# at https://myaccount.google.com/apppasswords
SMTP_USER=you@gmail.com
SMTP_PASSWORD=the 16-letter app password

# SMS, Twilio free trial (it can only text numbers you verified in Twilio)
TWILIO_ACCOUNT_SID=AC...
TWILIO_AUTH_TOKEN=...
TWILIO_FROM=+1...            # the trial number Twilio gives you
```

Check http://localhost:8000/api/health-check: `"realMessages": {"email": true, "sms": true}` means it's on.
In the outbox, each message shows `sent`, or `failed` if it didn't go through (the demo carries on either way).


SQLite, stored in `data/carcare.db`. The file is created automatically when the
server starts, and is not committed to git. Delete it any time to start fresh.
All tables are described in `app/schema.sql`.

The first time the server starts, it loads the demo data from `app/seed.py`:
Sarah Miller's 2020 Honda Accord (VIN `1HGCV1F37LA012345`), Apex Honda and
Prime Honda, and about 90 days of past bookings, declines and deferral contracts.

To reset everything back to the starting demo state:

```bash
python -m app.seed
```

or, while the server is running, `POST /api/demo/reset` (the Reset Demo button).

## Tests

```bash
pytest -q
```

`tests/test_full_demo.py` runs the whole demo story start to finish. If it passes, the demo works.

## Endpoints

| Method | Path | Who | What |
|---|---|---|---|
| GET | `/api/health-check` | anyone | server + database status |
| GET | `/api/vehicle/{vin}` | anyone | public specs + recalls (live NHTSA, or saved copy), `hasOwner`, masked email |
| POST | `/api/auth/send-otp` | anyone | records "your code is 1234" in the outbox for the owner |
| POST | `/api/auth/verify-otp` | anyone | right code -> `token` (valid 2 hours, for this VIN only) |
| POST | `/api/auth/signup` | anyone | register the owner of a car with no owner yet |
| GET | `/api/vehicle/{vin}/owner` | owner (token) | owner profile, masked email/phone, service center, mileage |
| PUT | `/api/vehicle/{vin}/odometer` | owner (token) | owner enters current mileage (can't go down) |
| GET | `/api/service-centers` | anyone | list of dealerships |
| PUT | `/api/vehicle/{vin}/service-center` | owner (token) | change preferred service center (history kept) |
| GET | `/api/vehicle/{vin}/health` | owner (token) | health card: urgency, safety lock, cost of skipping, options |
| GET | `/api/vehicle/{vin}/items/{item_id}/options?budget=200` | owner (token) | budget-smart options with an honest pick |
| POST | `/api/vehicle/{vin}/items/{item_id}/decline` | owner (token) | "Not now": save the reason, create a "safe until" contract |
| GET | `/api/vehicle/{vin}/deferrals` | owner (token) | everything the owner has put off |
| DELETE | `/api/vehicle/{vin}/deferrals/{id}` | owner (token) | cancel a deferral |
| GET | `/api/vehicle/{vin}/slots` | owner (token) | free times at the chosen service center (next 7 open days) |
| POST | `/api/vehicle/{vin}/bookings` | owner (token) | book items into a slot; keeps "Not now" promises |
| GET | `/api/vehicle/{vin}/bookings` | owner (token) | the owner's bookings |
| DELETE | `/api/vehicle/{vin}/bookings/{id}` | owner (token) | cancel a booking |
| GET | `/api/vehicle/{vin}/outbox` | owner (token) | every email/SMS sent to the owner |
| POST | `/api/vehicle/{vin}/ask` | owner (token) | Ask Copilot: answers from this car's record only, with sources |
| GET | `/api/warning-lights` | anyone | the 20 warning lights we can explain |
| POST | `/api/warning-light` | anyone | explain a light from a sample id or a dashboard photo |
| GET | `/api/demo/clock` | public | the app's own date |
| POST | `/api/demo/simulate-time` | public | jump `{"days": 45}` ahead: promises expire, reminders sent |
| POST | `/api/demo/reset` | public | rebuild the demo with today's date (everyone logged out) |
| GET | `/api/dealer/stores` | dealer | options for the store switcher |
| GET | `/api/dealer/summary?store=apex` | dealer | big numbers: bookings, money recovered, honesty score |
| GET | `/api/dealer/bookings?store=apex` | dealer | booking inbox, upcoming first |
| GET | `/api/dealer/declines?store=apex` | dealer | why customers said "Not now" (for charts) |
| GET | `/api/dealer/honesty?store=apex` | dealer | honesty score |
| GET | `/api/dealer/promises?store=apex` | dealer | active "safe until" promises, soonest first |
| GET | `/api/dealer/roi-defaults?store=apex` | dealer | starting values for the ROI calculator |

**Private endpoints** need the header `Authorization: Bearer <token>`.
On http://localhost:8000/docs: run `verify-otp` with code `1234`, copy the token,
click **Authorize** at the top, paste it, then try the private endpoints.

Try Sarah's car: http://localhost:8000/api/vehicle/1HGCV1F37LA012345
(`"source": "live"` means it came from NHTSA just now; `"cached"` means our saved copy.)

## Run the tests

```bash
cd backend
pytest
```

## Folder layout

```
backend/
  app/
    main.py      # the FastAPI app and its endpoints
    config.py    # settings read from .env
    schema.sql   # every database table, with comments
    db.py        # opens the SQLite file and creates the tables
    seed.py      # demo data (Sarah, dealers, history)
    vin.py       # VIN check-digit validation
    nhtsa.py     # NHTSA VIN decoder + recalls, with saved-copy fallback
    privacy.py   # masks emails and phone numbers
    auth.py      # OTP codes, session tokens, the privacy lock
    schedule.py  # starting service items for a newly registered car
    health.py    # urgency rules + safety lock (calculated, never stored)
    health_card.py # builds the health card and budget options
    deferrals.py   # "Not now": declines and deferral contracts
    bookings.py    # time slots, booking, cancelling, outbox
    demo.py        # Simulate Time and Reset Demo
    dealer.py      # dealer console data (store = apex, prime or all)
    ai.py          # the one place that calls Claude (optional)
    copilot.py     # Ask Copilot: facts from the car's record, number check, rules fallback
    warning_lights.py # the 20 warning lights, samples and photo reading
  data/          # SQLite database file is created here (not committed)
  tests/         # automated tests
  .env.example   # copy to .env; never commit .env
```
