// All data access goes through this file.
// Today it returns mock data. When the backend is ready, set USE_MOCK = false
// and the same functions will call the FastAPI endpoints instead.
import {
  publicCars, privateCars, DEMO_OTP, serviceCenters, warningLightSamples,
} from './mockData'

// Set VITE_USE_MOCK=true in customer-app/.env to use fake data without the backend.
const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'
const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const wait = (ms = 300) => new Promise((r) => setTimeout(r, ms))

function getToken() {
  return sessionStorage.getItem('otpToken')
}

async function http(path, options = {}) {
  let res
  try {
    res = await fetch(API_BASE + path, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}),
        ...options.headers,
      },
    })
  } catch {
    // Network error (server asleep, offline, or blocked): the browser only says "Failed to fetch".
    throw new Error("Can't reach the CarCare server. It may be waking up, so try again in a minute.")
  }
  if (!res.ok) {
    // Backend errors look like {"detail": "..."}; show that text to the user.
    let message = res.statusText || 'Something went wrong. Please try again.'
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) message = friendly(body.detail[0])
    } catch { /* not JSON */ }
    // Token gone (e.g. after Reset Demo): log out and start again from the VIN screen.
    if (res.status === 401 && getToken() && !path.startsWith('/api/auth/')) {
      sessionStorage.removeItem('otpToken')
      sessionStorage.removeItem('car')
      window.location.assign('/')
    }
    const err = new Error(message)
    err.status = res.status
    // 429 = OTP lockout: the server says how many seconds are left.
    err.retryAfter = Number(res.headers.get('Retry-After')) || 0
    throw err
  }
  return res.json()
}

// FastAPI's field errors ("Input should be less than or equal to 500000") in plain words.
function friendly(d) {
  const field = d.loc?.[d.loc.length - 1]
  if (field === 'odometer') return 'Enter your mileage as a whole number up to 500,000.'
  return d.msg.replace(/^Value error, /, '')
}

// ---------- Public ----------
export async function lookupVin(vin) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}`)
  await wait()
  const car = publicCars[vin.toUpperCase()]
  if (car) return car
  // Unknown VIN: pretend NHTSA decoded it, but no owner on file -> signup.
  return {
    vin: vin.toUpperCase(), year: 2019, make: 'Toyota', model: 'Camry', trim: 'LE',
    engine: '2.5L I4', bodyClass: 'Sedan', plant: '—', recalls: [], hasOwner: false,
  }
}

// ---------- Unlock ----------
// Sends the code to the owner's email (it also appears in the outbox).
export async function sendOtp(vin) {
  if (!USE_MOCK) return http('/api/auth/send-otp', { method: 'POST', body: JSON.stringify({ vin }) })
  await wait()
  const sentTo = publicCars[vin]?.maskedEmail || 's***@example.com'
  addMockMessage(vin, 'email', sentTo, 'Your CarCare Copilot code', `Your code is ${DEMO_OTP}.`, 'otp')
  return { sentTo, demoCode: DEMO_OTP }
}

// Returns { token, expiresAt }. 401 = wrong code, 429 = too many tries (locked 5 min).
export async function verifyOtp(vin, code) {
  if (!USE_MOCK) return http('/api/auth/verify-otp', { method: 'POST', body: JSON.stringify({ vin, code }) })
  await wait()
  if (code !== DEMO_OTP) throw new Error('Wrong code. Try 1234 for the demo.')
  return { token: 'demo-token-' + vin, expiresAt: new Date(Date.now() + 3600e3).toISOString() }
}

// form = { name, email, phone? }. Service center defaults to Apex Honda; change it in the app. 409 if the car already has an owner.
export async function signup(vin, form) {
  if (!USE_MOCK) return http('/api/auth/signup', { method: 'POST', body: JSON.stringify({ vin, ...form }) })
  await wait()
  const [user, domain] = form.email.split('@')
  const maskedEmail = `${user[0]}***@${domain}`
  addMockMessage(vin, 'email', maskedEmail, 'Your CarCare Copilot code', `Your code is ${DEMO_OTP}.`, 'otp')
  return { maskedEmail, otpSent: true, demoCode: DEMO_OTP }
}

// ---------- Private (needs OTP token) ----------
export async function getOwner(vin) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/owner`)
  await wait(100)
  const car = privateCars[vin] || privateCars[Object.keys(privateCars)[0]]
  const reading = mockOdometer[vin] || { odometer: car.odometer, odometerEstimated: vin !== Object.keys(privateCars)[0] }
  mockOdometer[vin] = reading
  const center = serviceCenters.find((c) => c.id === (mockCenter[vin] || 'apex'))
  return { ...car.owner, serviceCenter: { id: center.id, name: center.name }, ...reading }
}

