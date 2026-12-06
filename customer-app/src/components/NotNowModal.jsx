// Screen 5: "Not now" popup.
// 1) Pick a reason. 2) The backend records the decline and returns a matching fix
// plus a deferral contract ("Safe until ..."). 3) Owner keeps the reminder, or books instead.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { declineReasons } from '../mockData'
import { useApp } from '../AppState'
import { declineItem, cancelDeferral } from '../api'

const FIX_TITLES = {
  cheaper_option: '💸 Here’s a cheaper way',
  evidence: '🔍 Here’s why it matters',
  quick_visit: '⏰ It’s quicker than you think',
}

export default function NotNowModal({ item, onClose, onChanged }) {
  const { car, showToast } = useApp()
  const navigate = useNavigate()
  const [result, setResult] = useState(null) // response from declineItem
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function pick(reason) {
    setBusy(true); setError('')
    try {
      const res = await declineItem(car.vin, item.id, reason)
      setResult(res)
      if (res.contract) showToast('⏸️ Reminder set. We will check in before it is due.')
      onChanged?.()
    } catch (err) { setError(err.message) }
    setBusy(false)
  }

  // Changed their mind: cancel the reminder and go to booking.
  async function bookInstead() {
    try { await cancelDeferral(car.vin, result.contract.id) } catch { /* already gone */ }
    const optionId = result.fix.type === 'cheaper_option' ? (result.fix.option?.id ?? result.fix.optionId) : undefined
    navigate('/book', { state: { itemIds: [item.id], optionId } })
  }

  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <button className="close" onClick={onClose}>✕</button>

        {!result && (
          <>
            <h2>No problem. What's holding you back?</h2>
            <div className="stack">
              {declineReasons.map((r) => (
                <button key={r.id} className="btn ghost full" disabled={busy} onClick={() => pick(r.id)}>{r.label}</button>
              ))}
            </div>
            {error && <p className="error">{error}</p>}
          </>
        )}

        {result && (
          <>
            <h2>{FIX_TITLES[result.fix.type] || 'Before you go'}</h2>
            <p>{result.fix.text}</p>

            <div className="contract">
              <div className="label">📝 Your deferral</div>
              <div className="row between"><span>Service</span><b>{result.contract.itemName}</b></div>
              <div className="row between"><span>Reason</span><b>{result.contract.reasonLabel}</b></div>
              <div className="row between"><span>Where</span><b>{result.contract.serviceCenter.name}</b></div>
              <p className="contract-text">{result.contract.text}</p>
            </div>
            <p className="small muted">{result.message.replace(result.contract.text, '').trim()} One text before the date. No spam.</p>

            <button className="btn full" onClick={bookInstead}>Book it instead</button>
            <button className="btn ghost full" onClick={() => navigate('/health')}>OK, remind me later</button>
          </>
        )}
      </div>
    </div>
  )
}
