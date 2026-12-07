// Screen 6: Booking. Pick a day and time at your service center (or change center) -> confirmation.
// The backend prices the job and sends the confirmation text + email (see Outbox).
import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { getServiceCenters, getSlots, createBooking, updateServiceCenter } from '../api'
import { useApp } from '../AppState'
import { useHealth } from '../useHealth'
import { Card, Spinner, money } from '../components/ui'

// "9:00 AM" style labels -> minutes after midnight, for sorting.
function timeOf(label) {
  const m = /(\d{1,2}):(\d{2})\s*(AM|PM)/i.exec(label || '')
  if (!m) return 0
  return ((Number(m[1]) % 12) + (m[3].toUpperCase() === 'PM' ? 12 : 0)) * 60 + Number(m[2])
}

// 45 -> "45 min", 120 -> "2 hr", 135 -> "2 hr 15 min"
function fmtMinutes(n) {
  if (n < 60) return `${n} min`
  const h = Math.floor(n / 60), m = n % 60
  return m ? `${h} hr ${m} min` : `${h} hr`
}

// The recall repairs as a bookable line, shaped like a health item.
function recallItem(r) {
  if (!r?.items?.length || r.status) return null
  const label = `${r.items.length} open recall${r.items.length > 1 ? 's' : ''} · free`
  return {
    id: r.itemId || 'recall', isRecall: true, icon: '⚠️', name: 'Safety recall repairs',
    costNow: r.price || 0, minutes: r.minutes || 60, options: [{ label, price: r.price || 0 }],
  }
}