// Mock-only memory of mileage readings and chosen service center, per VIN.
const mockOdometer = {}
const mockCenter = {}

// Mock-only: each service center has its own prices. mockData.js holds Apex Honda's.
const PRIME_PRICES = {
  brakes: { oem: 269, after: 205, value: 159 },
  oil: { oem: 79, after: 69 },
  tires: { oem: 49, value: 35 },
  cabin: { oem: 39, value: 25 },
}

// Returns the item with prices from the owner's chosen center. costNow = top option price.
function pricedItem(item, vin) {
  const list = (mockCenter[vin] === 'prime' && PRIME_PRICES[item.id]) || {}
  const options = item.options.map((o) => ({ ...o, price: list[o.id] ?? o.price }))
  return { ...item, options, costNow: Math.max(...options.map((o) => o.price)) }
}

// Owner changes their preferred service center ("apex" or "prime").
export async function updateServiceCenter(vin, dealerId) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/service-center`, { method: 'PUT', body: JSON.stringify({ dealerId }) })
  await wait(200)
  const center = serviceCenters.find((c) => c.id === dealerId)
  if (!center) { const err = new Error('Unknown service center.'); err.status = 422; throw err }
  mockCenter[vin] = dealerId
  return { serviceCenter: { id: center.id, name: center.name } }
}

// Owner enters the real mileage. 422 if a real reading would go down.
// After this, refetch the health card: the backend recalculates service items.
export async function updateOdometer(vin, odometer) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/odometer`, { method: 'PUT', body: JSON.stringify({ odometer }) })
  await wait(200)
  const prev = mockOdometer[vin]
  if (prev && !prev.odometerEstimated && odometer < prev.odometer) {
    const err = new Error(`Mileage can't go down. Your last reading was ${prev.odometer.toLocaleString()} mi.`)
    err.status = 422
    throw err
  }
  mockOdometer[vin] = { odometer, odometerEstimated: false }
  return mockOdometer[vin]
}

export async function getHealth(vin) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/health`)
  await wait()
  if (!getToken()) throw new Error('Not verified')
  const car = privateCars[vin] || privateCars[Object.keys(privateCars)[0]]
  const center = serviceCenters.find((c) => c.id === (mockCenter[vin] || 'apex'))
  const items = car.items.map((i) => {
    const p = pricedItem(i, vin)
    const d = (mockDeferrals[vin] || []).find((c) => c.itemId === i.id && c.status === 'active')
    const b = (mockBookings[vin] || []).find((x) => x.status === 'confirmed' && x.items.some((l) => l.itemId === i.id))
    const status = b ? { type: 'booked', slot: b.slot, bookingId: b.id }
      : d ? { type: 'deferred', untilDate: d.safeUntilDate, untilMiles: d.safeUntilMiles, contractId: d.id }
      : null
    return { ...p, priceRange: priceRangeOf(p), status }
  })
  return { ...car, serviceCenter: { id: center.id, name: center.name }, items }
}

// Mock helper: { from, to, text } across an item's options.
function priceRangeOf(item) {
  const prices = item.options.map((o) => o.price)
  const from = Math.min(...prices)
  const to = Math.max(...prices)
  return { from, to, text: from === to ? `$${from}` : `From $${from} to $${to}` }
}

// Options for one item within a budget. Each option gets withinBudget, overBudgetBy, recommended.
export async function getItemOptions(vin, itemId, budget) {
  const q = budget ? `?budget=${budget}` : ''
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/items/${itemId}/options${q}`)
  await wait(150)
  const car = privateCars[vin] || privateCars[Object.keys(privateCars)[0]]
  const item = pricedItem(car.items.find((i) => i.id === itemId), vin)
  // Best quality first (mock treats the most expensive as best quality).
  const sorted = [...item.options].sort((a, b) => b.price - a.price)
  const top = sorted[0]
  const cheapest = sorted[sorted.length - 1]
  const best = budget ? sorted.find((o) => o.price <= budget) : null
  const options = sorted.map((o) => {
    const bestQuality = o.id === top.id && sorted.length > 1
    const lowestPrice = o.id === cheapest.id && sorted.length > 1
    return {
      ...o,
      bestQuality,
      lowestPrice,
      tags: [bestQuality && 'Best quality', lowestPrice && 'Lowest price'].filter(Boolean),
      withinBudget: !budget || o.price <= budget,
      overBudgetBy: budget && o.price > budget ? o.price - budget : 0,
      recommended: best ? o.id === best.id : false,
    }
  })
  const priceRange = priceRangeOf(item)
  const recommendation = !budget
    ? `Prices start at $${priceRange.from}. Pick what suits you, or tell us your budget and we'll suggest the best fit.`
    : best ? `${best.label} fits your budget of $${budget}.`
    : `Nothing fits $${budget} yet. The cheapest safe option is ${cheapest.label} at $${cheapest.price}.`
  return { itemId, name: item.name, budget: budget || null, locked: item.locked, canDefer: item.canDefer, priceRange, recommendation, options }
}

