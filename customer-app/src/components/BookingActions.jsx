// "Change time" and "Cancel booking" for an upcoming booking.
// Change time: Book service opens with the same items; the server moves the booking when the new time is confirmed.
// Cancel asks once inline (no browser pop-up), then calls the backend, which also records a "cancelled" message.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useApp } from '../AppState'
import { getBookings, cancelBooking } from '../api'
import { Icon } from './ui'

export default function BookingActions({ bookingId, slot, onChanged, compact = false }) {
  const { car, showToast, refreshAll } = useApp()
  const navigate = useNavigate()
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function changeTime(e) {
    e?.stopPropagation()
    setError('')
    try {
      const b = (await getBookings(car.vin)).find((x) => x.id === bookingId)
      if (!b) throw new Error('Could not find this booking.')
      navigate('/book', { state: { itemIds: b.items.map((l) => l.itemId),
        // keep the options they chose, so moving the time never changes the price
        options: Object.fromEntries(b.items.filter((l) => l.optionId).map((l) => [l.itemId, l.optionId])), reschedule: { id: b.id, slot: b.slot }, pickup: !!b.pickup } })
    } catch (err) { setError(err.message) }
  }

  async function cancel(e) {
    e?.stopPropagation()
    setBusy(true); setError('')
    try {
      await cancelBooking(car.vin, bookingId)
      showToast('Booking cancelled. The confirmation is in your Outbox.')
      setAsking(false)
      refreshAll()
      onChanged?.()
    } catch (err) { setError(err.message) }
    setBusy(false)
  }

  return (
    <div className={'booking-actions' + (compact ? ' compact' : '')} onClick={(e) => e.stopPropagation()}>
      {asking ? (
        <div className="cancel-confirm">
          <span className="small">Cancel {slot ? <b>{slot}</b> : 'this booking'}?</span>
          <button className="btn danger small-btn" disabled={busy} onClick={cancel}>{busy ? 'Cancelling…' : 'Yes, cancel'}</button>
          <button className="btn ghost small-btn" disabled={busy} onClick={() => setAsking(false)}>Keep it</button>
        </div>
      ) : (
        <div className="row booking-btns">
          <button className="btn ghost small-btn" onClick={changeTime}><Icon name="calendar" size={15} /> Change time</button>
          <button className="btn ghost small-btn danger-ghost" onClick={(e) => { e.stopPropagation(); setAsking(true) }}>Cancel booking</button>
        </div>
      )}
      {error && <p className="error small">{error}</p>}
    </div>
  )
}
