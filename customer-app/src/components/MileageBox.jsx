// Mileage tile on the health card. Owner can update it any time.
// If the backend only has an estimate, we nudge them to enter the real number.
import { useEffect, useState } from 'react'
import { getOwner, updateOdometer } from '../api'

export default function MileageBox({ vin, onUpdated }) {
  const [owner, setOwner] = useState(null)
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [checkJump, setCheckJump] = useState(null)   // a big jump waits for "Yes, save it"

  useEffect(() => { getOwner(vin).then(setOwner).catch(() => {}) }, [vin])

  async function save(e) {
    e.preventDefault()
    const n = Number(value)
    if (!n || n < 0 || !Number.isInteger(n)) { setError('Enter your mileage as a whole number.'); return }
    // Probably a typo (an extra digit): ask before saving.
    if (owner && !owner.odometerEstimated && n - owner.odometer > 5000 && checkJump !== n) {
      setCheckJump(n); setError(''); return
    }
    setBusy(true); setError(''); setCheckJump(null)
    try {
      const res = await updateOdometer(vin, n)
      setOwner({ ...owner, ...res })
      setEditing(false)
      onUpdated?.()
    } catch (err) { setError(err.message) }
    setBusy(false)
  }

  if (!owner) return <div><span>Odometer</span>…</div>

  if (editing) {
    return (
      <form className="mileage-edit" onSubmit={save}>
        <span>Odometer (mi)</span>
        <input type="number" min="0" autoFocus value={value} onChange={(e) => { setValue(e.target.value); setCheckJump(null) }} />
        <div className="row">
          <button className="btn small-btn" disabled={busy}>{busy ? '…' : 'Save'}</button>
          <button type="button" className="link small" onClick={() => { setEditing(false); setError(''); setCheckJump(null) }}>Cancel</button>
        </div>
        {checkJump && (
          <div className="small warn-jump">
            That's {(checkJump - owner.odometer).toLocaleString()} mi more than last time. Is {checkJump.toLocaleString()} mi right?
            <button className="btn small-btn" disabled={busy}>Yes, save it</button>
          </div>
        )}
        {error && <div className="error small">{error}</div>}
      </form>
    )
  }

  return (
    <div>
      <span>Odometer</span>
      {owner.odometerEstimated && '~'}{owner.odometer.toLocaleString()} mi
      <button className="link small mileage-link" onClick={() => { setValue(String(owner.odometer)); setEditing(true) }}>
        {owner.odometerEstimated ? 'Estimated · Update it' : 'Update'}
      </button>
    </div>
  )
}