export async function getServiceCenters() {
  if (!USE_MOCK) return http('/api/service-centers')
  await wait(100)
  return serviceCenters
}

// Warning-light answers come from the 3 local samples in mockData.js for now.
// Photo recognition is Member 3's part; swap this for their endpoint when it's ready.
export async function analyzeWarningLight(sampleId) {
  const local = () => warningLightSamples.find((s) => s.id === sampleId) || warningLightSamples[0]
  if (USE_MOCK) { await wait(800); return local() }
  // Use the backend when it has the endpoint; otherwise fall back to the built-in samples.
  try { return await http('/api/warning-light', { method: 'POST', body: JSON.stringify({ sampleId }) }) } catch { return local() }
}

// Photo upload: the backend reads it with Claude. Errors: 413 too big, 422 wrong type,
// 503 (or no endpoint yet) means photo reading is off, so the screen points to the samples.
export async function analyzeWarningLightPhoto(dataUrl) {
  if (USE_MOCK) { await wait(800); return { ...warningLightSamples[0], source: 'photo', confidence: 'medium' } }
  try {
    return await http('/api/warning-light', { method: 'POST', body: JSON.stringify({ image: dataUrl }) })
  } catch (e) {
    if (e.status === 413) throw new Error('That photo is too big (max 5 MB). Try a smaller one.')
    if (e.status === 422) throw new Error('Please upload a JPEG, PNG, WebP or GIF photo.')
    const off = new Error("Photo reading isn't available right now. Tap one of the samples instead.")
    off.unavailable = true
    throw off
  }
}

// ---------- Booking ----------
const mockBookings = {} // vin -> [booking]

// Next 7 open days (from tomorrow, closed Sundays) at the owner's service center.
// Returns { serviceCenter, days: [{ date, label, slots: [{ id, label }] }] }.
export async function getSlots(vin) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/slots`)
  await wait(150)
  const center = serviceCenters.find((c) => c.id === (mockCenter[vin] || 'apex'))
  const taken = new Set((mockBookings[vin] || []).filter((b) => b.status === 'confirmed').map((b) => b.slotAt))
  const days = []
  const d = mockToday()
  while (days.length < 7) {
    d.setDate(d.getDate() + 1)
    if (d.getDay() === 0) continue // closed Sundays
    const date = d.toISOString().slice(0, 10)
    const label = d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
    const slots = ['09:00', '11:30', '14:30', '16:00']
      .map((t) => ({ id: `${date}T${t}`, label: `${label} · ${fmtTime(t)}` }))
      .filter((s) => !taken.has(s.id))
    days.push({ date, label, slots })
  }
  return { serviceCenter: { id: center.id, name: center.name, address: center.address }, days }
}

function fmtTime(t) {
  const [h, m] = t.split(':').map(Number)
  return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`
}

