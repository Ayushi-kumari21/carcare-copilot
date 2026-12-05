# CarCare Copilot · Customer App

React + Vite app for the customer side (Sarah's view).

## Run it

```bash
cd customer-app
npm install
npm run dev
```

Start the backend first (see `backend/README.md`), then open http://localhost:5173 and click
**Load Sarah's Demo Car**. Demo OTP code: `1234`.

No backend? Create `customer-app/.env` with `VITE_USE_MOCK=true` to use the fake data in
`src/mockData.js` (see `.env.example`). Restart `npm run dev` after changing `.env`.

## Screens

| Route | Screen | Private? |
|---|---|---|
| `/` | VIN lookup: public NHTSA specs + recalls | No |
| `/unlock` | OTP (known owner) or signup form (new VIN) | No |
| `/health` | Car health card, urgency colors, 🔒 safety items | Yes |
| `/item/:id` | Cost-of-skipping slider (1/3/6 mo), budget, option cards, "Not now" popup + deferral contract | Yes |
| `/book` | Service center + slot picker, confirmation | Yes |
| `/warning-light` | Photo upload + 3 sample warning lights | Yes |
| `/ask` | Ask Copilot: questions about this car, answered from its record | Yes |
| `/outbox` | SMS and emails "sent" during the demo | No |
| `/dealer` | Dealer console: store switcher, live booking inbox, decline charts, honesty score, promises, ROI calculator (refreshes every 5 s) | No (demo) |

Safety items have no "Not now" button and cannot be deferred.

## Where things live

- `src/mockData.js`: fake data for Sarah's car. Shapes should match the backend responses.
- `src/api.js`: every data call. Talks to the FastAPI backend at `VITE_API_URL` (default `http://localhost:8000`), or to fake data when `VITE_USE_MOCK=true`. The OTP token is sent as `Authorization: Bearer <token>`.
- `src/AppState.jsx`: shared state (current car and verified flag). Everything else lives on the backend.
- `src/components/DemoBar.jsx`: the Demo button (Simulate time, Reset demo). Shown after unlock and on the dealer console.
- `src/pages/DealerConsole.jsx`: the dealer console. Needs the real backend (no mock data).
- `src/index.css`: shared colors and components. Reuse the `:root` variables in the dealer console.
