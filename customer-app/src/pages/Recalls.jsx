// Open safety recalls for this car (private). Each recall: what's wrong, the fix, campaign number.
// "Book free recall repair" goes to Book service with the recall line already selected.
import { useNavigate } from 'react-router-dom'
import { useHealth } from '../useHealth'
import { Card, Spinner, Icon } from '../components/ui'
import BookingActions from '../components/BookingActions'

export default function Recalls() {
  const navigate = useNavigate()
  const { data, error, reload } = useHealth()

  if (error) return <p className="error">{error}</p>
  if (!data) return <Spinner />
  const r = data.openRecalls || {}
  // Older backends only send headlines; then we list those and can't book yet.
  const list = r.items?.length ? r.items : (r.headlines || []).map((h) => ({ headline: h }))
  const canBook = r.items?.length > 0 && !r.status

  return (
    <div className="recalls-page">
      <button className="link back" onClick={() => navigate('/health')}>← My car</button>
      <div className="page-head">
        <h1>Safety recalls</h1>
        {list.length > 0 && <span className="count-chip"><Icon name="alert" size={14} /> {list.length} open</span>}
      </div>
      {list.length === 0 && <Card className="center muted with-ic"><Icon name="check" /> No open recalls for this car.</Card>}
      {list.length > 0 && (
        <>
          <p className="muted">
            The manufacturer found {list.length === 1 ? 'a problem' : `${list.length} problems`} with cars like yours.
            The repairs are <b>free</b> at any Honda dealer, and we can do them all in one visit.
          </p>

          {r.status?.type === 'booked' && (
            <Card className="deferred-note"><b className="with-ic"><Icon name="calendar" /> Booked for {r.status.slot}</b><div className="small muted">Ref {r.status.bookingId}</div>
              <BookingActions bookingId={r.status.bookingId} slot={r.status.slot} onChanged={reload} /></Card>
          )}
          {canBook && (
            <Card className="cta recall-cta">
              <div>
                <div><b>Fix all {list.length} for free</b></div>
                <div className="small cta-sub">One visit, about {fmtHours(r.minutes || 60)}</div>
              </div>
              <button className="btn" onClick={() => navigate('/book', { state: { itemIds: [r.itemId || 'recall'] } })}>
                Book free recall repair
              </button>
            </Card>
          )}

          <div className="recall-grid">
          {list.map((x, i) => {
            const [title, ...rest] = x.component ? niceComponent(x.component).split(': ') : [x.headline]
            return (
              <Card key={x.campaign || i} className="recall-item">
                <div className="recall-top">
                  <span className="recall-ic"><Icon name="alert" /></span>
                  <div className="recall-title">
                    <b>{title}</b>
                    {rest.length > 0 && <div className="small muted">{rest.join(' · ')}</div>}
                  </div>
                  <div className="recall-chips">
                    <span className="chip-free">Free</span>
                    <span className={'chip-status' + (r.status?.type === 'booked' ? ' booked' : '')}>{r.status?.type === 'booked' ? 'Booked' : 'Open'}</span>
                  </div>
                </div>
                {x.component && <p className="recall-headline">{x.headline}</p>}
                {(x.summary || x.remedy) && (
                  <details>
                    <summary className="small">What's wrong and the fix</summary>
                    {x.summary && <p className="small"><b>What's wrong:</b> {x.summary}</p>}
                    {x.remedy && <p className="small"><b>The fix:</b> {x.remedy}</p>}
                  </details>
                )}
                {x.campaign && <div className="small muted recall-no">Recall #{x.campaign}</div>}
              </Card>
            )
          })}
          </div>
        </>
      )}
    </div>
  )
}

// "ELECTRICAL SYSTEM:BODY CONTROL MODULE" -> "Electrical system: body control module"
function niceComponent(c) {
  const t = c.toLowerCase().replace(/:/g, ': ').replace(/\s+/g, ' ').trim()
  return t.charAt(0).toUpperCase() + t.slice(1)
}

function fmtHours(n) {
  if (n < 60) return `${n} min`
  const h = Math.floor(n / 60), m = n % 60
  return m ? `${h} hr ${m} min` : `${h} hr`
}