// items = [{ itemId, optionId? }]. Backend prices everything from the dealer's price list.
// 409 if the slot was just taken or an item is already booked. Re-fetch the health card after.
// pickup = true for free pickup and drop-off at home (the driver comes 30 minutes before the slot).
// replaces: id of a booking to move to this new time (the server swaps them in one step)
export async function createBooking(vin, slot, items, pickup = false, replaces = null) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/bookings`, { method: 'POST', body: JSON.stringify({ slot, items, pickup, replaces }) })
  await wait(250)
  const old = replaces && (mockBookings[vin] || []).find((b) => b.id === replaces && b.status === 'confirmed')
  if (old) old.status = 'cancelled'
  const car = privateCars[vin] || privateCars[Object.keys(privateCars)[0]]
  const center = serviceCenters.find((c) => c.id === (mockCenter[vin] || 'apex'))
  const active = (mockBookings[vin] || []).filter((b) => b.status === 'confirmed')
  const conflict = (msg) => { const e = new Error(msg); e.status = 409; throw e }
  if (active.some((b) => b.slotAt === slot)) conflict('Sorry, that time was just taken. Please pick another.')
  const lines = items.map(({ itemId, optionId }) => {
    if (active.some((b) => b.items.some((i) => i.itemId === itemId))) conflict('One of these items is already booked.')
    const item = pricedItem(car.items.find((i) => i.id === itemId), vin)
    const opt = item.options.find((o) => o.id === optionId) || [...item.options].sort((a, b) => b.price - a.price)[0]
    return { itemId, name: item.name, optionId: opt.id, optionLabel: opt.label, price: opt.price }
  })
  // Booking something that was put off keeps that promise.
  let afterDeferral = false
  for (const c of mockDeferrals[vin] || []) {
    if (['active', 'expired'].includes(c.status) && items.some((i) => i.itemId === c.itemId)) { c.status = 'converted'; afterDeferral = true }
  }
  const [date, time] = slot.split('T')
  const slotLabel = `${new Date(date + 'T12:00').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })} · ${fmtTime(time)}`
  const booking = {
    id: 'BK' + (1100 + Object.values(mockBookings).flat().length),
    slot: slotLabel, slotAt: slot, items: lines, total: lines.reduce((s, l) => s + l.price, 0),
    status: 'confirmed', source: 'customer_app', afterDeferral,
    pickup: pickup ? { time: null, text: 'Free pickup from home' } : null,
    serviceCenter: { id: center.id, name: center.name }, createdAt: new Date().toISOString(),
  }
  mockBookings[vin] = [booking, ...(mockBookings[vin] || [])]
  addMockMessage(vin, 'sms', car.owner.phone, null, `CarCare: Booked! ${center.name}, ${slotLabel}. Ref ${booking.id}.`, 'booking')
  addMockMessage(vin, 'email', car.owner.email, `Booking ${booking.id} confirmed`,
    `${lines.map((l) => l.name).join(', ')} at ${center.name} on ${slotLabel}. Estimated $${booking.total}.`, 'booking')
  return booking
}

export async function getBookings(vin) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/bookings`)
  await wait(100)
  return [...(mockBookings[vin] || [])].sort((a, b) => a.slotAt.localeCompare(b.slotAt))
}

export async function cancelBooking(vin, id) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/bookings/${id}`, { method: 'DELETE' })
  await wait(150)
  const b = (mockBookings[vin] || []).find((x) => x.id === id)
  if (b) b.status = 'cancelled'
  return b
}

// ---------- Outbox (texts and emails the app "sent") ----------
const mockOutbox = {} // vin -> [message]

function addMockMessage(vin, channel, to, subject, body, kind) {
  const msg = { id: Date.now() + Math.random(), channel, to, subject, body, kind, status: 'recorded', createdAt: new Date().toISOString() }
  mockOutbox[vin] = [msg, ...(mockOutbox[vin] || [])]
}

// Newest first: [{ id, channel: 'sms'|'email', to, subject, body, kind, createdAt }]
export async function getOutbox(vin) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/outbox`)
  await wait(100)
  return mockOutbox[vin] || []
}

// ---------- Demo controls (public, no token) ----------
let mockDaysAhead = 0

// The demo's "today": real date plus however many days were simulated.
function mockToday() {
  const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() + mockDaysAhead)
  return d
}

export async function getDemoClock() {
  if (!USE_MOCK) return http('/api/demo/clock')
  return { today: mockToday().toISOString().slice(0, 10), label: fmtDate(mockToday()), daysAhead: mockDaysAhead }
}

