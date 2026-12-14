// Screen 3: Car health card. Private, only after OTP.
import { useNavigate } from 'react-router-dom'
import { useApp } from '../AppState'
import { useHealth } from '../useHealth'
import { fmtDate } from '../api'
import { sentLabel } from '../delivery'
import MileageBox from '../components/MileageBox'
import ServiceCenterRow from '../components/ServiceCenterRow'
import ServiceHistory from '../components/ServiceHistory'
import { Card, Spinner, UrgencyBadge, URGENCY, Ring, Icon, money } from '../components/ui'

// Title says how many items need action, so it never reads against the score ("3/5 on track" + "Needs attention").
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`
const toneTitle = (tone, nowCount, soonCount) => ({
  red: soonCount ? `${nowCount} to fix now, ${soonCount} due soon` : `${plural(nowCount, 'item needs', 'items need')} fixing now`,
  amber: `${plural(soonCount, 'item is', 'items are')} due soon`,
  green: 'Everything is on track',
}[tone])
const TONE_TEXT = { red: 'var(--red)', amber: 'var(--orange)', green: 'var(--green)' }

export default function HealthCard() {
  const { car } = useApp()
  const { data, error, reload } = useHealth()
  const navigate = useNavigate()

  if (error) return <p className="error">{error}</p>
  if (!data) return <Spinner text="Loading your car's health…" />

  // Only what's actually due (critical + high), not already put off or booked. Honest total.
  const toFix = data.items.filter((i) => ['critical', 'high'].includes(i.urgency) && i.costNow > 0 && !i.status)
  const totalNow = toFix.reduce((s, i) => s + i.costNow, 0)
  // Cheapest safe option for each item: show the honest range, not only the top price.
  const totalLow = toFix.reduce((s, i) => s + Math.min(i.costNow, ...(i.options || []).map((o) => o.price)), 0)
  // Ring: share of items not urgent (or already booked / on hold), coloured by the worst open item.
  const open = data.items.filter((i) => !i.status)
  const total = data.items.length
  const onTrack = total - open.filter((i) => ['critical', 'high'].includes(i.urgency)).length
  const tone = open.some((i) => i.urgency === 'critical') ? 'red' : open.some((i) => i.urgency === 'high') ? 'amber' : 'green'
  const nowCount = open.filter((i) => i.urgency === 'critical').length
  const soonCount = open.filter((i) => i.urgency === 'high').length
  // The rest, in the same words as the legend and the badges (Plan it, Can wait)
  const rest = ['medium', 'low']
    .filter((l) => data.summary?.[l]).map((l) => `${data.summary[l]} ${URGENCY[l].label.toLowerCase()}`).join(' · ')
  const breakdown = rest && (tone === 'green' ? rest : `The rest: ${rest}`)

  return (
    <div className="health-dash">
      <div className="hd-head">
        <p className="muted">Hi {data.owner.name.split(' ')[0]} 👋</p>
        <h1>{car.year} {car.make} {car.model}</h1>
      </div>

      {data.alerts?.length > 0 && (
        <div className="hd-alert">
          {data.alerts.map((a) => (
            <div key={a.itemId} className={'alert-banner ' + a.level} role="button" onClick={() => navigate(`/item/${a.itemId}`)}>
              <span className="alert-tag">{a.level === 'critical' ? 'Urgent' : 'Due soon'}</span>
              <span><b>{a.name}:</b> {a.dueText.charAt(0).toLowerCase() + a.dueText.slice(1)}
                {a.advisorCall && <span className="alert-call muted">📞 {a.advisorCall.text}</span>}</span>
              <span className="small muted alert-sent">{sentLabel(a.channels, data.delivery)}</span>
            </div>
          ))}
        </div>
      )}

      {toFix.length > 0 && (
        <Card className="cta hd-cta">
          <div>
            <div>Book what's due: <b>{totalLow < totalNow ? `${money(totalLow)}–${money(totalNow).slice(1)}` : money(totalNow)}</b></div>
            <div className="small cta-sub">{toFix.map((i) => i.name).join(' + ')}</div>
          </div>
          <button className="btn" onClick={() => navigate('/book', { state: { itemIds: toFix.map((i) => i.id) } })}>
            Book now
          </button>
        </Card>
      )}

      {/* Analysis first: the score and the key numbers */}
      <Card className="health-ring-card hd-ring">
        <Ring value={total ? onTrack / total : 1} tone={tone}>
          <b>{onTrack}/{total}</b><span>items OK</span>
        </Ring>
        <div>
          <div className="label">Health score</div>
          <div className="ring-title" style={{ color: TONE_TEXT[tone] }}>{toneTitle(tone, nowCount, soonCount)}</div>
          {breakdown && <p className="summary">{breakdown}</p>}
        </div>
      </Card>
      <div className="stats hd-stats">
        <MileageBox vin={car.vin} onUpdated={reload} />
        <div><span>Last service</span>{data.lastService ? fmtDate(data.lastService) : 'No record yet'}</div>
        <div><span>Items tracked</span>{data.items.length}</div>
      </div>

      <div className="hd-center"><ServiceCenterRow vin={car.vin} onChanged={reload} /></div>

      {data.openRecalls?.count > 0 && (
        <Card className="recall-banner hd-recall" role="button" onClick={() => navigate('/recalls')}>
          <b className="with-ic"><Icon name="alert" /> {data.openRecalls.text}</b>
          <div className="small">
            {data.openRecalls.status?.type === 'booked'
              ? `Booked for ${data.openRecalls.status.slot}`
              : 'Free at any Honda dealer. Tap to see them and book the fix →'}
          </div>
        </Card>
      )}

      <section className="hd-items">
      {data.items.length === 0 && <Card className="center muted">Nothing due right now. 🎉 We'll let you know when something comes up.</Card>}
      {data.items.length > 0 && (
        <div className="hd-items-head">
          <h2>What needs attention</h2>
          <div className="legend">
            {Object.keys(URGENCY).map((k) => <UrgencyBadge key={k} level={k} />)}
          </div>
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
                {item.locked && <span className="safety" title={item.lockReason}><Icon name="lock" size={12} /> Safety</span>}
              </div>
              <div className="muted small">{item.dueText || item.finding}</div>
              {item.source?.label && <div className="source-label">{item.source.label}</div>}
              <div className="row between">
                <UrgencyBadge level={item.urgency} overdue={/^overdue/i.test(item.dueText || '')} />
                {status?.type === 'booked' && <b className="small with-ic"><Icon name="calendar" size={14} /> Booked for {status.slot}</b>}
                {status?.type === 'deferred' && <b className="small with-ic"><Icon name="pause" size={14} /> Deferred until {fmtDate(status.untilDate)}</b>}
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
      {data.items.length > 0 && data.costNote && <p className="cost-note hd-note">{data.costNote}</p>}
      <div className="hd-history"><ServiceHistory items={data.items} lastService={data.lastService} onChanged={reload} /></div>
    </div>
  )
}
