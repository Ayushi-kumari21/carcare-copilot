# CarCare Copilot API guide

For the customer app and the dealer console. Every example below is a real answer from the
demo data (Sarah's car, `1HGCV1F37LA012345`), shortened where marked `…`.

- **Base URL:** `http://localhost:8000` (the customer app reads `VITE_API_URL`)
- **Try it:** http://localhost:8000/docs
- **Money** is whole US dollars, **distance** is miles, **dates** are `YYYY-MM-DD`.
- **Errors** always look like `{"detail": "A sentence you can show the user."}`.
  Input mistakes (a missing field, wrong type) come back as `422` with a list in `detail`.

## Login in one minute

1. `POST /api/auth/verify-otp` with `{"vin": "...", "code": "1234"}` returns a `token`.
2. Send it on every private call: `Authorization: Bearer <token>`.
3. A token lasts 2 hours and only works for its own car. After **Reset Demo**, log in again.

| Code | Meaning |
|---|---|
| 401 | No token, wrong token, or expired: show the login screen |
| 403 | The token is for a different car |

---

## Public (no login)

### `GET /api/vehicle/{vin}`
Car specs and open recalls from NHTSA, plus whether the car already has an owner.
```json
{"vin": "1HGCV1F37LA012345", "year": 2020, "make": "Honda", "model": "Accord", "trim": "Sport",
 "engine": "1.5L Turbo I4", "bodyClass": "Sedan/Saloon", "plant": "Marysville, Ohio",
 "recalls": [{"campaign": "20V771000", "component": "ELECTRICAL SYSTEM:…",
              "headline": "A software error may cause …", "summary": "…", "remedy": "Dealers will update …"}],
 "hasOwner": true, "maskedEmail": "s***@example.com", "source": "cached", "fetchedAt": "…"}
```
Errors: `422` not a valid VIN (with a hint if a character looks mistyped), `404` NHTSA doesn't know it,
`503` NHTSA is down and we have no saved copy.

### `GET /api/service-centers`
```json
[{"id": "apex", "name": "Apex Honda", "address": "1200 Main St", "phone": "(555) 010-1200", "distance": "2.1 mi"},
 {"id": "prime", "name": "Prime Honda", "address": "88 Oak Ave", "phone": "(555) 010-8800", "distance": "4.6 mi"}]
```

---

## Auth

### `POST /api/auth/send-otp`
Body `{"vin": "1HGCV1F37LA012345"}` → `{"sentTo": "s***@example.com", "demoCode": "1234"}`

### `POST /api/auth/verify-otp`
Body `{"vin": "1HGCV1F37LA012345", "code": "1234"}` → `{"token": "gVq3…", "expiresAt": "2026-12-03T08:48:52"}`

Errors: `401` wrong code, `429` five wrong codes (locked for 5 minutes), `404` car has no owner yet.

### `POST /api/auth/signup` (new car, no owner yet)
Body `{"vin": "...", "name": "Ravi Shah", "email": "ravi@example.com", "phone": "+1 555 010 2222"}`.
`phone`, `odometer` and `dealerId` are optional (default service center: Apex Honda).
Returns `201` `{"maskedEmail": "r***@example.com", "otpSent": true, "demoCode": "1234"}`, then log in with verify-otp.

Errors: `409` the car already has an owner, `422` bad email or unknown service center.

---

## Private (owner only, needs the token)

### `GET /api/vehicle/{vin}/owner`
```json
{"name": "Sarah Miller", "email": "s***@example.com", "phone": "***-***-4821",
 "serviceCenter": {"id": "apex", "name": "Apex Honda"}, "odometer": 48230, "odometerEstimated": false}
```

### `PUT /api/vehicle/{vin}/odometer`
Body `{"odometer": 49000}`. `422` if a real reading would go down. The owner can fix a typo in their own last entry, down to the reading before it (until time moves on).

### `PUT /api/vehicle/{vin}/service-center`
Body `{"dealerId": "prime"}` → `{"serviceCenter": {"id": "prime", "name": "Prime Honda"}}`.
Prices on the health card follow the chosen service center, so re-fetch it afterwards.

### `GET /api/vehicle/{vin}/health`: the health card
```json
{"vin": "1HGCV1F37LA012345", "today": "2026-12-03",
 "owner": {"name": "Sarah Miller", "email": "s***@example.com", "phone": "***-***-4821"},
 "serviceCenter": {"id": "apex", "name": "Apex Honda"}, "odometer": 48230, "odometerEstimated": false,
 "summary": {"critical": 1, "high": 1, "medium": 1, "low": 2, "text": "1 critical · 1 high · 1 medium · 2 can wait"},
 "openRecalls": {"count": 5, "text": "5 free recall repairs available", "headlines": ["…"],
                 "items": [{"campaign": "20V771000", "component": "ELECTRICAL SYSTEM", "headline": "…",
                            "summary": "…", "remedy": "Dealers will update the software, free of charge."}, …],
                 "itemId": "recall", "minutes": 60, "price": 0,
                 "status": null},     // or {"type": "booked", "slot": "…", "bookingId": "BK1101"}
 "items": [ITEM, …],
 "costNote": "Sample prices for the prototype. …",
 "alerts": [{"itemId": "brakes", "name": "Front brake pads", "level": "critical", "tier": "Critical",
             "dueText": "About 100 miles left (about 4 days).", "channels": ["email", "sms"],
             "sentAt": "2026-12-03T09:00:00"}, …]}
```
Opening the health card also sends any urgency alerts the car is owed (once per item and level):
critical → email + SMS, high → email + SMS, medium → email, low → none. Booked or put-off items don't alert.
`alerts` lists the critical/high ones still open, most urgent first, for a banner.
`delivery: {"email": bool, "sms": bool}` says which messages really reach this owner (only your demo
contact, and only with Gmail / Twilio set up). Everything else is only shown in the Outbox. Simulate Time checks every car too.

Items come most urgent first. One `ITEM`:
```json
{"id": "brakes", "name": "Front brake pads", "icon": "🛑",
 "urgency": "critical", "safety": true, "locked": true,
 "lockReason": "Safety item due within 30 days: we never suggest waiting on it.",
 "canDefer": false,
 "finding": "Pads measured 3.1 mm at the last visit (replace at 3 mm, new pads are 10 mm).",
 "source": {"type": "measured", "label": "Measured at Apex Honda on Nov 15, 2026",
            "dealer": "Apex Honda", "date": "2026-11-15",
            "repairOrder": "RO-77172", "system": "Dealer system (DMS) · Sample data"},
 "why": "Worn pads increase stopping distance and can damage the rotors.",
 "milesLeft": 100, "daysLeft": 4, "dueText": "About 100 miles left (about 4 days).",
 "advice": "Replace now. This affects your safety, so we won't suggest waiting.",
 "status": null,
 "minutes": 90,
 "costNow": 289,
 "skipCost": {"1": {"min": 289, "max": 350, "risk": "Squealing; …"},
              "3": {"min": 520, "max": 680, "risk": "Metal-on-metal: …"},
              "6": {"min": 750, "max": 1100, "risk": "Rotors + calipers; …"}},
 "options": [{"id": "oem", "label": "OEM Honda pads", "partsType": "OEM", "price": 289,
              "warranty": "12 mo / 12k mi", "note": "Factory fit and feel.",
              "bestQuality": true, "lowestPrice": false, "tags": ["Best quality"]}, …],
 "priceRange": {"from": 169, "to": 289, "text": "From $169 to $289"}}
```
- `urgency`: `critical` · `high` · `medium` · `low` (show as Critical · Urgent · Plan soon · Safe to wait)
- **Show "Not now" only when `canDefer` is true.**
- `status`: `null`, `{"type": "deferred", "untilDate", "untilMiles", "contractId"}`
  or `{"type": "booked", "slot", "bookingId"}`
- `skipCost` drives the 1 / 3 / 6 month slider.
- `source.type`: `measured` (checked at a visit), `record` (from service history) or `estimate`
  (new car, guessed from mileage). Show `source.label` small under the finding.
- `source.repairOrder`: the repair order in the dealer system (DMS) the finding came from; one visit = one RO,
  so items checked together share it. `null` for estimates. Sample data in this prototype (see `app/dms.py`).

### `GET /api/vehicle/{vin}/items/{item_id}/options?budget=150`
Leave out `budget` to just list everything. With a budget:
```json
{"itemId": "battery", "name": "12V battery", "budget": 150, "locked": false, "canDefer": true,
 "priceRange": {"from": 140, "to": 210, "text": "From $140 to $210"},
 "options": [{"id": "oem", "price": 210, "withinBudget": false, "overBudgetBy": 60, "recommended": false, …},
             {"id": "value", "price": 140, "withinBudget": true, "overBudgetBy": 0, "recommended": true, …}],
 "recommendation": "Value battery fits your $150 budget. Honda OEM battery would cost $70 more."}
```

### `POST /api/vehicle/{vin}/items/{item_id}/decline`: "Not now"
Body `{"reason": "time"}`. Reasons: `cost` (Too costly), `trust` (Not sure it's needed), `time` (Bad timing).
```json
{"declineId": 61, "itemId": "tires", "reason": "time", "reasonLabel": "Bad timing",
 "fix": {"type": "quick_visit", "minutes": 20,
         "text": "Tire rotation takes about 20 minutes. Book a time that suits you before the date below."},
 "contract": {"id": 26, "itemId": "tires", "itemName": "Tire rotation", "reason": "time",
              "reasonLabel": "Bad timing", "safeUntilDate": "2026-12-23", "safeUntilMiles": 48670,
              "text": "Safe until Dec 23, 2026 or 48,670 mi, whichever comes first.",
              "status": "active", "serviceCenter": {"id": "apex", "name": "Apex Honda"}, "createdAt": "…"},
 "shortGrace": false,
 "message": "Safe until Dec 23, 2026 or 48,670 mi, whichever comes first. We'll remind you before then."}
```
`fix.type` is `cheaper_option` (with `option`), `evidence` (with `finding`, `why`) or `quick_visit`.
Errors: `409` locked safety item, or already put off / booked. `404` unknown item.

### `GET /api/vehicle/{vin}/deferrals`
List of `contract` objects (as above), active first.

### `DELETE /api/vehicle/{vin}/deferrals/{contract_id}`
Cancels it; returns the contract with `"status": "cancelled"`. `409` if it isn't active.

### `GET /api/vehicle/{vin}/slots`
Next 7 open days at the chosen service center, from tomorrow. Closed Sundays.
`slots` = free times you can book. `booked` = times already taken (show them greyed out, they can't be booked).
A few times each day are always taken by other customers, so the shop looks real.
```json
{"serviceCenter": {"id": "apex", "name": "Apex Honda", "address": "1200 Main St"},
 "days": [{"date": "2026-12-04", "label": "Fri, Dec 4",
           "slots": [{"id": "2026-12-04T08:00", "label": "Fri, Dec 4 · 8:00 AM"}, …],
           "booked": [{"id": "2026-12-04T10:30", "label": "Fri, Dec 4 · 10:30 AM"}, …]}, …]}
```

### `POST /api/vehicle/{vin}/bookings`
Body `{"slot": "2026-12-04T09:00", "items": [{"itemId": "brakes", "optionId": "after"}, {"itemId": "tires"}]}`.
Leave out `optionId` for the best-quality option. Prices always come from the dealer's price list.
Add `"pickup": true` for free pickup and drop-off at home: the driver comes 30 minutes before the slot, the
confirmation says so, and the booking has `"pickup": {"time": "8:30 AM", "text": "Free pickup from home at 8:30 AM"}`
(`null` without pickup). Urgent and critical alerts that still aren't booked get one follow-up after 48 hours.

To change a booking's time, send the same request with `"replaces": "BK1100"` (the booking to move). The new
booking is made and the old one cancelled in one step: if the new time fails, the old booking stays. The owner
gets one "Moved" email and text instead of a "Cancelled" one.
```json
{"id": "BK1100", "slot": "Fri, Dec 4 · 9:00 AM", "slotAt": "2026-12-04T09:00",
 "items": [{"itemId": "brakes", "name": "Front brake pads", "optionId": "after",
            "optionLabel": "Premium aftermarket", "price": 219},
           {"itemId": "tires", "name": "Tire rotation", "optionId": "oem",
            "optionLabel": "Rotation + balance", "price": 59}],
 "total": 278, "status": "confirmed", "source": "reminder", "afterDeferral": true,
 "serviceCenter": {"id": "apex", "name": "Apex Honda", "address": "1200 Main St"},
 "createdAt": "…", "promisesKept": 1}
```
`afterDeferral: true` means the customer came back for something they had put off.

**Free recall repairs:** add `{"itemId": "recall"}` to `items` (alone or with other work). It becomes one line,
`{"itemId": "recall", "name": "Safety recall repairs", "optionLabel": "5 open recalls · free", "price": 0}`,
takes about 60 minutes, and can only be booked once. After the visit (Simulate time past the slot) the car has no open recalls.
Errors: `409` slot just taken or item already booked, `422` bad slot / option / empty list, `404` unknown item.

### `GET /api/vehicle/{vin}/bookings`
List of bookings (same shape), upcoming first.

### `DELETE /api/vehicle/{vin}/bookings/{booking_id}`
Cancels it, frees the slot, and puts any kept promise back to active.

### `GET /api/vehicle/{vin}/outbox`
Every email and SMS for this owner, newest first. Show these on screen during the demo.
```json
[{"id": 3, "channel": "sms", "to": "+1 555 010 4821", "subject": null,
  "body": "CarCare: booked Fri, Dec 4 · 9:00 AM at Apex Honda. Total $278. Ref BK1100.",
  "urgency": "critical", "kind": "booking", "status": "recorded", "createdAt": "…"}]
```
`kind`: `otp`, `deferral`, `booking`, `reminder`. `status`: `recorded` = shown on screen only, `sent` = also really sent (email/SMS to your own demo contact, see README), `failed` = tried to send but it didn't go through (still shown on screen).
### `POST /api/vehicle/{vin}/ask`: Ask Copilot
Ask a question about your own car. The answer uses only this car's record (health card, recalls,
bookings, promises, prices at the owner's service center), and `sources` says which parts it used.
```json
// request
{"question": "Can I wait on my brakes?"}
// answer
{"question": "Can I wait on my brakes?",
 "answer": "Front brake pads: Pads measured 3.1 mm at the last visit (replace at 3 mm, new pads are 10 mm). About 100 miles left (about 4 days). Replace now. This affects your safety, so we won't suggest waiting. At Apex Honda it costs from $169 to $289.",
 "sources": [{"id": "item:brakes", "type": "item", "label": "Front brake pads"}],
 "outOfScope": false, "mode": "rules", "note": null}
```
- `mode`: `claude` (Claude wrote it) or `rules` (no API key, so simple rules answered). Same shape either way.
- Every number in a Claude answer is checked against the car's record. If one doesn't match, we show the rules answer and `note` says why.
- `outOfScope: true` = the question isn't about this car (show the answer as a gentle "I can't help with that").
- `sources[].type`: `car`, `item`, `recall`, `promise`, `booking`.
- Errors: 401 no token or wrong car, 422 empty question or over 500 characters.

---

## Warning lights (no login)

### `GET /api/warning-lights`
All 20 lights we can explain. The 3 samples (`check-engine`, `oil`, `tpms`) have an `img`.

### `POST /api/warning-light`
Send **either** a sample id **or** a photo.
```json
// request
{"sampleId": "check-engine"}
// or a photo (needs ANTHROPIC_API_KEY or GEMINI_API_KEY on the backend)
{"image": "data:image/jpeg;base64,/9j/4AAQ..."}
// answer
{"id": "check-engine", "name": "Check engine", "img": "/samples/check-engine.svg",
 "meaning": "The engine computer found a problem. Often minor (loose gas cap), sometimes serious.",
 "action": "If steady: book a check this week. If flashing: stop driving and call us.",
 "severity": "high", "costRange": {"min": 0, "max": 400, "text": "$0–$400 if a repair is needed"},
 "source": "sample", "confidence": null}
```
- For a photo, Claude can only pick a light from our list (or `"unknown"`), so the meaning, action and price always come from us. `source: "photo"`, `confidence`: high/medium/low.
- `id: "unknown"` = no known light found. Ask for a clearer photo.
- Errors: 404 unknown sample, 422 no sampleId/photo or wrong file type, 413 photo over 5 MB, 503 photo reading is off (no key) or Claude is unreachable. Show the samples then.

---

## Demo controls (no login)

### `GET /api/demo/clock`
`{"today": "2026-12-03", "label": "Dec 3, 2026", "daysAhead": 0, "updatedAt": "…"}`

### `POST /api/demo/simulate-time`
Body `{"days": 45}` (1 to 365, default 45). Cars drive, promises that ran out expire and send a
reminder, past bookings complete, other demo customers come back after their reminders.
```json
{"from": "2026-12-13", "today": "2027-01-17", "days": 35,
 "expired": [{"contractId": 26, "vin": "1HGCV1F37LA012345", "itemId": "tires", "customer": "Sarah Miller"}, …],
 "remindersSent": 5,
 "stillSafe": [],
 "bookingsCompleted": [], "otherCustomersCameBack": 5, "declinesLost": 11,
 "summary": "Moved to Jan 17, 2027. 5 promises expired, 5 reminders sent."}
```
That was the second jump of the demo story. After the first jump (10 days), Sarah's promise is still running:
`"stillSafe": [{"contractId": 26, "vin": "1HGCV1F37LA012345", "itemId": "tires", "customer": "Sarah Miller", "daysLeft": 10, "milesLeft": 220, "text": "Tire rotation: still safe for 10 more days."}, …]`

Filter `expired` and `stillSafe` by the VIN on screen. Re-fetch everything afterwards.

### `POST /api/demo/reset`
Rebuilds the demo dated today and logs everyone out.
`{"today": "2026-12-03", "message": "Demo reset. Everyone is logged out; log in again with code 1234."}`

---

## Dealer console (no login in the demo)

Every call takes `?store=apex`, `?store=prime` or `?store=all` (default `all`, "All Regional Stores").

### `GET /api/dealer/stores`
`[{"id": "apex", "name": "Apex Honda"}, {"id": "prime", "name": "Prime Honda"}, {"id": "all", "name": "All Regional Stores"}]`

### `GET /api/dealer/summary?store=apex`
```json
{"store": {"id": "apex", "name": "Apex Honda", "address": "1200 Main St"}, "today": "2026-12-03",
 "upcomingBookings": {"count": 3, "value": 575}, "completedLast30Days": {"count": 12, "value": 2334},
 "recoveredRevenue": 763, "recoverableRevenue": 2716, "lostRevenue": 1123,
 "declines": {"pending": 17, "recovered": 7, "lost": 8},
 "honesty": {"score": 43, "cameBack": 3, "didNotReturn": 4, "ended": 7, "active": 7,
             "text": "3 of 7 customers we told \"safe to wait\" came back (43%)."},
 "activePromises": 7}
```

### `GET /api/dealer/bookings?store=apex&status=all&limit=50`
Booking inbox, upcoming first. `status`: `all`, `confirmed`, `completed`, `cancelled`.
```json
[{"id": "BK1110", "customer": "Sarah Miller", "phone": "+1 555 010 4821", "vin": "1HGCV1F37LA012345",
  "car": "2020 Honda Accord", "items": ["Tire rotation (Rotation + balance)"],
  "slot": "Mon, Jan 18 · 8:00 AM", "slotAt": "2027-01-18T08:00", "total": 59,
  "status": "confirmed", "source": "reminder", "badge": "Came back after reminder",
  "serviceCenter": {"id": "apex", "name": "Apex Honda"}, "createdAt": "…"}]
```

### `GET /api/dealer/declines?store=all`
For the charts.
```json
{"store": {…}, "total": 60,
 "byReason": [{"reason": "cost", "label": "Too costly", "count": 25, "value": 3940, "percent": 42},
              {"reason": "trust", "label": "Not sure it's needed", "count": 20, "value": 2696, "percent": 33},
              {"reason": "time", "label": "Bad timing", "count": 15, "value": 1548, "percent": 25}],
 "byItem": [{"itemId": "oil", "name": "Engine oil & filter", "count": 12, "value": 1068, "recovered": 5}, …],
 "outcomes": {"pending": {"count": 27, "value": 4193}, "recovered": {…}, "lost": {…}},
 "recent": [{"id": 7, "customer": "Sofia Nguyen", "car": "2019 Honda Accord", "item": "Spark plugs",
             "reason": "trust", "reasonLabel": "Not sure it's needed", "value": 320,
             "outcome": "pending", "createdAt": "…"}, …]}
```

### `GET /api/dealer/honesty?store=apex`
The `honesty` object from the summary. Score = came back ÷ promises that ended
(converted ÷ (converted + expired)). Active promises aren't counted yet.

### `GET /api/dealer/promises?store=apex`
Active promises, soonest first.
```json
[{"contractId": 9, "customer": "Olivia Nguyen", "vin": "…", "car": "2020 Honda HR-V",
  "item": "Wheel alignment", "reason": "cost", "reasonLabel": "Too costly", "value": 130,
  "safeUntilDate": "2026-12-04", "safeUntilMiles": 49953, "daysLeft": 1,
  "text": "Safe until Dec 4, 2026 (1 day left).", "dueSoon": true}]
```

### `GET /api/dealer/roi-defaults?store=all`
Starting values for the ROI sliders.
```json
{"store": {…},
 "defaults": {"monthlyRepairOrders": 1200, "declineRatePercent": 38,
              "averageRepairValue": 210, "recoveryRatePercent": 38},
 "formula": "monthlyRepairOrders x 12 x declineRate x averageRepairValue x recoveryRate",
 "exampleAnnualAddedRevenue": 436666,
 "sources": {"monthlyRepairOrders": "assumption (typical mid-size dealer)", …}}
```


### Call today (advisor calls for critical alerts)
`GET /api/dealer/calls?store=apex|prime|all`: owners with a critical (safety) alert whose item still isn't booked
or put off, oldest alert first: `[{"alertId", "customer", "phone", "vin", "car", "item", "dueText", "alertSentAt",
"calledAt", "lastOutcome", "lastOutcomeLabel"}]`.
`POST /api/dealer/calls/{alertId}` with `{"outcome": "booked" | "call_back" | "no_answer" | "declined"}` logs the call.
`booked` books the item on the call (first free time, free pickup, confirmation in the Outbox); `booked` and `declined` take the owner off the list. The owner's health card banner shows
`advisorCall: {"status": "pending" | "missed" | "called", "text": "Your advisor at Apex Honda will call you today"}`.

### `GET /api/dealer/data-sources?store=all`
Where the app's data comes from, and the latest appointments sent to the dealer's scheduler (DMS).
Every booking, move and cancel is sent through `app/dms.py`; with the sample connector it is logged with status `sample`.
```json
{"sources": [{"id": "dms", "name": "Dealer system (DMS)", "mode": "sample", "modeText": "Sample data", "detail": "…"},
             {"id": "nhtsa", "mode": "live" | "cached", …}, {"id": "email", "mode": "live" | "outbox", …},
             {"id": "ai", "mode": "live" | "rules", "modeText": "Live · Gemini", …}],
 "sent": {"count": 7,
          "latest": [{"id": 7, "action": "create" | "move" | "cancel", "actionText": "New appointment",
                      "bookingId": "BK1101", "dealer": "Apex Honda", "status": "sample", "at": "…",
                      "record": {"appointmentId": "BK1101", "dealerId": "apex", "vin": "…", "customer": "Sarah Miller",
                                 "start": "2026-12-15T08:00", "jobs": [{"opCode": "BRK-FPAD", "itemId": "brakes",
                                 "option": "OEM Honda pads", "price": 289}], "estimateTotal": 289,
                                 "transport": "pickup", "source": "CarCare Copilot"}}]}}
```

