// Screen 4: Item detail. Cost-of-skipping slider, budget input, option cards.
import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useApp } from '../AppState'
import { useHealth } from '../useHealth'
import { getItemOptions, cancelDeferral, fmtDate } from '../api'
import { Card, Spinner, UrgencyBadge, Icon, money } from '../components/ui'
import NotNowModal from '../components/NotNowModal'
import BookingActions from '../components/BookingActions'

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

  const wear = parseWear(item.finding)
  // Waiting costs nothing extra (same price as today): show it calm, not alarming.
  const noExtra = skip && skip.max <= item.costNow && ['medium', 'low'].includes(item.urgency)
  const selectedOpt = options.find((o) => o.id === selected)
  // Good / Better / Best by price (only when there are exactly three options).
  const byPrice = [...options].sort((a, b) => a.price - b.price).map((o) => o.id)
  const tier = (o) => (options.length === 3 ? ['Good', 'Better', 'Best'][byPrice.indexOf(o.id)] : null)
  // Ribbon: the backend's pick for this customer, otherwise the best-quality option.
  const ribbonId = (options.find((o) => o.recommended) || options.find((o) => o.bestQuality))?.id

  return (
    <>
      <button className="link back" onClick={() => navigate('/health')}>← My car</button>
      <div className="item-head">
        <div>
          <h1>{item.icon} {item.name}</h1>
          <div className="row"><UrgencyBadge level={item.urgency} overdue={/^overdue/i.test(item.dueText || '')} />{item.locked && <span className="safety"><Icon name="lock" size={13} /> Safety item</span>}</div>
        </div>
        <div className="item-tiles">
          {item.milesLeft != null && <div className="item-tile"><span>Miles left</span><b>{item.milesLeft > 0 ? `~${item.milesLeft.toLocaleString()}` : 'Overdue'}</b></div>}
          {item.daysLeft != null && <div className="item-tile"><span>Time left</span><b>{item.daysLeft > 0 ? `~${fmtDays(item.daysLeft)}` : 'Now'}</b></div>}
          {!nothingDue && <div className="item-tile"><span>Fix from</span><b>{money(item.priceRange?.from ?? item.costNow)}</b></div>}
        </div>
      </div>

      <div className="split detail-layout">
      <section className="col">
      <Card>
        <div className="label">What we found</div>
        <p>{item.finding}</p>
        {wear && <WearMeter {...wear} />}
        {item.source?.label && <p className="source-label"><Icon name={item.source.type === 'estimate' ? 'ruler' : 'wrench'} size={14} /> {item.source.label}
          {item.source.repairOrder && <span className="ro-chip" title={item.source.system}>Repair order {item.source.repairOrder} · sample DMS data</span>}</p>}
        {item.dueText && <p><b>When:</b> {item.dueText}</p>}
        <p className="muted">{item.why}</p>
        {item.advice && <p className="advice"><Icon name="bulb" /> {item.advice}</p>}
      </Card>
      </section>

      <section className="col">
      {!nothingDue && (
        <Card>
          <div className="label">Cost of skipping</div>
          <div className="price-steps" role="group" aria-label="Cost if you wait">
            <div className="pstep today">
              <span className="pstep-when">Today</span>
              <b>{money(selectedOpt?.price ?? item.costNow)}</b>
            </div>
            {MONTHS.map((m, i) => {
              const c = item.skipCost[m]
              return (
                <button key={m} className={`pstep wait${i + 1}` + (i === monthIdx ? ' selected' : '')} onClick={() => setMonthIdx(i)}
                  aria-pressed={i === monthIdx}>
                  <span className="pstep-when">{m} mo</span>
                  <b>{c.min === c.max ? money(c.min) : `${money(c.min)}–${money(c.max).slice(1)}`}</b>
                </button>
              )
            })}
          </div>
          <div className={'skip-box' + (noExtra ? ' calm' : '')}>
            <div>If you wait <b>{months} month{months > 1 ? 's' : ''}</b>:</div>
            <div className={'big ' + (noExtra ? 'green' : 'red')}>{skip.min === skip.max ? money(skip.min) : `${money(skip.min)} – ${money(skip.max)}`}</div>
            <div className="small">{skip.risk}</div>
          </div>
        </Card>
      )}

      {deferred && (
        <Card className="deferred-note">
          <b><Icon name="pause" /> On hold until {fmtDate(deferred.untilDate)}</b>
          {deferred.untilMiles && <span className="small"> or {deferred.untilMiles.toLocaleString()} mi</span>}
          <div className="small muted">We'll remind you before then.</div>
          <button className="link small" onClick={cancelHold}>Cancel reminder</button>
          {error && <p className="error small">{error}</p>}
        </Card>
      )}
      {booked && (
        <Card className="deferred-note">
          <b className="with-ic"><Icon name="calendar" /> Booked for {booked.slot}</b><div className="small muted">Ref {booked.bookingId}</div>
          <BookingActions bookingId={booked.bookingId} slot={booked.slot} onChanged={reload} />
        </Card>
      )}
      </section>
      </div>

      {!nothingDue && (
        <Card className="options-card">
          <div className="label">Your options{item.priceRange && ` · ${item.priceRange.text}`}</div>
          {opts?.recommendation && <p className="recommendation">{opts.recommendation}</p>}
          {!opts && <Spinner />}
          <div className="options compare">
            {options.map((o) => (
              <div
                key={o.id} role="button" tabIndex={0}
                className={'option' + (selected === o.id ? ' selected' : '') + (o.withinBudget ? '' : ' over') + (o.id === ribbonId ? ' recommended' : '')}
                onClick={() => setChosen(o.id)} onKeyDown={(e) => e.key === 'Enter' && setChosen(o.id)}
              >
                {o.id === ribbonId && <div className="ribbon">Recommended</div>}
                {tier(o) && <div className="tier">{tier(o)}</div>}
                <b className="opt-name">{o.label}</b>
                <div className="opt-price">{money(o.price)}</div>
                <dl className="opt-specs">
                  {o.partsType && <><dt>Parts</dt><dd>{o.partsType}</dd></>}
                  <dt>Warranty</dt><dd>{o.warranty}</dd>
                </dl>
                <div className="small">{o.note}</div>
                {o.tags?.length > 0 && <div className="tags">{o.tags.map((t) => <span key={t} className="tag">{t}</span>)}</div>}
                {!o.withinBudget && <div className="small red">{money(o.overBudgetBy)} over your budget</div>}
                {hasBudget && o.withinBudget && <div className="small green">✓ Fits your budget</div>}
                <div className="opt-pick">{selected === o.id ? '✓ Selected' : 'Choose'}</div>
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

      {/* Action bar: stays at the bottom while you scroll */}
      {!nothingDue && !booked && (
        <div className="action-bar">
          <div className="action-info">
            {selectedOpt ? <><b>{selectedOpt.label}</b><span className="muted"> · {money(selectedOpt.price)}</span></> : <b>{item.name}</b>}
            {item.locked && <div className="small muted"><Icon name="lock" size={14} /> {item.lockReason || 'This is a safety item, so it can’t be deferred.'}</div>}
          </div>
          <div className="action-btns">
            {item.canDefer && !item.status && (
              <button className="btn ghost" onClick={() => setShowNotNow(true)}>Not now</button>
            )}
            <button className="btn" onClick={bookNow}>Book this fix{selectedOpt && ` · ${money(selectedOpt.price)}`}</button>
          </div>
        </div>
      )}

      {showNotNow && <NotNowModal item={item} onClose={() => setShowNotNow(false)} onChanged={reload} />}
    </>
  )
}

// 4 -> "4 days", 21 -> "3 weeks", 90 -> "3 months"
function fmtDays(d) {
  if (d < 14) return `${d} day${d === 1 ? '' : 's'}`
  if (d < 60) return `${Math.round(d / 7)} weeks`
  return `${Math.round(d / 30)} months`
}

// "Pads measured 3.1 mm ... (replace at 3 mm, new pads are 10 mm)" -> { now: 3.1, min: 3, max: 10, unit: 'mm' }
function parseWear(text) {
  const m = /([\d.]+)\s*(mm|\/32")?[^(]*\(replace at ([\d.]+)\s*(mm|\/32")?,\s*new[^\d]*([\d.]+)\s*(mm|\/32")?\)/i.exec(text || '')
  if (!m) return null
  const unit = m[2] || m[4] || m[6] || ''
  const [now, min, max] = [Number(m[1]), Number(m[3]), Number(m[5])]
  if (!(max > min)) return null
  return { now, min, max, unit }
}

// New on the left, worn out on the right; marker at the measured value.
function WearMeter({ now, min, max, unit }) {
  // Scale from 0 to max so the "replace" zone is visible.
  const pos = (v) => `${100 - (Math.max(0, Math.min(max, v)) / max) * 100}%`
  const life = Math.max(0, Math.round(((now - min) / (max - min)) * 100))
  return (
    <div className="wear">
      <div className="row between small"><span className="muted">Wear</span><b className={life <= 10 ? 'red' : ''}>{life}% life left</b></div>
      <div className="wear-track">
        <div className="wear-zone" style={{ left: pos(min) }} title={`Replace at ${min} ${unit}`} />
        <div className="wear-marker" style={{ left: pos(now) }}><span>{now} {unit}</span></div>
      </div>
      <div className="wear-scale small muted">
        <span>New · {max} {unit}</span><span>Replace · {min} {unit}</span>
      </div>
    </div>
  )
}
