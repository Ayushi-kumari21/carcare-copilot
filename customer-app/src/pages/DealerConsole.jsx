// Dealer console (Tekion service director view): store switcher, live booking inbox,
// decline intelligence, advice honesty, active promises and an ROI calculator.
// Refreshes every few seconds so bookings made in the customer app show up live.
import { useCallback, useEffect, useState } from 'react'
import {
  getDealerStores, getDealerSummary, getDealerBookings, getDealerDeclines, getDealerPromises, getDealerRoiDefaults, fmtDate,
  getDealerCalls, logDealerCall, getDealerDataSources,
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
      const [summary, bookings, declines, promises, upcoming, calls, sources] = await Promise.all([
        getDealerSummary(store), getDealerBookings(store, status), getDealerDeclines(store), getDealerPromises(store),
        getDealerBookings(store, 'confirmed'), getDealerCalls(store), getDealerDataSources(store).catch(() => null),
      ])
      setData({ summary, bookings, declines, promises, upcoming, calls, sources }); setUpdatedAt(new Date()); setError('')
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
  const { summary: s, bookings, declines, promises, upcoming, calls, sources } = data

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

      <CallToday calls={calls} onLogged={load} />

      {/* Headline numbers, each with a small chart */}
      <div className="kpis">
        <RecoveredKpi s={s} />
        <RecoverableKpi s={s} promises={promises} />
        <HonestyKpi h={s.honesty} />
        <BookingsKpi s={s} upcoming={upcoming} />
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
                    <td>{b.items.join(', ')}{b.badge && <div><span className="badge-back">↩ {b.badge}</span></div>}{b.pickup && <div><span className="badge-back">🚗 Pickup</span></div>}</td>
                    <td className="num"><b>{money(b.total)}</b></td>
                    <td><span className={'status-pill ' + b.status}>{statusLabel(b.status)}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        {/* Active promises */}
        <Card id="promises">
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

        {sources && <DataSources data={sources} showStore={store === 'all'} />}
      </div>
    </div>
  )
}

// Where the numbers come from, and what the app sent to the dealer's scheduler (DMS).
// The DMS connector runs on sample data in this prototype, and the panel says so.
function DataSources({ data, showStore }) {
  const [open, setOpen] = useState(null)
  return (
    <Card className="dealer-full sources-card">
      <div className="row between wrap">
        <h2>Data sources</h2>
        <span className="small muted">The app reads from and writes back to the dealer system (DMS) through one connector.</span>
      </div>
      <div className="sources-grid">
        <ul className="source-list">
          {data.sources.map((x) => (
            <li key={x.id}>
              <div className="row between"><b>{x.name}</b><span className={'mode-pill ' + x.mode}>{x.modeText}</span></div>
              <div className="small muted">{x.detail}</div>
            </li>
          ))}
        </ul>
        <div>
          <div className="label">Sent to the dealer's scheduler (DMS) · {data.sent.count}</div>
          {data.sent.latest.length === 0 && <p className="small muted">Nothing sent yet. New bookings, moves and cancels appear here.</p>}
          <ul className="sync-list">
            {data.sent.latest.map((r) => (
              <li key={r.id}>
                <button className="sync-row" onClick={() => setOpen(open === r.id ? null : r.id)} aria-expanded={open === r.id}>
                  <span><b>{r.actionText}</b> · {r.bookingId} · {r.record.customer}{showStore ? ` · ${r.dealer}` : ''}</span>
                  <span className="small muted nowrap">{fmtStamp(r.at)} <span className="mode-pill sample">Sample</span></span>
                </button>
                {open === r.id && <pre className="sync-record">{JSON.stringify(r.record, null, 2)}</pre>}
              </li>
            ))}
          </ul>
          <p className="small muted">With a live connector these records go to the DMS (for example, Tekion) instead of this sample log.</p>
        </div>
      </div>
    </Card>
  )
}

// "2026-12-14T13:05:00" -> "Dec 14, 1:05 PM"
function fmtStamp(t) {
  const d = new Date(t)
  return isNaN(d) ? t : d.toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}