// Jump the demo clock forward N days (1-365). Expired deferrals send a reminder (kind "reminder").
export async function simulateTime(days = 45) {
  if (!USE_MOCK) return http('/api/demo/simulate-time', { method: 'POST', body: JSON.stringify({ days }) })
  await wait(300)
  const from = mockToday().toISOString().slice(0, 10)
  mockDaysAhead += days
  const today = mockToday()
  const expired = []
  const stillSafe = []
  for (const [vin, list] of Object.entries(mockDeferrals)) {
    const car = privateCars[vin] || privateCars[Object.keys(privateCars)[0]]
    for (const c of list.filter((x) => x.status === 'active')) {
      const daysLeft = Math.round((new Date(c.safeUntilDate + 'T12:00') - today) / 86400e3)
      const base = { contractId: c.id, vin, itemId: c.itemId, customer: car.owner.name }
      if (daysLeft < 0) {
        c.status = 'expired'
        expired.push(base)
        addMockMessage(vin, 'sms', car.owner.phone, null,
          `CarCare: Your "${c.itemName}" hold ended. Book a time at ${c.serviceCenter.name} so it doesn't turn into a bigger repair.`, 'reminder')
      } else {
        stillSafe.push({ ...base, daysLeft, text: `${c.itemName}: still safe for ${daysLeft} more day${daysLeft === 1 ? '' : 's'}.` })
      }
    }
  }
  return {
    from, today: today.toISOString().slice(0, 10), days, expired, remindersSent: expired.length, stillSafe,
    summary: `Moved ${days} days ahead. ${expired.length} reminder(s) sent, ${stillSafe.length} still safe.`,
  }
}

// Rebuilds all demo data and logs everyone out (the app must drop its token).
export async function resetDemo() {
  if (!USE_MOCK) return http('/api/demo/reset', { method: 'POST' })
  for (const store of [mockBookings, mockDeferrals, mockOutbox, mockOdometer, mockCenter]) {
    for (const k of Object.keys(store)) delete store[k]
  }
  mockDaysAhead = 0
}

// ---------- "Not now" (decline + deferral contract) ----------
const REASON_LABELS = { cost: 'Too costly', trust: 'Not sure it’s needed', time: 'Bad timing' }
const mockDeferrals = {} // vin -> [contract]

// '2026-12-23' or a Date -> 'Dec 23, 2026'
export function fmtDate(d) {
  if (typeof d === 'string') d = new Date(d + 'T12:00')
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

// Owner says "Not now" with a reason ("cost" | "trust" | "time").
// Returns { fix: {type, text}, contract: {..., text}, shortGrace, message }.
// 409 for safety items or items already deferred/booked. Re-fetch the health card after.
export async function declineItem(vin, itemId, reason) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/items/${itemId}/decline`, { method: 'POST', body: JSON.stringify({ reason }) })
  await wait(250)
  const car = privateCars[vin] || privateCars[Object.keys(privateCars)[0]]
  const item = pricedItem(car.items.find((i) => i.id === itemId), vin)
  const conflict = (msg) => { const e = new Error(msg); e.status = 409; throw e }
  if (!item.canDefer) conflict('This is a safety item, so it can’t be deferred.')
  if ((mockDeferrals[vin] || []).some((c) => c.itemId === itemId && c.status === 'active')) conflict('This item is already deferred.')

  const shortGrace = item.milesLeft <= 0
  const days = shortGrace ? 14 : Math.max(item.daysLeft, 14)
  const miles = shortGrace ? 300 : Math.max(item.milesLeft, 300)
  const odo = mockOdometer[vin]?.odometer ?? car.odometer
  const until = mockToday(); until.setDate(until.getDate() + days)
  const center = serviceCenters.find((c) => c.id === (mockCenter[vin] || 'apex'))
  const cheapest = [...item.options].sort((a, b) => a.price - b.price)[0]

  const fixes = {
    cost: { type: 'cheaper_option', option: cheapest, text: `${cheapest.label} is $${cheapest.price}, the lowest price for this job. It's still a safe choice.` },
    trust: { type: 'evidence', text: `${item.finding} ${item.why}` },
    time: { type: 'quick_visit', text: `${item.name} is a quick job. Book a time that suits you before the date below.` },
  }
  const contract = {
    id: 'DF' + Math.floor(1000 + Math.random() * 9000),
    itemId, itemName: item.name, reason, reasonLabel: REASON_LABELS[reason],
    safeUntilDate: until.toISOString().slice(0, 10),
    safeUntilMiles: odo + miles,
    text: `Safe until ${fmtDate(until)} or ${(odo + miles).toLocaleString()} mi, whichever comes first.`,
    status: 'active',
    serviceCenter: { id: center.id, name: center.name },
    createdAt: new Date().toISOString(),
  }
  mockDeferrals[vin] = [contract, ...(mockDeferrals[vin] || [])]
  addMockMessage(vin, 'sms', '+1 ***-***-4821', null, `CarCare: "${item.name}" is on hold. ${contract.text} We'll remind you before then.`, 'deferral')
  return {
    declineId: 'DC' + contract.id.slice(2), itemId, reason, reasonLabel: REASON_LABELS[reason],
    fix: fixes[reason], contract, shortGrace,
    message: shortGrace ? 'This one is already overdue, so we can only hold it for a short time.' : 'Got it. We’ll remind you before it becomes a problem.',
  }
}

