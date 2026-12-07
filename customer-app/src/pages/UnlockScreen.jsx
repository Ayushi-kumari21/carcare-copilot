// Screen 2: Existing owner -> OTP to masked email. New car -> short signup, then OTP.
import { useEffect, useRef, useState } from 'react'
import { useNavigate, Navigate } from 'react-router-dom'
import { sendOtp, verifyOtp, signup } from '../api'
import { useApp } from '../AppState'
import { Card, Icon } from '../components/ui'

export default function UnlockScreen() {
  const { car, unlock, showToast } = useApp()
  const navigate = useNavigate()
  const [sentTo, setSentTo] = useState(null)      // masked email once a code is sent
  const [demoCode, setDemoCode] = useState('1234')
  const [code, setCode] = useState('')
  const [form, setForm] = useState({ name: '', email: '', phone: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const sentOnce = useRef(false)
  // OTP lockout (5 wrong codes). The server enforces it; this just shows the countdown.
  const [lockedUntil, setLockedUntil] = useState(0)
  const [now, setNow] = useState(Date.now())
  const secondsLeft = Math.max(0, Math.ceil((lockedUntil - now) / 1000))
  const locked = secondsLeft > 0

  useEffect(() => {
    if (!lockedUntil) return
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [lockedUntil])

  function lockFrom(err) {
    if (err.status !== 429) return false
    setLockedUntil(Date.now() + (err.retryAfter || 300) * 1000)
    setNow(Date.now()); setCode(''); setError('')
    return true
  }

  function sendCode() {
    setError('')
    return sendOtp(car.vin)
      .then((res) => { setSentTo(res.sentTo); setDemoCode(res.demoCode); setLockedUntil(0) })
      .catch((e) => { if (!lockFrom(e)) setError(e.message) })
  }

  // Existing owner: send the code as soon as this screen opens (only once).
  useEffect(() => {
    if (!car?.hasOwner || sentOnce.current) return
    sentOnce.current = true
    sendCode()
  }, [car]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!car) return <Navigate to="/" replace />

  async function submitOtp(e) {
    e.preventDefault(); setBusy(true); setError('')
    try {
      const { token } = await verifyOtp(car.vin, code)
      unlock(token)
      showToast('✅ Verified. Welcome back!')
      navigate('/health')
    } catch (err) {
      if (!lockFrom(err)) setError(err.message)
      setCode('')
    }
    setBusy(false)
  }

  async function submitSignup(e) {
    e.preventDefault()
    if (!form.name || !form.email.includes('@')) { setError('Please add your name and a valid email.'); return }
    setBusy(true); setError('')
    try {
      const res = await signup(car.vin, {
        name: form.name,
        email: form.email,
        phone: form.phone || undefined,
      })
      setSentTo(res.maskedEmail); setDemoCode(res.demoCode)
    } catch (err) {
      setError(err.status === 409 ? 'This car is already linked to a CarCare account. Go back and look it up again to sign in.' : err.message)
    }
    setBusy(false)
  }

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const showOtp = car.hasOwner || sentTo

  return (
    <div className="verify-page">
      <button className="link back" onClick={() => navigate('/')}>← Back</button>
      <h1>{showOtp ? 'Verify it’s you' : 'Create your CarCare account'}</h1>
      <p className="muted">{car.year} {car.make} {car.model} · <code>{car.vin}</code></p>

      {showOtp ? (
        <div className="split verify-layout">
        <Card className="verify-card">
          <div className="label">Enter your code</div>
          {locked ? (
            <p className="error">Too many wrong codes. For your security this car is locked.
              Try again in <b>{Math.floor(secondsLeft / 60)}:{String(secondsLeft % 60).padStart(2, '0')}</b>.</p>
          ) : lockedUntil ? (
            <p>The lock has ended. <button className="link" onClick={sendCode}>Send a new code</button></p>
          ) : (
            <p>{sentTo ? <>We sent a 4-digit code to <b>{sentTo}</b>.</> : 'Sending your code…'}</p>
          )}
          <form onSubmit={submitOtp}>
            <input
              className="otp" inputMode="numeric" maxLength={4} autoFocus
              value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
              placeholder="••••" disabled={locked || !!lockedUntil}
            />
            <button className="btn full" disabled={code.length !== 4 || busy || locked || !!lockedUntil}>
              {busy ? 'Checking…' : locked ? 'Locked' : 'Unlock'}
            </button>
          </form>
          <p className="hint">Demo code: <b>{demoCode}</b></p>
          {error && <p className="error">{error}</p>}
        </Card>
        <Card className="verify-why">
          <span className="verify-ic"><Icon name="lock" size={22} /></span>
          <h2>Why we ask for a code</h2>
          <p className="muted small">Your service history, prices and dealer options are private. The code proves this car is yours, so nobody else can see them.</p>
          <div className="label">What you unlock</div>
          <ul className="perks small">
            <li><Icon name="check" /> Your car's health score and what's due</li>
            <li><Icon name="note" /> Clear prices and options before you book</li>
            <li><Icon name="calendar" /> Booking at your service center in a few taps</li>
            <li><Icon name="clock" /> Reminders so nothing gets missed</li>
          </ul>
          <p className="small muted with-ic"><Icon name="lock" size={14} /> We never share your details.</p>
        </Card>
        </div>
      ) : (
        <Card>
          <p>Create your free account to see your car's service health.</p>
          <ul className="perks small">
            <li><Icon name="check" /> What's due now, and what can wait</li>
            <li><Icon name="note" /> Clear prices and options before you book</li>
            <li><Icon name="clock" /> Reminders so nothing gets missed</li>
          </ul>
          <form onSubmit={submitSignup} className="stack">
            <label className="field"><span>Full name</span>
              <input placeholder="Jane Doe" autoComplete="name" required value={form.name} onChange={set('name')} /></label>
            <label className="field"><span>Email</span>
              <input placeholder="you@example.com" type="email" autoComplete="email" required value={form.email} onChange={set('email')} /></label>
            <label className="field"><span>Phone <i className="muted">(optional, for text reminders)</i></span>
              <input placeholder="(555) 123-4567" type="tel" autoComplete="tel" value={form.phone} onChange={set('phone')} /></label>
            <button className="btn full" disabled={busy}>{busy ? 'Sending…' : 'Create account'}</button>
          </form>
          <p className="small muted center">We'll email you a 4-digit code to confirm it's you. We never share your details.</p>
          {error && <p className="error">{error}</p>}
        </Card>
      )}
    </div>
  )
}