export default function Booking() {
  const { state } = useLocation()
  const navigate = useNavigate()
  const { car, showToast } = useApp()
  const { data, reload } = useHealth()
  const [centers, setCenters] = useState([])
  const [schedule, setSchedule] = useState(null) // { serviceCenter, days: [{ date, label, slots }] }
  const [dayIdx, setDayIdx] = useState(0)
  const [slot, setSlot] = useState(null)
  const [confirmed, setConfirmed] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [extraIds, setExtraIds] = useState([]) // other items the customer chose to add

  const loadSlots = useCallback(() => {
    getSlots(car.vin).then((s) => { setSchedule(s); setSlot(null) }).catch((e) => setError(e.message))
  }, [car])

  useEffect(() => { getServiceCenters().then(setCenters) }, [])
  useEffect(() => { loadSlots() }, [loadSlots])

  if (!data || !schedule || centers.length === 0) return <Spinner />

  // Open recalls can be booked as one free line (only when the backend supports it: openRecalls.items).
  const recallLine = recallItem(data.openRecalls)
  const allItems = recallLine ? [...data.items, recallLine] : data.items

  // Which items and options are being booked.
  const baseIds = state?.itemIds || data.items.filter((i) => ['critical', 'high'].includes(i.urgency) && i.costNow > 0 && !i.status).map((i) => i.id)
  const itemIds = [...baseIds, ...extraIds]
  // Other open items the customer can add if they want (never added by default).
  const addable = allItems.filter((i) => !itemIds.includes(i.id) && (i.costNow > 0 || i.isRecall) && !i.status)
  const items = allItems.filter((i) => itemIds.includes(i.id))
  // The chosen option only applies when booking a single item; otherwise best quality.
  // The option picked on the item page applies to that item; everything else uses best quality.
  // Default is the first (best-quality) option.
  const optionFor = (i) => {
    const picked = baseIds.length === 1 && i.id === baseIds[0] && state?.optionId
    return i.options?.find((o) => o.id === picked) || i.options?.[0] || null
  }
  const priceOf = (i) => optionFor(i)?.price ?? i.costNow
  const total = items.reduce((s, i) => s + priceOf(i), 0)
  // Visit length from each item's "minutes" (shown only when the backend sends it).
  const minutes = items.every((i) => i.minutes > 0) ? items.reduce((s, i) => s + i.minutes, 0) : 0
  const center = centers.find((c) => c.id === schedule.serviceCenter.id)
  const day = schedule.days[dayIdx]
  // Free and already-booked times together, in time order (booked ones are greyed out).
  const times = [
    ...day.slots.map((x) => ({ ...x, taken: false })),
    ...(day.booked || []).map((x) => ({ ...x, taken: true })),
  ].sort((a, b) => timeOf(a.label) - timeOf(b.label))

  // Changing center here also changes the owner's preferred center (prices and slots differ).
  async function changeCenter(dealerId) {
    setError('')
    try { await updateServiceCenter(car.vin, dealerId); reload(); loadSlots() } catch (e) { setError(e.message) }
  }

  async function confirm() {
    setBusy(true); setError('')
    try {
      const booking = await createBooking(car.vin, slot.id, items.map((i) => ({ itemId: i.id, optionId: optionFor(i)?.id })))
      setConfirmed(booking)
      showToast(`📅 Booked for ${booking.slot}`)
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
        <p><b>{confirmed.slot}</b><br />{confirmed.serviceCenter.name}</p>
        {confirmed.items.map((l) => (
          <div key={l.itemId} className="row between small"><span>{l.name} · {l.optionLabel}</span><b>{l.price === 0 ? 'FREE' : money(l.price)}</b></div>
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
      <div className="split booking-layout">
      <section className="col">
      <Card>
        <div className="label">What we'll do</div>
        {items.map((i) => (
          <div key={i.id} className="row between book-line">
            <span>{i.icon} {i.name}{optionFor(i) && <span className="small muted"> · {optionFor(i).label}</span>}</span>
            <b>{priceOf(i) === 0 ? 'FREE' : money(priceOf(i))}</b>
          </div>
        ))}
        {addable.length > 0 && (
          <div className="addable">
            <div className="small muted">Want to add anything else while you're there?</div>
            {addable.map((i) => (
              <button key={i.id} className="add-chip" onClick={() => setExtraIds([...extraIds, i.id])}>
                + {i.icon} {i.name} · {i.isRecall ? 'Free' : money(i.costNow)}
              </button>
            ))}
          </div>
        )}
        {extraIds.length > 0 && <button className="link small" onClick={() => setExtraIds([])}>Remove added items</button>}
        <hr />
        <div className="row between"><b>Estimated total</b><b>{total === 0 ? 'FREE' : money(total)}</b></div>
        {minutes > 0 && <div className="small muted">⏱️ Takes {fmtMinutes(minutes)}</div>}
        {data.costNote && <p className="cost-note">{data.costNote}</p>}
      </Card>

      <Card>
        <div className="label">Service center</div>
        <select value={center.id} onChange={(e) => changeCenter(e.target.value)}>
          {centers.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.distance}</option>)}
        </select>
        <p className="small muted">{schedule.serviceCenter.address}</p>
      </Card>

      </section>
      <section className="col">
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
          {times.map((s) => (
            <button
              key={s.id} disabled={s.taken} title={s.taken ? 'Already booked' : undefined}
              className={'slot' + (slot?.id === s.id ? ' selected' : '') + (s.taken ? ' taken' : '')}
              onClick={() => setSlot(s)}
            >
              {s.label.split(' · ')[1]}
              {s.taken && <span className="taken-tag">Booked</span>}
            </button>
          ))}
        </div>
      </Card>

      {error && <p className="error">{error}</p>}
      {slot && (
        <Card className="book-summary">
          <b>{slot.label}</b> at {schedule.serviceCenter.name}
          <div className="small">{total === 0 ? 'Free' : money(total)}{minutes > 0 && ` · about ${fmtMinutes(minutes)}`}</div>
        </Card>
      )}
      <button className="btn full" disabled={!slot || busy || items.length === 0} onClick={confirm}>
        {busy ? 'Booking…' : slot ? 'Confirm booking' : 'Pick a time'}
      </button>
      </section>
      </div>
    </>
  )
}