// All deferral contracts for this car, active ones first.
export async function getDeferrals(vin) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/deferrals`)
  await wait(100)
  const list = mockDeferrals[vin] || []
  return [...list].sort((a, b) => (a.status === 'active' ? -1 : 0) - (b.status === 'active' ? -1 : 0))
}

// Cancel an active deferral (e.g. the owner decides to book after all). 409 if not active.
export async function cancelDeferral(vin, id) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/deferrals/${id}`, { method: 'DELETE' })
  await wait(150)
  const c = (mockDeferrals[vin] || []).find((x) => x.id === id)
  if (!c || c.status !== 'active') { const e = new Error('This reminder is no longer active.'); e.status = 409; throw e }
  c.status = 'cancelled'
  return c
}

// ---------- Ask Copilot ----------
// Ask a question about this car. Answer: { question, answer, sources: [{ id, type, label }],
// outOfScope, mode: 'claude'|'rules', note }. sources[].type: car|item|recall|promise|booking;
// item ids look like "item:brakes". Errors: 401 no/wrong token, 422 empty or over 500 characters.
export async function askCopilot(vin, question) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/ask`, { method: 'POST', body: JSON.stringify({ question }) })
  await wait(700)
  // Mock: very simple rules. Find an item named in the question.
  const health = await getHealth(vin)
  const q = question.toLowerCase()
  const item = health.items.find((i) => q.includes(i.id) || i.name.toLowerCase().split(/\W+/).some((w) => w.length > 3 && q.includes(w)))
  if (!item) {
    return { question, answer: "I can only answer questions about your car's service: what's due, prices, recalls and your bookings.", sources: [], outOfScope: true, mode: 'rules', note: null }
  }
  const waitText = item.locked ? "This affects your safety, so we won't suggest waiting." : 'You can put this off for a while if you need to.'
  return {
    question, outOfScope: false, mode: 'rules', note: null,
    answer: `${item.name}: ${item.finding} ${waitText} It costs ${item.costNow ? `about $${item.costNow}` : 'nothing right now'}.`,
    sources: [{ id: `item:${item.id}`, type: 'item', label: item.name }],
  }
}

// ---------- Dealer console (no login in the demo) ----------
// store: "apex" | "prime" | "all". Needs the real backend (no mock data for the dealer side).
const dealer = (path, store) => {
  if (USE_MOCK) return Promise.reject(new Error('The dealer console needs the backend (set VITE_USE_MOCK=false).'))
  return http(`/api/dealer/${path}${path.includes('?') ? '&' : '?'}store=${store}`)
}
export const getDealerStores = () => (USE_MOCK ? Promise.resolve([]) : http('/api/dealer/stores'))
export const getDealerSummary = (store) => dealer('summary', store)
export const getDealerBookings = (store, status = 'all') => dealer(`bookings?status=${status}&limit=50`, store)
export const getDealerDeclines = (store) => dealer('declines', store)
export const getDealerPromises = (store) => dealer('promises', store)
export const getDealerRoiDefaults = (store) => dealer('roi-defaults', store)
// Call today: critical safety alerts the service advisor phones about. outcome: booked | call_back | no_answer | declined
export const getDealerCalls = (store) => dealer('calls', store)
// Where the data comes from (DMS sample data, NHTSA, email, AI) and the latest appointments sent to the DMS scheduler.
export const getDealerDataSources = (store) => dealer('data-sources', store)
export const logDealerCall = (alertId, outcome) =>
  http(`/api/dealer/calls/${alertId}`, { method: 'POST', body: JSON.stringify({ outcome }) })
