# CarCare Copilot

**Honest car-care advice that brings customers back to the dealer.**
A prototype for Tek-Qubit: Women of Impact 2026 by Team Synergy.

Most service advisors push every repair at once. Customers feel upsold, say "not now"
and never come back. CarCare Copilot tells the owner the truth: what is unsafe to skip,
what can safely wait and until when, and what waiting will cost. When the "safe until"
date comes, it reminds them. The dealer sees why people said no, how many came back, and
how much revenue honest advice recovers.

## Try it live

- **Customer app:** https://carcare-copilot.vercel.app
- **Dealer console:** https://carcare-copilot.vercel.app/dealer

Demo login: click **Use a demo VIN**, then **Unlock my car**, and enter the code **1234**.

The backend runs on a free server that sleeps when nobody uses it, so the first load can take up to a minute.
Demo data resets automatically now and then. Messages show in the in-app Outbox; real email is sent when you
run the app on your own computer (see Optional settings below).

## How to use it

Open the customer app and the dealer console in two browser tabs (or two windows side by side).

**Customer app (the car owner, Sarah)**
1. Click **Use a demo VIN**, then **Unlock my car**, and enter **1234**.
2. The health card shows what is due. Open **Front brake pads**: it is a safety item, so it is locked and "Not now" is not offered.
3. Open **Engine oil & filter**, move the slider to see what waiting costs, then tap **Not now**, pick a reason and get a "safe until" promise.
4. Open **Recalls** to see open safety recalls and book the free repair, or tap **Book now** to book what is due.
5. Tap the chat bubble (bottom right) and ask **Techy**, for example "Can I wait on my brakes?"
6. **Warning light** explains a dashboard light, and **Outbox** shows every email and text message the app created.

**Dealer console (the service director)**
1. Pick a store at the top (Apex Honda, Prime Honda or All Regional Stores).
2. **Call today** lists urgent safety items that are not booked yet. The **booking inbox** shows the booking Sarah just made.
3. See recovered and still recoverable revenue, the **advice honesty score**, promises to follow up, and why customers said "not now".
4. Move the **ROI calculator** sliders to estimate yearly added revenue for any dealership.

**Demo controls** (the Demo button, bottom left)
- **Simulate time** jumps ahead: promises expire, reminders are sent, and the dealer numbers update.
- **Reset demo** puts everything back to the start.

## What it does

**For the car owner**
- **VIN lookup:** public specs and open safety recalls from the NHTSA API, with a saved copy if NHTSA is down.
- **Privacy first:** personal data stays locked until the owner verifies with a one-time code sent by email. A new owner signs up with just name, email and phone.
- **Car health card:** every service item, colored by urgency (Fix now, Soon, Plan it, Can wait), with where each finding came from (measured, service record or estimate).
- **Safety lock:** safety items due soon (like worn brake pads) can never be put off.
- **Cost of skipping:** a 1 / 3 / 6 month slider shows what waiting will cost.
- **Budget options:** OEM and aftermarket choices with honest warranty trade-offs, and a clear note when an option is over budget.
- **"Not now" with a promise:** the owner says why (cost, trust or timing), gets a matching answer and a "safe until" date or mileage.
- **Safety recalls:** a recalls page explains each open recall in plain words and books the free repair in one tap.
- **Booking:** pick a day and time at the chosen service center. Times already taken are greyed out, and the app shows how long the visit will take.
- **Change service center:** switch dealers at any time and keep the car's history.
- **Techy, the chat assistant:** answers questions only from this car's own record, shows its sources, and never suggests waiting on a safety item.
- **Warning lights:** explains a dashboard light, how urgent it is, and the typical cost.
- **Messages:** booking confirmations and reminders are sent by real email to the demo contact, and every message also appears in the in-app Outbox.

**For the dealer** (open `/dealer`)
- Store switcher (Apex Honda, Prime Honda or all stores) and a live booking inbox.
- Why customers said "not now", what happened next, and the most declined work.
- Recovered revenue, still recoverable revenue, and an **honesty score**: how often "safe to wait" customers came back.
- Promises to follow up, with the ones due soon highlighted.
- An ROI calculator that estimates the yearly revenue honest advice can win back for any dealership.
- **Data sources:** where every number comes from (dealer system, NHTSA, email, AI), and each booking, move
  and cancel as the appointment record sent back to the dealer's scheduler.

**For the demo**
- **Simulate time** jumps ahead, expires promises, sends reminders and updates the dealer numbers. **Reset demo** starts fresh.

## Run it on your computer

You need Python 3.10+ and Node.js 20+. Use two terminals.

**1. Backend** (http://localhost:8000, API docs at /docs)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

**2. App** (http://localhost:5173)
```bash
cd customer-app
npm install
npm run dev
```

Open http://localhost:5173, click **Use a demo VIN**, then **Unlock my car**, and enter the demo code **1234**.
The dealer console is at http://localhost:5173/dealer.

### Optional settings

Copy `backend/.env.example` to `backend/.env`. The file is ignored by git, so keys never get committed.

- **Real email:** set `DEMO_EMAIL` to your own address and add a Gmail app password (`SMTP_USER`, `SMTP_PASSWORD`).
  If port 465 is blocked on your network, set `SMTP_PORT=587`. Restart the backend and press **Reset demo** after changing these.
- **Claude:** with `ANTHROPIC_API_KEY`, Techy and warning-light photo reading use Claude, and every number Claude writes is
  checked against the car's record. Without a key, Techy answers from built-in rules and the sample warning lights still work.
- **Gemini (free):** no Claude key? Set `GEMINI_API_KEY` (free from aistudio.google.com) and Gemini does the same job, with the same checks.

## How it's built

| Part | Tech |
|---|---|
| Backend | Python, FastAPI, SQLite, NHTSA vPIC and Recalls APIs, Gmail SMTP, Claude or Gemini (optional) |
| App | React, Vite (customer app and dealer console) |
| Hosting | Vercel (app), Render (backend) |
| Tests | pytest (backend), including a test that runs the whole demo story |

**Dealer system (DMS) connector.** Everything the app needs from the dealer's own system goes through one
module, [`backend/app/dms.py`](backend/app/dms.py): service history (each finding names its repair order),
the dealer's price list, and appointments sent back to the scheduler. We don't have access to Tekion's APIs,
so the connector runs on sample data shaped like DMS records, and the app labels it "sample DMS data".
Going live means one connector with the same functions that calls the DMS; nothing else changes.

More detail: [backend/README.md](backend/README.md) · [API guide](backend/API.md) · [Demo script](backend/DEMO.md) · [App](customer-app/README.md)

## Team Synergy

1. Ayushi Kumari
2. Dipti Shaw
3. Harshita Gupta
