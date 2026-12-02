// Screen 6: Booking. Pick a service center and slot -> confirmation + SMS/email in outbox.
import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { getServiceCenters, getSlots, createBooking } from '../api'
import { useApp } from '../AppState'
import { useHealth } from '../useHealth'
import { Card, Spinner, money } from '../components/ui'

export default function Booking() {
  const { state } = useLocation()
  const navigate = useNavigate()
  const { car, setBookings, sendMessage } = useApp()
  const { data } = useHealth()
  const [centers, setCenters] = useState([])
  const [centerId, setCenterId] = useState('apex')
  const [slots, setSlots] = useState([])
  const [slot, setSlot] = useState(null)
  const [confirmed, setConfirmed] = useState(null)

  useEffect(() => { getServiceCenters().then(setCenters) }, [])
  useEffect(() => { getSlots(centerId).then(setSlots) }, [centerId])

  if (!data || centers.length === 0) return <Spinner />

  const itemIds = state?.itemIds || data.items.map((i) => i.id)
  const items = data.items.filter((i) => itemIds.includes(i.id))
  const priceOf = (i) => (state?.optionId && itemIds.length === 1
    ? i.options.find((o) => o.id === state.optionId)?.price ?? i.costNow
    : i.costNow)
  const total = items.reduce((s, i) => s + priceOf(i), 0)
  const center = centers.find((c) => c.id === centerId)

  async function confirm() {
    const booking = await createBooking({ vin: car.vin, itemIds, optionId: state?.optionId || null, slot, centerId, center: center.name, total })
    setBookings((b) => [...b, booking])
    sendMessage('sms', data.owner.phone, `CarCare: Booked! ${center.name}, ${slot}. Ref ${booking.id}. Reply C to cancel.`)
    sendMessage('email', data.owner.email, `Booking ${booking.id} confirmed: ${items.map((i) => i.name).join(', ')} at ${center.name} on ${slot}. Estimated ${money(total)}.`)
    setConfirmed(booking)
  }

  if (confirmed) {
    return (
      <Card className="center">
        <div className="big">✅</div>
        <h2>You're booked!</h2>
        <p><b>{confirmed.slot}</b><br />{confirmed.center}</p>
        <p className="muted">Ref {confirmed.id} · Est. {money(confirmed.total)}</p>
        <p className="small">We sent a text and an email with the details.</p>
        <button className="btn full" onClick={() => navigate('/outbox')}>See messages</button>
        <button className="btn ghost full" onClick={() => navigate('/health')}>Back to my car</button>
      </Card>
    )
  }

  return (
    <>
      <button className="link back" onClick={() => navigate(-1)}>← Back</button>
      <h1>Book service</h1>
      <Card>
        <div className="label">What we'll do</div>
        {items.map((i) => (
          <div key={i.id} className="row between"><span>{i.icon} {i.name}</span><b>{money(priceOf(i))}</b></div>
        ))}
        <hr />
        <div className="row between"><b>Estimated total</b><b>{money(total)}</b></div>
      </Card>

      <Card>
        <div className="label">Service center</div>
        <select value={centerId} onChange={(e) => { setCenterId(e.target.value); setSlot(null) }}>
          {centers.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.distance}</option>)}
        </select>
        <p className="small muted">{center.address}</p>
      </Card>

      <Card>
        <div className="label">Pick a time</div>
        <div className="slots">
          {slots.map((s) => (
            <button key={s} className={'slot' + (slot === s ? ' selected' : '')} onClick={() => setSlot(s)}>{s}</button>
          ))}
        </div>
      </Card>

      <button className="btn full" disabled={!slot} onClick={confirm}>Confirm booking</button>
    </>
  )
}
