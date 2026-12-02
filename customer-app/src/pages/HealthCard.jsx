// Screen 3: Car health card. Private, only after OTP.
import { useNavigate } from 'react-router-dom'
import { useApp } from '../AppState'
import { useHealth } from '../useHealth'
import { Card, Spinner, UrgencyBadge, URGENCY, money } from '../components/ui'

export default function HealthCard() {
  const { car, deferrals, bookings } = useApp()
  const { data, error } = useHealth()
  const navigate = useNavigate()

  if (error) return <p className="error">{error}</p>
  if (!data) return <Spinner text="Loading your car's health…" />

  const deferredIds = deferrals.map((d) => d.itemId)
  const bookedIds = bookings.flatMap((b) => b.itemIds)
  const totalNow = data.items.reduce((s, i) => s + i.costNow, 0)

  return (
    <>
      <p className="muted">Hi {data.owner.name.split(' ')[0]} 👋</p>
      <h1>{car.year} {car.make} {car.model}</h1>
      <div className="stats">
        <div><span>Odometer</span>{data.odometer.toLocaleString()} mi</div>
        <div><span>Last service</span>{data.lastService}</div>
        <div><span>Due items</span>{data.items.length}</div>
      </div>

      <div className="legend">
        {Object.keys(URGENCY).map((k) => <UrgencyBadge key={k} level={k} />)}
      </div>

      {data.items.map((item) => {
        const status = bookedIds.includes(item.id) ? '📅 Booked'
          : deferredIds.includes(item.id) ? '⏸️ Deferred' : null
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
                {item.safety && <span className="safety" title="Safety item: cannot be deferred">🔒 Safety</span>}
              </div>
              <div className="muted small">{item.finding}</div>
              <div className="row between">
                <UrgencyBadge level={item.urgency} />
                {status ? <b className="small">{status}</b> : <b>{money(item.costNow)}</b>}
              </div>
            </div>
          </Card>
        )
      })}

      <Card className="cta">
        <div>Fix everything today: <b>{money(totalNow)}</b></div>
        <button className="btn" onClick={() => navigate('/book', { state: { itemIds: data.items.map((i) => i.id) } })}>
          Book all
        </button>
      </Card>
    </>
  )
}
