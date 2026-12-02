// All data access goes through this file.
// Today it returns mock data. When the backend is ready, set USE_MOCK = false
// and the same functions will call the FastAPI endpoints instead.
import {
  publicCars, privateCars, DEMO_OTP, serviceCenters, slots, warningLightSamples,
} from './mockData'

const USE_MOCK = true
const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const wait = (ms = 300) => new Promise((r) => setTimeout(r, ms))

function getToken() {
  return sessionStorage.getItem('otpToken')
}

async function http(path, options = {}) {
  const res = await fetch(API_BASE + path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}),
      ...options.headers,
    },
  })
  if (!res.ok) throw new Error((await res.text()) || res.statusText)
  return res.json()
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
export async function verifyOtp(vin, code) {
  if (!USE_MOCK) return http('/api/auth/verify-otp', { method: 'POST', body: JSON.stringify({ vin, code }) })
  await wait()
  if (code !== DEMO_OTP) throw new Error('Wrong code. Try 1234 for the demo.')
  return { token: 'demo-token-' + vin }
}

export async function signup(vin, form) {
  if (!USE_MOCK) return http('/api/auth/signup', { method: 'POST', body: JSON.stringify({ vin, ...form }) })
  await wait()
  const [user, domain] = form.email.split('@')
  return { maskedEmail: `${user[0]}***@${domain}` }
}

// ---------- Private (needs OTP token) ----------
export async function getHealth(vin) {
  if (!USE_MOCK) return http(`/api/vehicle/${vin}/health`)
  await wait()
  if (!getToken()) throw new Error('Not verified')
  return privateCars[vin] || privateCars[Object.keys(privateCars)[0]]
}

export async function getServiceCenters() {
  if (!USE_MOCK) return http('/api/service-centers')
  await wait(100)
  return serviceCenters
}

export async function getSlots(centerId) {
  if (!USE_MOCK) return http(`/api/service-centers/${centerId}/slots`)
  await wait(100)
  return slots
}

export async function analyzeWarningLight(sampleId) {
  if (!USE_MOCK) return http('/api/warning-light', { method: 'POST', body: JSON.stringify({ sampleId }) })
  await wait(800)
  return warningLightSamples.find((s) => s.id === sampleId) || warningLightSamples[0]
}

// ---------- Writes the dealer console needs to see ----------
// In mock mode these just succeed; the app also keeps a local copy for the UI.
export async function createBooking(booking) {
  if (!USE_MOCK) return http('/api/bookings', { method: 'POST', body: JSON.stringify(booking) })
  await wait(150)
  return { ...booking, id: 'BK' + Math.floor(1000 + Math.random() * 9000) }
}

// Saying "Not now" with a reason; with deferred=true it also creates the deferral contract.
export async function createDecline(decline) {
  if (!USE_MOCK) return http('/api/declines', { method: 'POST', body: JSON.stringify(decline) })
  await wait(150)
  return decline
}

export async function getOutbox() {
  if (!USE_MOCK) return http('/api/outbox')
  return null // mock mode: the outbox lives in AppState
}

export async function resetDemo() {
  if (!USE_MOCK) return http('/api/demo/reset', { method: 'POST' })
}
