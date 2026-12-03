# CarCare Copilot · Customer App

React + Vite app for the customer side (Sarah's view).

## Run it

```bash
cd customer-app
npm install
npm run dev
```

Open http://localhost:5173 and click **Load Sarah's Demo Car**. Demo OTP code: `1234`.

## Screens

| Route | Screen | Private? |
|---|---|---|
| `/` | VIN lookup: public NHTSA specs + recalls | No |
| `/unlock` | OTP (known owner) or signup form (new VIN) | No |
| `/health` | Car health card, urgency colors, 🔒 safety items | Yes |
| `/item/:id` | Cost-of-skipping slider (1/3/6 mo), budget, option cards, "Not now" popup + deferral contract | Yes |
| `/book` | Service center + slot picker, confirmation | Yes |
| `/warning-light` | Photo upload + 3 sample warning lights | Yes |
| `/outbox` | SMS and emails "sent" during the demo | No |

Safety items have no "Not now" button and cannot be deferred.

## Where things live

- `src/mockData.js`: fake data for Sarah's car. Shapes should match the backend responses.
- `src/api.js`: every data call. Set `USE_MOCK = false` (and `VITE_API_URL`) to switch to the FastAPI backend. The OTP token is sent as `Authorization: Bearer <token>`.
- `src/AppState.jsx`: shared state (current car, verified flag, bookings, deferrals, outbox).
- `src/index.css`: shared colors and components. Reuse the `:root` variables in the dealer console.
