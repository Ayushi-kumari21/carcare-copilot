// Screen 4: Item detail. Cost-of-skipping slider, budget input, option cards.
import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useApp } from '../AppState'
import { useHealth } from '../useHealth'
import { getItemOptions, cancelDeferral, fmtDate } from '../api'
import { Card, Spinner, UrgencyBadge, money } from '../components/ui'
import NotNowModal from '../components/NotNowModal'

const MONTHS = [1, 3, 6]

export default function ItemDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { car } = useApp()
  const { data, reload } = useHealth()
  const [error, setError] = useState('')
  const [monthIdx, setMonthIdx] = useState(0)
  const [budget, setBudget] = useState('')
  const [showBudget, setShowBudget] = useState(false)
  const [opts, setOpts] = useState(null) // { recommendation, options[] } from the backend
  const [chosen, setChosen] = useState(null)
  const [showNotNow, setShowNotNow] = useState(false)

  // Ask the backend which options fit the budget (waits until typing pauses).
  useEffect(() => {
    const t = setTimeout(() => {
      getItemOptions(car.vin, id, Number(budget) || null).then((res) => { setOpts(res); setChosen(null) })
    }, 300)
    return () => clearTimeout(t)
  }, [car, id, budget])

  if (!data) return <Spinner />
  const item = data.items.find((i) => i.id === id)
  if (!item) return <p>Item not found.</p>

  const months = MONTHS[monthIdx]
  const skip = item.skipCost[months]
  const nothingDue = item.costNow === 0
  const options = opts?.options || []
  const selected = chosen || options.find((o) => o.recommended)?.id || options[0]?.id
  const hasBudget = Number(budget) > 0
  const deferred = item.status?.type === 'deferred' ? item.status : null
  const booked = item.status?.type === 'booked' ? item.status : null

  async function cancelHold() {
    setError('')
    try { await cancelDeferral(car.vin, deferred.contractId); reload() } catch (err) { setError(err.message) }
  }

  // Booking an item that's on hold counts as keeping the promise (backend marks it converted).
  function bookNow() {
    navigate('/book', { state: { itemIds: [item.id], optionId: selected } })
  }

  return (
    <>
      <button className="link back" onClick={() => navigate('/health')}>← My car</button>
      <h1>{item.icon} {item.name}</h1>
      <div className="row"><UrgencyBadge level={item.urgency} />{item.locked && <span className="safety">🔒 Safety item</span>}</div>
      <div className="split detail-layout">
      <section className="col">
      <Card>
        <p><b>What we found:</b> {item.finding}</p>
        {item.source?.label && <p className="source-label">{item.source.type === 'estimate' ? '📏' : '🔧'} {item.source.label}</p>}
        {item.dueText && <p><b>When:</b> {item.dueText}</p>}
        <p className="muted">{item.why}</p>
        {item.advice && <p className="advice">💡 {item.advice}</p>}
      </Card>

      {!nothingDue && (
        <Card>
          <div className="label">Cost of skipping</div>
          <div className="row between">
            <span>Fix today</span><b className="green">{money(item.costNow)}</b>
          </div>
          <input
            type="range" min={0} max={2} step={1} value={monthIdx}
            onChange={(e) => setMonthIdx(Number(e.target.value))} className="slider"
          />
          <div className="row between small muted">{MONTHS.map((m) => <span key={m}>{m} mo</span>)}</div>
          <div className="skip-box">
            <div>If you wait <b>{months} month{months > 1 ? 's' : ''}</b>:</div>
            <div className="big red">{skip.min === skip.max ? money(skip.min) : `${money(skip.min)} – ${money(skip.max)}`}</div>
            <div className="small">{skip.risk}</div>
          </div>
        </Card>
      )}

      </section>

      <section className="col side-right">
      {!nothingDue && (
        <Card>
          <div className="label">Your options{item.priceRange && ` · ${item.priceRange.text}`}</div>
          {opts?.recommendation && <p className="recommendation">{opts.recommendation}</p>}
          {!opts && <Spinner />}
          <div className="options">
            {options.map((o) => (
              <div
                key={o.id}
                className={'option' + (selected === o.id ? ' selected' : '') + (o.withinBudget ? '' : ' over')}
                onClick={() => setChosen(o.id)}
              >
                <div className="row between">
                  <b>{o.label}</b>
                  <b>{money(o.price)}</b>
                </div>
                {(o.recommended || o.tags?.length > 0) && (
                  <div className="tags">
                    {o.recommended && <span className="rec-tag">Best fit for you</span>}
                    {o.tags?.map((t) => <span key={t} className="tag">{t}</span>)}
                  </div>
                )}
                <div className="small muted">{o.partsType && `${o.partsType} · `}Warranty: {o.warranty}</div>
                <div className="small">{o.note}</div>
                {!o.withinBudget && <div className="small red">{money(o.overBudgetBy)} over your budget</div>}
                {hasBudget && o.withinBudget && <div className="small green">✓ Fits your budget</div>}
              </div>
            ))}
          </div>

          {/* Budget is optional: only asked if the options feel too expensive. */}
          {showBudget ? (
            <div className="budget-box">
              <label className="small muted">What can you spend on this today?</label>
              <input
                type="number" min="0" autoFocus placeholder="e.g. 200" value={budget}
                onChange={(e) => setBudget(e.target.value)}
              />
            </div>
          ) : (
            <button className="link budget-link" onClick={() => setShowBudget(true)}>
              None of these fit? Tell us your budget
            </button>
          )}
          {data.costNote && <p className="cost-note">{data.costNote}</p>}
        </Card>
      )}

      {deferred && (
        <Card className="deferred-note">
          <b>⏸️ On hold until {fmtDate(deferred.untilDate)}</b>
          {deferred.untilMiles && <span className="small"> or {deferred.untilMiles.toLocaleString()} mi</span>}
          <div className="small muted">We'll remind you before then.</div>
          <button className="link small" onClick={cancelHold}>Cancel reminder</button>
          {error && <p className="error small">{error}</p>}
        </Card>
      )}

      {booked && (
        <Card className="deferred-note"><b>📅 Booked for {booked.slot}</b><div className="small muted">Ref {booked.bookingId}</div></Card>
      )}

      <div className="actions">
        {!nothingDue && !booked && (
          <button className="btn full" onClick={bookNow}>
            Book this fix
          </button>
        )}
        {!nothingDue && item.canDefer && !item.status && (
          <button className="btn ghost full" onClick={() => setShowNotNow(true)}>Not now</button>
        )}
        {item.locked && (
          <p className="small muted center">🔒 {item.lockReason || 'This is a safety item, so it can’t be deferred.'}</p>
        )}
      </div>

      </section>
      </div>

      {showNotNow && <NotNowModal item={item} onClose={() => setShowNotNow(false)} onChanged={reload} />}
    </>
  )
}
