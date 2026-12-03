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

  const toFix = data.items.filter((i) => i.costNow > 0)
  const totalNow = toFix.reduce((s, i) => s + i.costNow, 0)

  return (
    <>
      <p className="muted">Hi {data.owner.name.split(' ')[0]} 👋</p>
      <h1>{car.year} {car.make} {car.model}</h1>
      {data.summary && <p className="summary">{data.summary.text}</p>}
      <div className="stats">
        <MileageBox vin={car.vin} onUpdated={reload} />
        <div><span>Last service</span>{data.lastService}</div>
        <div><span>Items</span>{data.items.length}</div>
      </div>

      <ServiceCenterRow vin={car.vin} onChanged={reload} />

      {data.openRecalls?.count > 0 && (
        <Card className="recall-banner" onClick={() => navigate('/')}>
          <b>⚠️ {data.openRecalls.text}</b>
          <div className="small">Recall repairs are free at any Honda dealer.</div>
        </Card>
      )}

      <div className="legend">
        {Object.keys(URGENCY).map((k) => <UrgencyBadge key={k} level={k} />)}
      </div>

      {data.items.map((item) => {
        const status = item.status
        return (
          <Card
            key={item.id}
            className="item"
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

      <Card className="cta">
        <div>Fix everything today: <b>{money(totalNow)}</b></div>
        <button className="btn" onClick={() => navigate('/book', { state: { itemIds: toFix.map((i) => i.id) } })}>
          Book all
        </button>
      </Card>
      {data.costNote && <p className="cost-note">{data.costNote}</p>}
    </>
  )
}
