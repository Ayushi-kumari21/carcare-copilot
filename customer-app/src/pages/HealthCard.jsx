// Screen 3: Car health card. Private, only after OTP.
import { useNavigate } from 'react-router-dom'
import { useApp } from '../AppState'
import { useHealth } from '../useHealth'
import { fmtDate } from '../api'
import MileageBox from '../components/MileageBox'
import ServiceCenterRow from '../components/ServiceCenterRow'
import { Card, Spinner, UrgencyBadge, URGENCY, money } from '../components/ui'

export default function HealthCard() {
  const { car } = useApp()
  const { data, error, reload } = useHealth()
  const navigate = useNavigate()

  if (error) return <p className="error">{error}</p>
  if (!data) return <Spinner text="Loading your car's health…" />

  // Only what's actually due (critical + high), not already put off or booked. Honest total.
  const toFix = data.items.filter((i) => ['critical', 'high'].includes(i.urgency) && i.costNow > 0 && !i.status)
  const totalNow = toFix.reduce((s, i) => s + i.costNow, 0)

  return (
    <div className="split health-layout">
      <aside className="side">
      <p className="muted">Hi {data.owner.name.split(' ')[0]} 👋</p>
      <h1>{car.year} {car.make} {car.model}</h1>
      {data.summary && <p className="summary">{data.summary.text}</p>}
      <div className="stats">
        <MileageBox vin={car.vin} onUpdated={reload} />
        <div><span>Last service</span>{data.lastService || 'No record yet'}</div>
        <div><span>Items</span>{data.items.length}</div>
      </div>

      <ServiceCenterRow vin={car.vin} onChanged={reload} />

      {data.openRecalls?.count > 0 && (
        <Card className="recall-banner" role="button" onClick={() => navigate('/recalls')}>
          <b>⚠️ {data.openRecalls.text}</b>
          <div className="small">
            {data.openRecalls.status?.type === 'booked'
              ? `📅 Booked for ${data.openRecalls.status.slot}`
              : 'Free at any Honda dealer. Tap to see them and book the fix →'}
          </div>
        </Card>
      )}

      {toFix.length > 0 && (
        <Card className="cta">
          <div>
            <div>Book what's due: <b>{money(totalNow)}</b></div>
            <div className="small cta-sub">{toFix.map((i) => i.name).join(' + ')}</div>
          </div>
          <button className="btn" onClick={() => navigate('/book', { state: { itemIds: toFix.map((i) => i.id) } })}>
            Book now
          </button>
        </Card>
      )}
      {data.items.length > 0 && data.costNote && <p className="cost-note">{data.costNote}</p>}
      </aside>

      <section className="main">
      {data.items.length === 0 && <Card className="center muted">Nothing due right now. 🎉 We'll let you know when something comes up.</Card>}
      {data.items.length > 0 && (
        <div className="legend">
          {Object.keys(URGENCY).map((k) => <UrgencyBadge key={k} level={k} />)}
        </div>
      )}

      <div className="items-grid">
      {data.items.map((item) => {
        const status = item.status
        return (
          <Card
            key={item.id}
            className="item"
            role="button"
            style={{ borderLeftColor: URGENCY[item.urgency].color }}
            onClick={() => navigate(`/item/${item.id}`)}
          >
            <div className="item-icon">{item.icon}</div>
            <div className="item-body">
              <div className="item-title">
                {item.name}
                {item.locked && <span className="safety" title={item.lockReason}>🔒 Safety</span>}
              </div>
              <div className="muted small">{item.dueText || item.finding}</div>
              {item.source?.label && <div className="source-label">{item.source.label}</div>}
              <div className="row between">
                <UrgencyBadge level={item.urgency} />
                {status?.type === 'booked' && <b className="small">📅 Booked for {status.slot}</b>}
                {status?.type === 'deferred' && <b className="small">⏸️ Deferred until {fmtDate(status.untilDate)}</b>}
                {!status && (item.costNow > 0
                  ? <b className="small">{item.priceRange && item.priceRange.from < item.priceRange.to
                    ? `Options from ${money(item.priceRange.from)}`
                    : money(item.costNow)}</b>
                  : <b className="small green">✓ Good</b>)}
              </div>
            </div>
          </Card>
        )
      })}
      </div>
      </section>
    </div>
  )
}