function statusLabel(s) {
  return { confirmed: 'Upcoming', completed: 'Completed', cancelled: 'Cancelled' }[s] || s
}

// ---- Headline tiles with small charts (plain SVG, no chart library) ----
const pct = (a, b) => (b > 0 ? Math.round((a / b) * 100) : 0)

// 1. Donut: all "not now" work split into recovered / still open / lost.
function RecoveredKpi({ s }) {
  const parts = [
    ['Recovered', s.recoveredRevenue, 'var(--green)'],
    ['Still open', s.recoverableRevenue, 'var(--brand)'],
    ['Lost', s.lostRevenue, 'var(--red)'],
  ]
  const total = parts.reduce((t, p) => t + p[1], 0)
  const r = 38, c = 2 * Math.PI * r
  let offset = 0
  return (
    <Card className="kpi kpi-chart">
      <div className="label">Recovered revenue</div>
      <div className="kpi-value green">{money(s.recoveredRevenue)}</div>
      <div className="kpi-body">
        <div className="donut">
          <svg viewBox="0 0 100 100" width="92" height="92" role="img" aria-label={`${pct(s.recoveredRevenue, total)}% of declined work recovered`}>
            <circle cx="50" cy="50" r={r} fill="none" stroke="#eef1f6" strokeWidth="12" />
            {total > 0 && parts.map(([label, v, color]) => {
              const len = (v / total) * c
              const seg = <circle key={label} cx="50" cy="50" r={r} fill="none" stroke={color} strokeWidth="12"
                strokeDasharray={`${Math.max(0, len - 1.5)} ${c}`} strokeDashoffset={-offset} transform="rotate(-90 50 50)" className="donut-seg">
                <title>{label}: {money(v)}</title></circle>
              offset += len
              return seg
            })}
          </svg>
          <div className="donut-center"><b>{pct(s.recoveredRevenue, total)}%</b><span>won back</span></div>
        </div>
        <div className="kpi-side">
          {parts.map(([label, v, color]) => (
            <div key={label} className="mini-legend"><span className="swatch" style={{ background: color }} />{label}<b>{money(v)}</b></div>
          ))}
        </div>
      </div>
    </Card>
  )
}

// 2. Still recoverable: a simple progress bar plus the promises that are due.
function RecoverableKpi({ s, promises }) {
  const total = s.recoveredRevenue + s.recoverableRevenue + s.lostRevenue
  const dueThisWeek = promises.filter((p) => p.daysLeft <= 7).length
  return (
    <Card className="kpi kpi-chart">
      <div className="label">Still recoverable</div>
      <div className="kpi-value">{money(s.recoverableRevenue)}</div>
      <div className="progress" title={`${pct(s.recoverableRevenue, total)}% of all declined work is still open`}>
        <div className="progress-fill" style={{ width: `${pct(s.recoverableRevenue, total)}%` }} />
      </div>
      <div className="small muted">{pct(s.recoverableRevenue, total)}% of declined work · {s.declines.pending} open declines</div>
      <div className="kpi-foot">
        <span><b>{s.activePromises}</b> promises · <b className={dueThisWeek ? 'due-text' : ''}>{dueThisWeek}</b> due this week</span>
        <a className="link small" href="#promises">Follow up →</a>
      </div>
    </Card>
  )
}

// 3. Half-circle gauge for the honesty score.
function HonestyKpi({ h }) {
  const score = Math.max(0, Math.min(100, h.score))
  const len = Math.PI * 40
  const tone = score >= 70 ? 'var(--green)' : score >= 50 ? 'var(--brand)' : 'var(--orange)'
  return (
    <Card className="kpi kpi-chart">
      <div className="label">Advice honesty score</div>
      <div className="gauge">
        <svg viewBox="0 0 100 58" width="170" height="99" role="img" aria-label={`Honesty score ${score}%`}>
          <path d="M10 50 A40 40 0 0 1 90 50" fill="none" stroke="#eef1f6" strokeWidth="10" strokeLinecap="round" />
          <path d="M10 50 A40 40 0 0 1 90 50" fill="none" stroke={tone} strokeWidth="10" strokeLinecap="round"
            strokeDasharray={len} strokeDashoffset={len * (1 - score / 100)} className="gauge-arc" />
        </svg>
        <div className="gauge-value">{score}%</div>
      </div>
      <div className="gauge-legend">
        <span><span className="swatch" style={{ background: 'var(--green)' }} /> {h.cameBack} came back</span>
        <span><span className="swatch" style={{ background: '#c3ccda' }} /> {h.didNotReturn} didn't</span>
      </div>
      <div className="small muted center">Customers told "safe to wait" who came back</div>
    </Card>
  )
}

