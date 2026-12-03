// Screen 6: Booking. Pick a day and time at your service center (or change center) -> confirmation.
// The backend prices the job and sends the confirmation text + email (see Outbox).
import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { getServiceCenters, getSlots, createBooking, updateServiceCenter } from '../api'
import { useApp } from '../AppState'
import { useHealth } from '../useHealth'
import { Card, Spinner, money } from '../components/ui'

export default function Booking() {
  const { state } = useLocation()
  const navigate = useNavigate()
  const { car } = useApp()
  const { data, reload } = useHealth()
  const [centers, setCenters] = useState([])
  const [schedule, setSchedule] = useState(null) // { serviceCenter, days: [{ date, label, slots }] }
  const [dayIdx, setDayIdx] = useState(0)
  const [slot, setSlot] = useState(null)
  const [confirmed, setConfirmed] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const loadSlots = useCallback(() => {
    getSlots(car.vin).then((s) => { setSchedule(s); setSlot(null) }).catch((e) => setError(e.message))
  }, [car])

  useEffect(() => { getServiceCenters().then(setCenters) }, [])
  useEffect(() => { loadSlots() }, [loadSlots])

  if (!data || !schedule || centers.length === 0) return <Spinner />

  // Which items and options are being booked.
  const itemIds = state?.itemIds || data.items.filter((i) => i.costNow > 0).map((i) => i.id)
  const items = data.items.filter((i) => itemIds.includes(i.id))
  // The chosen option only applies when booking a single item; otherwise best quality.
  const optionFor = () => (itemIds.length === 1 && state?.optionId) || undefined
  const priceOf = (i) => i.options.find((o) => o.id === optionFor(i))?.price ?? i.costNow
  const total = items.reduce((s, i) => s + priceOf(i), 0)
  const center = centers.find((c) => c.id === schedule.serviceCenter.id)
  const day = schedule.days[dayIdx]

  // Changing center here also changes the owner's preferred center (prices and slots differ).
  async function changeCenter(dealerId) {
    setError('')
    try { await updateServiceCenter(car.vin, dealerId); reload(); loadSlots() } catch (e) { setError(e.message) }
  }

  async function confirm() {
    setBusy(true); setError('')
    try {
      const booking = await createBooking(car.vin, slot.id, items.map((i) => ({ itemId: i.id, optionId: optionFor(i) })))
      setConfirmed(booking)
      reload()
    } catch (e) {
      setError(e.message)
      if (e.status === 409) loadSlots() // slot was just taken: show fresh times
    }
    setBusy(false)
  }

  if (confirmed) {
    return (
      <Card className="center">
        <div className="big">✅</div>
        <h2>You're booked!</h2>
        <p><b>{confirmed.slotAt}</b><br />{confirmed.serviceCenter.name}</p>
        {confirmed.items.map((l) => (
          <div key={l.itemId} className="row between small"><span>{l.name} · {l.optionLabel}</span><b>{money(l.price)}</b></div>
        ))}
        <hr />
        <p className="muted">Ref {confirmed.id} · Total {money(confirmed.total)}</p>
        {confirmed.afterDeferral && <p className="small green">👍 Thanks for coming back to an item you put off.</p>}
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
        {data.costNote && <p className="cost-note">{data.costNote}</p>}
      </Card>

      <Card>
        <div className="label">Service center</div>
        <select value={center.id} onChange={(e) => changeCenter(e.target.value)}>
          {centers.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.distance}</option>)}
        </select>
        <p className="small muted">{schedule.serviceCenter.address}</p>
      </Card>

      <Card>
        <div className="label">Pick a day</div>
        <div className="days">
          {schedule.days.map((d, i) => (
            <button key={d.date} className={'day' + (i === dayIdx ? ' selected' : '')} onClick={() => { setDayIdx(i); setSlot(null) }}>
              {d.label}
            </button>
          ))}
        </div>
        <div className="label" style={{ marginTop: '.8rem' }}>Pick a time</div>
        {day.slots.length === 0 && <p className="small muted">Fully booked. Try another day.</p>}
        <div className="slots">
          {day.slots.map((s) => (
            <button key={s.id} className={'slot' + (slot?.id === s.id ? ' selected' : '')} onClick={() => setSlot(s)}>
              {s.label.split(' · ')[1]}
            </button>
          ))}
        </div>
      </Card>

      {error && <p className="error">{error}</p>}
      <button className="btn full" disabled={!slot || busy || items.length === 0} onClick={confirm}>
        {busy ? 'Booking…' : slot ? `Confirm ${slot.label}` : 'Pick a time'}
      </button>
    </>
  )
}
