// Screen 2: Existing owner -> OTP to masked email. New car -> short signup, then OTP.
import { useEffect, useRef, useState } from 'react'
import { useNavigate, Navigate } from 'react-router-dom'
import { sendOtp, verifyOtp, signup } from '../api'
import { useApp } from '../AppState'
import { Card } from '../components/ui'

export default function UnlockScreen() {
  const { car, unlock } = useApp()
  const navigate = useNavigate()
  const [sentTo, setSentTo] = useState(null)      // masked email once a code is sent
  const [demoCode, setDemoCode] = useState('1234')
  const [code, setCode] = useState('')
  const [form, setForm] = useState({ name: '', email: '', phone: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const sentOnce = useRef(false)

  // Existing owner: send the code as soon as this screen opens (only once).
  useEffect(() => {
    if (!car?.hasOwner || sentOnce.current) return
    sentOnce.current = true
    sendOtp(car.vin)
      .then((res) => {
        setSentTo(res.sentTo); setDemoCode(res.demoCode)
      })
      .catch((e) => setError(e.message))
  }, [car])

  if (!car) return <Navigate to="/" replace />

  async function submitOtp(e) {
    e.preventDefault(); setBusy(true); setError('')
    try {
      const { token } = await verifyOtp(car.vin, code)
      unlock(token)
      navigate('/health')
    } catch (err) {
      setError(err.status === 429 ? 'Too many wrong tries. Please wait 5 minutes.' : err.message)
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
      setError(err.status === 409 ? 'This car already has an owner. Go back and look it up again.' : err.message)
    }
    setBusy(false)
  }

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const showOtp = car.hasOwner || sentTo

  return (
    <>
      <button className="link back" onClick={() => navigate('/')}>← Back</button>
      <h1>{showOtp ? 'Verify it’s you' : 'Add your car'}</h1>
      <p className="muted">{car.year} {car.make} {car.model} · <code>{car.vin}</code></p>

      {showOtp ? (
        <Card>
          <p>{sentTo ? <>We sent a 4-digit code to <b>{sentTo}</b>.</> : 'Sending your code…'}</p>
          <form onSubmit={submitOtp}>
            <input
              className="otp" inputMode="numeric" maxLength={4} autoFocus
              value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
              placeholder="••••"
            />
            <button className="btn full" disabled={code.length !== 4 || busy}>
              {busy ? 'Checking…' : 'Unlock'}
            </button>
          </form>
          <p className="hint">Demo code: <b>{demoCode}</b></p>
          {error && <p className="error">{error}</p>}
        </Card>
      ) : (
        <Card>
          <p>We don't have an owner for this car yet. Sign up in 20 seconds.</p>
          <form onSubmit={submitSignup} className="stack">
            <input placeholder="Full name" value={form.name} onChange={set('name')} />
            <input placeholder="Email" type="email" value={form.email} onChange={set('email')} />
            <input placeholder="Phone (optional)" value={form.phone} onChange={set('phone')} />
            <button className="btn full" disabled={busy}>{busy ? 'Sending…' : 'Send me a code'}</button>
          </form>
          {error && <p className="error">{error}</p>}
        </Card>
      )}
    </>
  )
}