// 4. Column chart: upcoming bookings per day for the next 7 days.
function BookingsKpi({ s, upcoming }) {
  const start = new Date(s.today + 'T00:00')
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(start); d.setDate(d.getDate() + i)
    // Local date, not toISOString(): that converts to UTC and shifts days in India (UTC+5:30).
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
    const list = upcoming.filter((b) => b.slotAt?.slice(0, 10) === key)
    return { key, label: d.toLocaleDateString([], { weekday: 'narrow' }), full: d.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' }),
      count: list.length, value: list.reduce((t, b) => t + b.total, 0) }
  })
  const max = Math.max(1, ...days.map((d) => d.count))
  return (
    <Card className="kpi kpi-chart">
      <div className="label">Upcoming bookings</div>
      <div className="row between kpi-row"><div className="kpi-value">{s.upcomingBookings.count}</div><span className="small"><b>{money(s.upcomingBookings.value)}</b> <span className="muted">· next 7 days</span></span></div>
      <div className="columns">
        {days.map((d) => (
          <div key={d.key} className="cchart" title={`${d.full}: ${d.count} booking${d.count === 1 ? '' : 's'}, ${money(d.value)}`}>
            <span className="col-count">{d.count || ''}</span>
            <div className="col-bar" style={{ height: `${d.count ? Math.max(8, (d.count / max) * 100) : 3}%` }} />
            <span className="col-label">{d.label}</span>
          </div>
        ))}
      </div>
      <div className="small muted">{s.completedLast30Days.count} done in the last 30 days</div>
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

// Call today: owners with a critical safety alert that isn't booked yet. The advisor phones them and logs how it went.
const CALL_BUTTONS = [['booked', 'Book it now'], ['call_back', 'Call back'], ['no_answer', 'No answer'], ['declined', 'Not now']]

function CallToday({ calls, onLogged }) {
  const { showToast } = useApp()
  const [busy, setBusy] = useState(null)
  if (!calls?.length) return null
  async function log(id, outcome) {
    setBusy(id)
    try {
      const r = await logDealerCall(id, outcome)
      if (r.booking) showToast(`Booked ${r.booking.slot} with free pickup. Confirmation sent to the customer's Outbox.`)
      await onLogged()
    } catch (e) { showToast(e.message) } finally { setBusy(null) }
  }
  return (
    <Card className="call-today">
      <div className="row between wrap">
        <h2>📞 Call today <span className="call-count">{calls.length}</span></h2>
        <span className="small muted">Critical safety alerts that aren't booked yet. The customer was told you'd call. "Book it now" takes the first free time, with free pickup.</span>
      </div>
      <div className="call-list">
        {calls.map((c) => (
          <div key={c.alertId} className="call-row">
            <div className="call-who">
              <b>{c.customer}</b> <a className="small" href={`tel:${c.phone}`}>{c.phone}</a>
              <div className="small">{c.item} · {c.car}</div>
              <div className="small muted">{c.dueText}{c.lastOutcomeLabel ? ` · Last call: ${c.lastOutcomeLabel}` : ''}</div>
            </div>
            <div className="call-btns">
              {CALL_BUTTONS.map(([o, label]) => (
                <button key={o} className={'btn small-btn ' + (o === 'booked' ? '' : 'ghost')} disabled={busy === c.alertId}
                  onClick={() => log(c.alertId, o)}>{label}</button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </Card>
  )
}
