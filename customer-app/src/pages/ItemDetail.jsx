// Screen 4: Item detail. Cost-of-skipping slider, budget input, option cards.
import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useHealth } from '../useHealth'
import { Card, Spinner, UrgencyBadge, money } from '../components/ui'
import NotNowModal from '../components/NotNowModal'

const MONTHS = [1, 3, 6]

export default function ItemDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { data } = useHealth()
  const [monthIdx, setMonthIdx] = useState(0)
  const [budget, setBudget] = useState('')
  const [chosen, setChosen] = useState(null)
  const [showNotNow, setShowNotNow] = useState(false)

  if (!data) return <Spinner />
  const item = data.items.find((i) => i.id === id)
  if (!item) return <p>Item not found.</p>

  const months = MONTHS[monthIdx]
  const skip = item.skipCost[months]
  const budgetNum = Number(budget) || null
  const options = [...item.options].sort((a, b) => b.price - a.price)
  // Default pick: the best option that fits the budget (or the top option if no budget).
  const bestFit = options.find((o) => !budgetNum || o.price <= budgetNum) || options[options.length - 1]
  const selected = chosen || bestFit.id

  return (
    <>
      <button className="link back" onClick={() => navigate('/health')}>← My car</button>
      <h1>{item.icon} {item.name}</h1>
      <div className="row"><UrgencyBadge level={item.urgency} />{item.safety && <span className="safety">🔒 Safety item</span>}</div>
      <Card>
        <p><b>What we found:</b> {item.finding}</p>
        <p className="muted">{item.why}</p>
      </Card>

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

      <Card>
        <div className="label">Options for your budget</div>
        <input
          type="number" placeholder="My budget, e.g. 200" value={budget}
          onChange={(e) => { setBudget(e.target.value); setChosen(null) }}
        />
        <div className="options">
          {options.map((o) => {
            const over = budgetNum && o.price > budgetNum
            return (
              <div
                key={o.id}
                className={'option' + (selected === o.id ? ' selected' : '') + (over ? ' over' : '')}
                onClick={() => setChosen(o.id)}
              >
                <div className="row between"><b>{o.label}</b><b>{money(o.price)}</b></div>
                <div className="small muted">Warranty: {o.warranty}</div>
                <div className="small">{o.note}</div>
                {over && <div className="small red">Over your budget</div>}
                {budgetNum && !over && <div className="small green">✓ Fits your budget</div>}
              </div>
            )
          })}
        </div>
      </Card>

      <div className="actions">
        <button className="btn full" onClick={() => navigate('/book', { state: { itemIds: [item.id], optionId: selected } })}>
          Book this fix
        </button>
        {item.safety ? (
          <p className="small muted center">🔒 This is a safety item, so it can't be deferred.</p>
        ) : (
          <button className="btn ghost full" onClick={() => setShowNotNow(true)}>Not now</button>
        )}
      </div>

      {showNotNow && <NotNowModal item={item} onClose={() => setShowNotNow(false)} />}
    </>
  )
}
