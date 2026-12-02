// Screen 2: Existing owner -> OTP to masked email. New car -> short signup, then OTP.
import { useState } from 'react'
import { useNavigate, Navigate } from 'react-router-dom'
import { verifyOtp, signup } from '../api'
import { useApp } from '../AppState'
import { Card } from '../components/ui'

export default function UnlockScreen() {
  const { car, unlock, sendMessage } = useApp()
  const navigate = useNavigate()
  const [maskedEmail, setMaskedEmail] = useState(car?.maskedEmail || null)
  const [code, setCode] = useState('')
  const [form, setForm] = useState({ name: '', email: '', phone: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (!car) return <Navigate to="/" replace />

  async function submitOtp(e) {
    e.preventDefault(); setBusy(true); setError('')
    try {
      const { token } = await verifyOtp(car.vin, code)
      unlock(token)
      navigate('/health')
    } catch (err) { setError(err.message) }
    setBusy(false)
  }

  async function submitSignup(e) {
    e.preventDefault()
    if (!form.name || !form.email.includes('@')) { setError('Please add your name and a valid email.'); return }
    setBusy(true); setError('')
    const res = await signup(car.vin, form)
    sendMessage('email', res.maskedEmail, 'Your CarCare Copilot code is 1234.')
    setMaskedEmail(res.maskedEmail)
    setBusy(false)
  }

  return (
    <>
      <button className="link back" onClick={() => navigate('/')}>← Back</button>
      <h1>{maskedEmail ? 'Verify it’s you' : 'Add your car'}</h1>
      <p className="muted">{car.year} {car.make} {car.model} · <code>{car.vin}</code></p>

      {maskedEmail ? (
        <Card>
          <p>We sent a 4-digit code to <b>{maskedEmail}</b>.</p>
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
          <p className="hint">Demo code: <b>1234</b></p>
          {error && <p className="error">{error}</p>}
        </Card>
      ) : (
        <Card>
          <p>We don't have an owner for this car yet. Sign up in 20 seconds.</p>
          <form onSubmit={submitSignup} className="stack">
            <input placeholder="Full name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input placeholder="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            <input placeholder="Phone (optional)" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            <button className="btn full" disabled={busy}>{busy ? 'Sending…' : 'Send me a code'}</button>
          </form>
          {error && <p className="error">{error}</p>}
        </Card>
      )}
    </>
  )
}
