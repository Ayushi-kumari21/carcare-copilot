// Screen 6: Booking. Pick a day and time at your service center (or change center) -> confirmation.
// The backend prices the job and sends the confirmation text + email (see Outbox).
import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { getServiceCenters, getSlots, createBooking, updateServiceCenter, cancelBooking } from '../api'
import BookingActions from '../components/BookingActions'
import { bookingSentence } from '../delivery'
import { useApp } from '../AppState'
import { useHealth } from '../useHealth'
import { Card, Spinner, Icon, money } from '../components/ui'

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
// Already booked recalls are left out, except when moving that same booking to a new time.
function recallItem(r, rescheduleId) {
  if (!r?.items?.length || (r.status && r.status.bookingId !== rescheduleId)) return null
  const label = `${r.items.length} open recall${r.items.length > 1 ? 's' : ''} · free`
  return {
    id: r.itemId || 'recall', isRecall: true, icon: '⚠️', name: 'Safety recall repairs',
    costNow: r.price || 0, minutes: r.minutes || 60, options: [{ label, price: r.price || 0 }],
  }
}

export default function Booking() {
  const { state, key: visit } = useLocation()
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
  const [pickup, setPickup] = useState(!!state?.pickup) // free pickup and drop-off at home

  const loadSlots = useCallback(() => {
    getSlots(car.vin).then((s) => { setSchedule(s); setSlot(null) }).catch((e) => setError(e.message))
  }, [car])

  useEffect(() => { getServiceCenters().then(setCenters) }, [])
  useEffect(() => { loadSlots() }, [loadSlots])
  // "Change time" on the confirmation opens this same page again: start a fresh booking.
  useEffect(() => { setConfirmed(null); setExtraIds([]); setError(''); setDayIdx(0); setPickup(!!state?.pickup) }, [visit]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!data || !schedule || centers.length === 0) return <Spinner />

  // Open recalls can be booked as one free line (only when the backend supports it: openRecalls.items).
  const recallLine = recallItem(data.openRecalls, state?.reschedule?.id)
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
      // Changing the time: free the old booking first (an item can only be booked once).
      if (state?.reschedule) {
        await cancelBooking(car.vin, state.reschedule.id).catch((e) => { if (e.status !== 409) throw e })
      }
      const booking = await createBooking(car.vin, slot.id, items.map((i) => ({ itemId: i.id, optionId: optionFor(i)?.id })), pickup)
      setConfirmed(booking)
      showToast(state?.reschedule ? `Moved to ${booking.slot}` : `📅 Booked for ${booking.slot}`)
      reload()
    } catch (e) {
      setError(e.message)
      if (e.status === 409) loadSlots() // slot was just taken: show fresh times
    }
    setBusy(false)
  }

  const morning = times.filter((t) => timeOf(t.label) < 12 * 60)
  const afternoon = times.filter((t) => timeOf(t.label) >= 12 * 60)
  const step = slot ? 3 : 2

  if (confirmed) {
    const where = centers.find((c) => c.id === confirmed.serviceCenter.id) || confirmed.serviceCenter
    return (
      <div className="narrow booked-page">
        <div className="booked-hero">
          <div className="booked-tick" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="38" height="38"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </div>
          <h1>You're booked!</h1>
          <p className="muted">{bookingSentence(data.delivery)}</p>
        </div>
        <Card className="appt-card">
          <div className="appt-when">
            <div className="appt-date">
              <span>{dateParts(confirmed.slotAt).month}</span>
              <b>{dateParts(confirmed.slotAt).day}</b>
            </div>
            <div>
              <div className="label">When</div>
              <b>{confirmed.slot}</b>
              {minutes > 0 && <div className="small muted">About {fmtMinutes(minutes)}</div>}
            </div>
          </div>
          {confirmed.pickup && <div className="appt-row"><div className="label">Pickup</div><b>{confirmed.pickup.text}</b><div className="small muted">Free, and we drop it back when it's done.</div></div>}
          <div className="appt-row"><div className="label">Where</div><b>{where.name}</b>{where.address && <div className="small muted">{where.address}{where.phone && ` · ${where.phone}`}</div>}</div>
          <div className="appt-row">
            <div className="label">What</div>
            {confirmed.items.map((l) => (
              <div key={l.itemId} className="row between small"><span>{l.name} · <span className="muted">{l.optionLabel}</span></span><b>{l.price === 0 ? 'FREE' : money(l.price)}</b></div>
            ))}
          </div>
          <div className="appt-total row between"><span>Total</span><b>{confirmed.total === 0 ? 'FREE' : money(confirmed.total)}</b></div>
          <div className="small muted">Ref {confirmed.id}</div>
          <BookingActions bookingId={confirmed.id} slot={confirmed.slot} onChanged={() => navigate('/health')} />
          {confirmed.afterDeferral && <p className="small green">👍 Thanks for coming back to an item you put off.</p>}
        </Card>
        <div className="stack">
          <button className="btn full" onClick={() => downloadIcs(confirmed, where, minutes || 60)}><Icon name="calendar" /> Add to calendar</button>
          <div className="row booked-actions">
            <button className="btn ghost" onClick={() => navigate('/outbox')}>See messages</button>
            <button className="btn ghost" onClick={() => navigate('/health')}>Back to my car</button>
          </div>
        </div>
      </div>
    )
  }

  const slotButton = (s) => (
    <button
      key={s.id} disabled={s.taken} title={s.taken ? 'Already booked' : undefined}
      className={'slot' + (slot?.id === s.id ? ' selected' : '') + (s.taken ? ' taken' : '')}
      onClick={() => setSlot(s)}
    >
      <span className="slot-time">{s.label.split(' · ')[1]}</span>
      {s.taken && <span className="taken-tag">Booked</span>}
    </button>
  )

  return (
    <>
      <button className="link back" onClick={() => navigate(-1)}>← Back</button>
      <h1>{state?.reschedule ? 'Change booking time' : 'Book service'}</h1>
      {state?.reschedule && <p className="muted reschedule-note">Your current time is <b>{state.reschedule.slot}</b>. Pick a new one: we'll move it when you confirm.</p>}
      <ol className="stepper" aria-label="Booking steps">
        {['Service center', 'Day & time', 'Confirm'].map((label, i) => (
          <li key={label} className={i + 1 < step ? 'done' : i + 1 === step ? 'current' : ''}>
            <span className="step-num">{i + 1 < step ? '✓' : i + 1}</span>{label}
          </li>
        ))}
      </ol>

      <div className="split checkout">
      <section className="col">
      <Card>
        <div className="label">1 · Service center</div>
        <div className="center-cards" role="radiogroup" aria-label="Service center">
          {centers.map((c) => (
            <button key={c.id} role="radio" aria-checked={c.id === center.id}
              className={'center-card' + (c.id === center.id ? ' selected' : '')}
              onClick={() => c.id !== center.id && changeCenter(c.id)}>
              <span className="radio-dot" />
              <span className="center-card-body">
                <b>{c.name}</b>
                <span className="small muted">{c.address}</span>
              </span>
              <span className="center-dist">{c.distance}</span>
            </button>
          ))}
        </div>
      </Card>

      <Card>
        <div className="label">2 · Pick a day and time</div>
        <div className="date-strip">
          {schedule.days.map((d, i) => {
            const p = dateParts(d.date)
            return (
              <button key={d.date} className={'date-tile' + (i === dayIdx ? ' selected' : '') + (d.slots.length === 0 ? ' full' : '')}
                onClick={() => { setDayIdx(i); setSlot(null) }} title={d.label}>
                <span className="dt-wd">{p.weekday}</span>
                <b className="dt-day">{p.day}</b>
                <span className="dt-open">{d.slots.length ? `${d.slots.length} open` : 'Full'}</span>
              </button>
            )
          })}
        </div>
        {day.slots.length === 0 && <p className="small muted">Fully booked. Try another day.</p>}
        {morning.length > 0 && <><div className="slot-group"><Icon name="sun" size={15} /> Morning</div><div className="slots">{morning.map(slotButton)}</div></>}
        {afternoon.length > 0 && <><div className="slot-group"><Icon name="sunset" size={15} /> Afternoon</div><div className="slots">{afternoon.map(slotButton)}</div></>}
      </Card>
      </section>

      <aside className="col order-col">
      <Card className="order-summary">
        <div className="label">3 · Your booking</div>
        {items.map((i) => (
          <div key={i.id} className="row between book-line">
            <span>{i.icon} {i.name}{optionFor(i) && <span className="small muted"> · {optionFor(i).label}</span>}</span>
            <b>{priceOf(i) === 0 ? 'FREE' : money(priceOf(i))}</b>
          </div>
        ))}
        {addable.length > 0 && (
          <div className="addable">
            <div className="small muted">Add anything else while you're there?</div>
            {addable.map((i) => (
              <button key={i.id} className="add-chip" onClick={() => setExtraIds([...extraIds, i.id])}>
                + {i.icon} {i.name} · {i.isRecall ? 'Free' : money(i.costNow)}
              </button>
            ))}
          </div>
        )}
        {extraIds.length > 0 && <button className="link small" onClick={() => setExtraIds([])}>Remove added items</button>}
        <div className="order-facts">
          <div className="row between"><span className="muted">Where</span><b>{schedule.serviceCenter.name}</b></div>
          <div className="row between"><span className="muted">When</span><b className={slot ? '' : 'muted'}>{slot ? slot.label : 'Pick a time'}</b></div>
          {minutes > 0 && <div className="row between"><span className="muted">Takes about</span><b>{fmtMinutes(minutes)}</b></div>}
        </div>
        <label className="pickup-toggle">
          <input type="checkbox" checked={pickup} onChange={(e) => setPickup(e.target.checked)} />
          <span><b>Free pickup and drop-off</b><span className="small muted"> · we collect your car from home 30 minutes before{slot ? ` (${pickupTime(slot.id)})` : ''} and bring it back</span></span>
        </label>
        <div className="order-total row between"><span>Estimated total</span><b>{total === 0 ? 'FREE' : money(total)}</b></div>
        {error && <p className="error">{error}</p>}
        <button className="btn full" disabled={!slot || busy || items.length === 0} onClick={confirm}>
          {busy ? 'Booking…' : slot ? (state?.reschedule ? 'Move my booking' : 'Confirm booking') : 'Pick a time to continue'}
        </button>
        {data.costNote && <p className="cost-note">{data.costNote}</p>}
      </Card>
      </aside>
      </div>
    </>
  )
}

// "2026-12-08T09:00" -> "8:30 AM" (the pickup driver comes 30 minutes before the slot)
function pickupTime(slotId) {
  const [h, m] = slotId.slice(11, 16).split(':').map(Number)
  const t = h * 60 + m - 30
  const hh = Math.floor(t / 60), mm = t % 60
  return `${((hh + 11) % 12) + 1}:${String(mm).padStart(2, '0')} ${hh < 12 ? 'AM' : 'PM'}`
}

// "2026-12-08" or "2026-12-08T16:00" -> { weekday: 'Tue', day: 8, month: 'Dec' }
function dateParts(iso) {
  const d = new Date((iso || '').length <= 10 ? iso + 'T00:00' : iso)
  return {
    weekday: d.toLocaleDateString('en-US', { weekday: 'short' }),
    day: d.getDate(),
    month: d.toLocaleDateString('en-US', { month: 'short' }),
  }
}

// Download a calendar file (.ics) for the appointment. Works with Google, Apple and Outlook calendars.
function downloadIcs(b, where, minutes) {
  const start = new Date(b.slotAt)
  const end = new Date(start.getTime() + minutes * 60000)
  const stamp = (d) => `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}T${String(d.getHours()).padStart(2, '0')}${String(d.getMinutes()).padStart(2, '0')}00`
  const esc = (t) => String(t || '').replace(/[\\,;]/g, (c) => '\\' + c)
  const ics = [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//CarCare Copilot//EN', 'BEGIN:VEVENT',
    `UID:${b.id}@carcare-copilot`, `DTSTAMP:${stamp(new Date())}`, `DTSTART:${stamp(start)}`, `DTEND:${stamp(end)}`,
    `SUMMARY:${esc('Car service at ' + where.name)}`,
    `LOCATION:${esc([where.name, where.address].filter(Boolean).join(', '))}`,
    `DESCRIPTION:${esc(b.items.map((l) => l.name).join(', ') + ' · Ref ' + b.id)}`,
    'END:VEVENT', 'END:VCALENDAR',
  ].join('\r\n')
  const url = URL.createObjectURL(new Blob([ics], { type: 'text/calendar' }))
  const a = document.createElement('a')
  a.href = url; a.download = `carcare-booking-${b.id}.ics`
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
