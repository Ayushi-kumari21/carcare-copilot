// Service history on the health card: upcoming visits (with Change time / Cancel), then past work, newest first.
// Built from the car's bookings plus the service record behind each item ("Measured at Apex Honda on Nov 19").
import { useEffect, useState } from 'react'
import { useApp } from '../AppState'
import { getBookings, fmtDate } from '../api'
import { Card, Icon, money } from './ui'
import BookingActions from './BookingActions'

export default function ServiceHistory({ items, lastService, onChanged }) {
  const { car, dataVersion } = useApp()
  const [bookings, setBookings] = useState(null)
  const [showAll, setShowAll] = useState(false)

  const load = () => getBookings(car.vin).then(setBookings).catch(() => setBookings([]))
  useEffect(() => { load() }, [car, dataVersion]) // eslint-disable-line react-hooks/exhaustive-deps

  const upcoming = (bookings || []).filter((b) => b.status === 'confirmed')
  // Past: finished or cancelled bookings, plus each item's last service / measurement.
  const past = [
    ...(bookings || []).filter((b) => b.status !== 'confirmed').map((b) => ({
      key: b.id, date: (b.slotAt || b.createdAt || '').slice(0, 10), kind: b.status,
      title: b.items.map((l) => l.name).join(', '),
      sub: `${b.status === 'cancelled' ? 'Cancelled booking' : 'Service visit'} · ${b.serviceCenter.name}${b.total ? ` · ${money(b.total)}` : ''}`,
    })),
    ...items.filter((i) => i.source?.date && i.source.type !== 'estimate').map((i) => ({
      key: 'item-' + i.id, date: i.source.date, kind: i.source.type,
      title: `${i.name} ${i.source.type === 'measured' ? 'checked' : 'serviced'}`,
      sub: `${i.source.dealer || 'Service record'}${i.source.repairOrder ? ` · ${i.source.repairOrder}` : ''}${i.source.type === 'measured' && i.finding ? ` · ${shortFinding(i.finding)}` : ''}`,
    })),
  ].filter((e) => e.date).sort((a, b) => b.date.localeCompare(a.date))
  // One entry per day + place is enough for "serviced" records from the same visit.
  const seen = new Set()
  const pastUnique = past.filter((e) => { const k = e.date + e.title; if (seen.has(k)) return false; seen.add(k); return true })
  const shown = showAll ? pastUnique : pastUnique.slice(0, 5)

  return (
    <Card className="history-card">
      <div className="label">Service history</div>
      {upcoming.length > 0 && (
        <div className="history-upcoming">
          <div className="history-sub">Upcoming</div>
          {upcoming.map((b) => (
            <div key={b.id} className="upcoming-row">
              <div className="upcoming-main">
                <span className="history-dot upcoming"><Icon name="calendar" size={14} /></span>
                <div>
                  <b>{b.slot}</b> <span className="muted small">· {b.serviceCenter.name} · Ref {b.id}</span>
                  <div className="small">{b.items.map((l) => l.name).join(', ')}{b.total ? ` · ${money(b.total)}` : ''}{b.pickup ? ` · ${b.pickup.text}` : ''}</div>
                </div>
              </div>
              <BookingActions bookingId={b.id} slot={b.slot} onChanged={() => { load(); onChanged?.() }} compact />
            </div>
          ))}
        </div>
      )}
      <div className="history-sub">Past</div>
      {bookings === null && <p className="small muted">Loading…</p>}
      {bookings !== null && pastUnique.length === 0 && <p className="small muted">No service on record yet.</p>}
      <ol className="timeline">
        {shown.map((e) => (
          <li key={e.key} className={'tl-item ' + e.kind}>
            <span className="tl-date">{fmtDate(e.date)}</span>
            <span className="history-dot"><Icon name={e.kind === 'cancelled' ? 'pause' : e.kind === 'measured' ? 'ruler' : 'wrench'} size={13} /></span>
            <div className="tl-body"><b>{e.title}</b><div className="small muted">{e.sub}</div></div>
          </li>
        ))}
      </ol>
      {pastUnique.length > 5 && (
        <button className="link small" onClick={() => setShowAll(!showAll)}>{showAll ? 'Show less' : `Show all ${pastUnique.length}`}</button>
      )}
      {lastService && <p className="small muted history-foot">Last full service: {fmtDate(lastService)}</p>}
      <p className="small muted history-foot dms-note"><Icon name="database" size={13} /> Repair orders from the dealer system (DMS). This prototype uses sample DMS data.</p>
    </Card>
  )
}

// "Pads measured 3.1 mm at the last visit (replace at 3 mm…)" -> "Pads measured 3.1 mm"
function shortFinding(t) {
  const m = /^[^(.]*?\d[\d.,]*\s*(mm|\/32"|%|mi|miles)?/i.exec(t)
  return (m ? m[0] : t.split(/[.(]/)[0]).replace(/ at the last visit/i, '').trim()
}
