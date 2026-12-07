// Demo-only controls: jump the clock forward N days, or reset everything.
// Hidden until the car is unlocked, and folded into a small "Demo" button in the corner.
// Used to show the story: defer tires -> still safe -> time passes -> reminder -> book.
import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { getDemoClock, simulateTime, resetDemo } from '../api'
import { useApp } from '../AppState'

export default function DemoBar() {
  const { car, verified, reset, refreshAll, dataVersion, showToast } = useApp()
  const navigate = useNavigate()
  const onDealer = useLocation().pathname.startsWith('/dealer')
  const [clock, setClock] = useState(null)
  const [days, setDays] = useState(45)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState(false)

  useEffect(() => { getDemoClock().then(setClock).catch(() => {}) }, [dataVersion])

  async function simulate() {
    const n = Math.min(365, Math.max(1, Number(days) || 45))
    setBusy(true)
    try {
      const res = await simulateTime(n)
      // Only show what happened to this customer's car.
      const mine = (list) => list.filter((x) => !car || x.vin === car.vin)
      setResult({ days: n, expired: mine(res.expired), stillSafe: mine(res.stillSafe), summary: onDealer ? res.summary : null })
      refreshAll()
      showToast(`⏩ Moved ${n} days ahead`)
    } catch (e) { setResult({ error: e.message }) }
    setBusy(false)
  }

  async function doReset() {
    setBusy(true)
    try { await resetDemo() } catch { /* still log out locally */ }
    reset() // backend logs everyone out, so drop our token
    setResult(null)
    setOpen(false)
    refreshAll()
    showToast('🔄 Demo reset. Log in again with code 1234.')
    if (!onDealer) navigate('/')
    setBusy(false)
  }

  // Shown once a customer is unlocked, and always on the dealer console.
  if (!verified && !onDealer) return null

  if (!open) {
    return (
      <button className="demo-fab" onClick={() => setOpen(true)} title="Demo controls">
        🕒 Demo<span className="fab-date"> · {clock?.label || '…'}</span>
      </button>
    )
  }

  return (
    <div className="demo-panel">
      <div className="row between">
        <b>Demo controls</b>
        <button className="link small" onClick={() => setOpen(false)}>Hide</button>
      </div>
      <div className="demo-row">
        <span>Demo date: <b>{clock?.label || '…'}</b></span>
        <span className="demo-controls">
          <input type="number" min="1" max="365" value={days} onChange={(e) => setDays(e.target.value)} aria-label="Days" />
          <span>days</span>
          <button className="demo-btn" disabled={busy} onClick={simulate}>Simulate time ⏩</button>
          <button className="demo-btn ghost" disabled={busy} onClick={doReset}>Reset demo</button>
        </span>
      </div>
      {result && (
        <div className="demo-result">
          {result.error && <span className="error">{result.error}</span>}
          {!result.error && (
            <>
              <b>{result.days} days later:</b>{' '}
              {result.summary && <span>{result.summary} </span>}
              {!result.summary && result.expired.length === 0 && result.stillSafe.length === 0 && 'Nothing on hold for this car.'}
              {!result.summary && result.stillSafe.map((s) => <span key={s.contractId}>✅ {s.text} </span>)}
              {!result.summary && result.expired.length > 0 && <span>⏰ {result.expired.length === 1 ? 'A hold has' : `${result.expired.length} holds have`} ended. Reminder sent (see Outbox). </span>}
            </>
          )}
          <button className="link small" onClick={() => setResult(null)}>Dismiss</button>
        </div>
      )}
    </div>
  )
}
