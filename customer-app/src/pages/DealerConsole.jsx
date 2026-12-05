// Dealer console (Tekion service director view): store switcher, live booking inbox,
// decline intelligence, advice honesty, active promises and an ROI calculator.
// Refreshes every few seconds so bookings made in the customer app show up live.
import { useCallback, useEffect, useState } from 'react'
import {
  getDealerStores, getDealerSummary, getDealerBookings, getDealerDeclines, getDealerPromises, getDealerRoiDefaults, fmtDate,
} from '../api'
import { useApp } from '../AppState'
import { Card, Spinner, money } from '../components/ui'

const REFRESH_MS = 5000
const STATUS_FILTERS = [['all', 'All'], ['confirmed', 'Upcoming'], ['completed', 'Completed'], ['cancelled', 'Cancelled']]
const OUTCOMES = [
  ['recovered', 'Came back', 'var(--green)'],
  ['pending', 'Still open', '#94a3b8'],
  ['lost', 'Lost', 'var(--red)'],
]

export default function DealerConsole() {
  const { dataVersion } = useApp()
  const [stores, setStores] = useState([])
  const [store, setStore] = useState('all')
  const [status, setStatus] = useState('all')
  const [data, setData] = useState(null) // { summary, bookings, declines, promises }
  const [updatedAt, setUpdatedAt] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => { getDealerStores().then(setStores).catch(() => {}) }, [])

  const load = useCallback(async () => {
    try {
      const [summary, bookings, declines, promises] = await Promise.all([
        getDealerSummary(store), getDealerBookings(store, status), getDealerDeclines(store), getDealerPromises(store),
      ])
      setData({ summary, bookings, declines, promises }); setUpdatedAt(new Date()); setError('')
    } catch (e) { setError(e.message) }
  }, [store, status])

  // Load now, after demo actions, and every few seconds ("live").
  useEffect(() => {
    load()
    const t = setInterval(load, REFRESH_MS)
    return () => clearInterval(t)
  }, [load, dataVersion])

  if (error && !data) return <p className="error">{error}</p>
  if (!data) return <Spinner text="Loading the dealer console…" />
  const { summary: s, bookings, declines, promises } = data

  return (
    <div className="dealer">
      <div className="dealer-top">
        <div>
          <div className="label">Service director · {fmtDate(s.today)}</div>
          <h1>{s.store.name}</h1>
        </div>
        <div className="dealer-top-right">
          <select value={store} onChange={(e) => { setStore(e.target.value); setData(null) }} aria-label="Store">
            {stores.map((st) => <option key={st.id} value={st.id}>{st.name}</option>)}
          </select>
          <span className="live" title="Refreshes every 5 seconds">
            <span className="live-dot" /> Live{updatedAt && ` · ${updatedAt.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', second: '2-digit' })}`}
          </span>
        </div>
      </div>
      {error && <p className="error small">{error}</p>}

      {/* Headline numbers */}
      <div className="kpis">
        <Kpi label="Recovered revenue" value={money(s.recoveredRevenue)} sub={`${s.declines.recovered} customers came back after saying "not now"`} tone="green" />
        <Kpi label="Still recoverable" value={money(s.recoverableRevenue)} sub={`${s.declines.pending} open declines · ${s.activePromises} active promises`} />
        <Kpi label="Advice honesty score" value={`${s.honesty.score}%`} sub={s.honesty.text} />
        <Kpi label="Upcoming bookings" value={s.upcomingBookings.count} sub={`${money(s.upcomingBookings.value)} booked · ${s.completedLast30Days.count} done in 30 days`} />
      </div>

      <div className="dealer-grid">
        {/* Booking inbox */}
        <Card className="dealer-span2">
          <div className="row between wrap">
            <h2>Booking inbox</h2>
            <div className="chips">
              {STATUS_FILTERS.map(([id, label]) => (
                <button key={id} className={'chip' + (status === id ? ' selected' : '')} onClick={() => setStatus(id)}>{label}</button>
              ))}
            </div>
          </div>
          {bookings.length === 0 && <p className="muted small">No bookings here yet.</p>}
          <div className="table-wrap">
            <table className="dtable">
              <thead><tr><th>When</th><th>Customer</th><th>Work</th><th className="num">Total</th><th>Status</th></tr></thead>
              <tbody>
                {bookings.map((b) => (
                  <tr key={b.id} className={b.badge ? 'highlight' : ''}>
                    <td className="nowrap">{b.slot}{store === 'all' && <div className="small muted">{b.serviceCenter.name}</div>}</td>
                    <td><b>{b.customer}</b><div className="small muted">{b.car}</div></td>
                    <td>{b.items.join(', ')}{b.badge && <div><span className="badge-back">↩ {b.badge}</span></div>}</td>
                    <td className="num"><b>{money(b.total)}</b></td>
                    <td><span className={'status-pill ' + b.status}>{statusLabel(b.status)}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        {/* Active promises */}
        <Card>
          <h2>Promises to follow up</h2>
          <p className="small muted">Customers we told it's safe to wait. We remind them before the date.</p>
          {promises.length === 0 && <p className="muted small">No active promises.</p>}
          <div className="promise-list">
            {promises.slice(0, 8).map((p) => (
              <div key={p.contractId} className={'promise' + (p.dueSoon ? ' due' : '')}>
                <div className="row between"><b>{p.customer}</b><b>{money(p.value)}</b></div>
                <div className="small">{p.item} · {p.car}</div>
                <div className="small muted">{p.dueSoon ? '⏰ ' : ''}{p.text} Reason: {p.reasonLabel}</div>
              </div>
            ))}
          </div>
        </Card>

        {/* Why customers decline */}
        <Card>
          <h2>Why customers say "not now"</h2>
          <p className="small muted">{declines.total} declines · {money(declines.byReason.reduce((t, r) => t + r.value, 0))} of work</p>
          <Bars
            rows={declines.byReason.map((r) => ({ key: r.reason, label: r.label, value: r.count, text: `${r.count} · ${r.percent}%`, tip: `${r.label}: ${r.count} declines, ${money(r.value)} of work` }))}
          />
        </Card>

        {/* Outcomes */}
        <Card>
          <h2>What happened next</h2>
          <p className="small muted">Every decline, by what the customer did after.</p>
          <Stacked outcomes={declines.outcomes} />
          <div className="legend-row">
            {OUTCOMES.map(([k, label, color]) => (
              <div key={k} className="legend-item">
                <span className="swatch" style={{ background: color }} />
                <span>{label}</span>
                <b>{declines.outcomes[k].count}</b>
                <span className="muted">· {money(declines.outcomes[k].value)}</span>
              </div>
            ))}
          </div>
        </Card>

        {/* What gets declined */}
        <Card>
          <h2>Most declined work</h2>
          <p className="small muted">Green = came back and booked. Light blue = not yet.</p>
          <Bars
            rows={declines.byItem.map((i) => ({ key: i.itemId, label: i.name, value: i.count, part: i.recovered, text: `${i.recovered} of ${i.count}`, tip: `${i.name}: ${i.count} declined, ${i.recovered} came back, ${money(i.value)} of work` }))}
          />
        </Card>

        <Roi store={store} />
      </div>
    </div>
  )
}

function statusLabel(s) {
  return { confirmed: 'Upcoming', completed: 'Completed', cancelled: 'Cancelled' }[s] || s
}

function Kpi({ label, value, sub, tone }) {
  return (
    <Card className="kpi">
      <div className="label">{label}</div>
      <div className={'kpi-value' + (tone ? ` ${tone}` : '')}>{value}</div>
      <div className="small muted">{sub}</div>
    </Card>
  )
}

// Horizontal bars, one hue. Optional `part` draws the recovered share in green.
function Bars({ rows }) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  return (
    <div className="bars">
      {rows.map((r) => (
        <div key={r.key} className="bar-row" title={r.tip}>
          <div className="bar-label">{r.label}</div>
          <div className="bar-track">
            <div className="bar-fill" style={{ width: `${(r.value / max) * 100}%` }}>
              {r.part > 0 && <div className="bar-part" style={{ width: `${(r.part / r.value) * 100}%` }} />}
            </div>
          </div>
          <div className="bar-text">{r.text}</div>
        </div>
      ))}
    </div>
  )
}

function Stacked({ outcomes }) {
  const total = OUTCOMES.reduce((t, [k]) => t + outcomes[k].count, 0) || 1
  return (
    <div className="stacked">
      {OUTCOMES.map(([k, label, color]) => outcomes[k].count > 0 && (
        <div key={k} className="stacked-seg" style={{ width: `${(outcomes[k].count / total) * 100}%`, background: color }}
          title={`${label}: ${outcomes[k].count} (${money(outcomes[k].value)})`}>
          {Math.round((outcomes[k].count / total) * 100)}%
        </div>
      ))}
    </div>
  )
}

// ROI calculator. Starting values come from the backend; the math runs live in the browser.
function Roi({ store }) {
  const [info, setInfo] = useState(null)
  const [v, setV] = useState(null)

  useEffect(() => {
    getDealerRoiDefaults(store).then((r) => { setInfo(r); setV(r.defaults) }).catch(() => {})
  }, [store])

  if (!v) return null
  const annual = v.monthlyRepairOrders * 12 * (v.declineRatePercent / 100) * v.averageRepairValue * (v.recoveryRatePercent / 100)
  const sliders = [
    ['monthlyRepairOrders', 'Repair orders per month', 100, 5000, 50, (x) => x.toLocaleString()],
    ['declineRatePercent', 'Work customers decline', 5, 80, 1, (x) => `${x}%`],
    ['averageRepairValue', 'Average declined job', 50, 1000, 10, (x) => money(x)],
    ['recoveryRatePercent', 'Share we win back', 5, 100, 1, (x) => `${x}%`],
  ]

  return (
    <Card className="dealer-full roi">
      <div className="row between wrap">
        <h2>ROI calculator</h2>
        <button className="link small" onClick={() => setV(info.defaults)}>Reset to {info.store.name}</button>
      </div>
      <div className="roi-grid">
        <div className="roi-sliders">
          {sliders.map(([key, label, min, max, step, fmt]) => (
            <label key={key} className="roi-slider">
              <div className="row between"><span>{label}</span><b>{fmt(v[key])}</b></div>
              <input type="range" min={min} max={max} step={step} value={v[key]}
                onChange={(e) => setV({ ...v, [key]: Number(e.target.value) })} />
              <div className="small muted">{info.sources?.[key]}</div>
            </label>
          ))}
        </div>
        <div className="roi-result">
          <div className="label">Added service revenue per year</div>
          <div className="roi-number">{money(Math.round(annual))}</div>
          <div className="small muted">
            {v.monthlyRepairOrders.toLocaleString()} orders × 12 months × {v.declineRatePercent}% declined × {money(v.averageRepairValue)} × {v.recoveryRatePercent}% won back
          </div>
          <div className="small muted roi-month">About {money(Math.round(annual / 12))} a month.</div>
        </div>
      </div>
    </Card>
  )
}
