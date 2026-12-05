# Demo script (backend side)

What happens on screen, and which call does it. Sarah's VIN: `1HGCV1F37LA012345`.

## Before you start
1. Start the backend: `uvicorn app.main:app --reload` (from the `backend` folder).
2. Press **Reset Demo** (`POST /api/demo/reset`). Everything is fresh and dated today.
3. Open the customer app and the dealer console. Dealer console on **Apex Honda**.

## The story (about 3 minutes)

| # | On screen | Call |
|---|---|---|
| 1 | Click "Load Sarah's demo car": specs + 5 recalls, email masked | `GET /api/vehicle/{vin}` |
| 2 | Enter code 1234 | `POST /api/auth/send-otp`, `POST /api/auth/verify-otp` |
| 3 | Health card: brakes **critical and locked**, no "Not now" button | `GET /api/vehicle/{vin}/health` |
| 4 | Brakes: move the 1/3/6 month slider ($289 now, up to $1,100 at 6 months) | (`skipCost` in the health card) |
| 5 | Brakes options, budget $200: "Value pads fits your $200 budget" | `GET …/items/brakes/options?budget=200` |
| 6 | Tires: "Not now", reason Bad timing: "Safe until …" | `POST …/items/tires/decline` |
| 7 | Simulate **10 days**: "still safe for 10 more days", no reminder | `POST /api/demo/simulate-time` `{"days": 10}` |
| 8 | Simulate **35 days**: promise expired, reminder appears in the outbox | `POST /api/demo/simulate-time` `{"days": 35}`, `GET …/outbox` |
| 9 | Tap the reminder, pick a slot, book tires | `GET …/slots`, `POST …/bookings` |
| 10 | Dealer console: Sarah in the inbox with "Came back after reminder", honesty score up | `GET /api/dealer/summary`, `/bookings`, `/honesty` |
| 11 | Decline chart and ROI calculator | `GET /api/dealer/declines`, `/roi-defaults` |
| Extra | Warning light: tap the check-engine sample (or upload a photo if Claude is on) | `POST /api/warning-light` |
| Extra | Ask Copilot: "Can I wait on my brakes?" answers with the source | `POST /api/vehicle/{vin}/ask` |

## Apex Honda's honesty score during the story
43% at the start → 60% after 10 days → 73% after 35 more → **80% after Sarah books**.

## If something goes wrong
- Anything looks odd: press **Reset Demo**, log in again with 1234, start over.
- "401" anywhere: the token is gone (after a reset). Log in again.
- Ask Copilot shows `mode: rules`: no Claude key or no internet. It still answers from the car's record.
- Photo upload says it can't read the photo: no Claude key or no internet. Use the 3 samples.
- No internet: the VIN lookup uses the saved copy of NHTSA's data (`"source": "cached"`).
