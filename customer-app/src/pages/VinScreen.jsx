// Screen 1: VIN entry. Shows ONLY public NHTSA data (specs + recalls).
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { lookupVin } from '../api'
import { DEMO_VIN } from '../mockData'
import { useApp } from '../AppState'
import { Card, Spinner, Icon } from '../components/ui'

// NHTSA gives "FUEL SYSTEM, GASOLINE:DELIVERY:FUEL PUMP" -> "Fuel system, gasoline"
function niceComponent(c) {
  if (!c) return 'Safety recall'
  const first = c.split(':')[0].toLowerCase()
  return first.charAt(0).toUpperCase() + first.slice(1)
}

// One recall: short headline always visible, full NHTSA text behind "Details".
function Recall({ recall: r }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="recall">
      <div className="row between">
        <b className="with-ic"><Icon name="alert" /> {niceComponent(r.component)}</b>
        <small className="muted">#{r.campaign}</small>
      </div>
      <p>{r.headline || r.summary}</p>
      {open && (
        <>
          {r.headline && <p className="small">{r.summary}</p>}
          {r.remedy && <p className="small muted"><b>Fix:</b> {r.remedy}</p>}
        </>
      )}
      <button className="link small" onClick={() => setOpen(!open)}>{open ? 'Hide details' : 'Details'}</button>
    </div>
  )
}

export default function VinScreen() {
  const { car, setCar } = useApp()
  const [vin, setVin] = useState(car?.vin || '')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  async function search(v) {
    const value = v.trim().toUpperCase()
    if (value.length !== 17) { setError('A VIN has exactly 17 characters.'); return }
    setError(''); setLoading(true)
    try { setCar(await lookupVin(value)) } catch (e) { setError(e.message) }
    setLoading(false)
  }

  // A failed lookup hides the previous car, so "Unlock my car" can't open the wrong one.
  const shown = car && !loading && !error
  const specsCard = car && (
    <Card>
      <div className="row between">
        <div className="label">Public vehicle info · NHTSA</div>
        {car.source && (
          <span className={'source ' + car.source} title={car.fetchedAt ? 'Fetched ' + new Date(car.fetchedAt).toLocaleString() : ''}>
            {car.source === 'live' ? '● Live from NHTSA' : 'Saved copy'}
          </span>
        )}
      </div>
      <h2>{car.year} {car.make} {car.model} {car.trim}</h2>
      <div className="specs">
        {car.engine && <div><span>Engine</span>{car.engine}</div>}
        {car.bodyClass && <div><span>Body</span>{car.bodyClass}</div>}
        {car.plant && <div><span>Built in</span>{car.plant}</div>}
        <div><span>VIN</span><code>{car.vin}</code></div>
      </div>
    </Card>
  )

  return (
    // Laptop: search + car on the left, recalls on the right. Phone: one column.
    <div className="split vin-layout">
      <section className="col">
        <h1>Know your car. Skip the guesswork.</h1>
        <p className="muted">Enter your VIN to see your car's specs and open safety recalls.</p>

        <Card>
          <form onSubmit={(e) => { e.preventDefault(); search(vin) }} className="row">
            <input
              value={vin} maxLength={17} placeholder="17-character VIN"
              onChange={(e) => setVin(e.target.value.toUpperCase())}
              className="vin-input"
            />
            <button className="btn">Look up</button>
          </form>
          {/* Only fills the box: nothing about the owner shows until the VIN is looked up. */}
          <button className="link small demo-vin" onClick={() => { setVin(DEMO_VIN); setError('') }}>
            No VIN handy? Use a demo VIN
          </button>
          {error && (
            <p className="error">
              {error}{' '}
              {vin !== DEMO_VIN && <button className="link small" onClick={() => { setVin(DEMO_VIN); setError('') }}>Try the demo VIN</button>}
            </p>
          )}
        </Card>

        {loading && <Spinner text="Checking NHTSA records…" />}
        {shown && specsCard}
        {shown && (
          <Card className="locked">
            <div className="lock-icon"><Icon name="lock" size={30} /></div>
            <p><b>Your service health, repair costs and dealer options are private.</b></p>
            <p className="muted">Verify you own this car to see them.</p>
            <button className="btn full" onClick={() => navigate('/unlock')}>Unlock my car</button>
          </Card>
        )}
      </section>

      {!shown && !loading && (
        <section className="col desktop-only">
          <Card className="how-it-works">
            <div className="label">How it works</div>
            <ol>
              <li><b>Enter your VIN.</b> See your car's specs and open safety recalls (public NHTSA data).</li>
              <li><b>Verify it's your car</b> with a code sent to your email.</li>
              <li><b>See your car's health:</b> what's due, what waiting would cost, and options for your budget.</li>
              <li><b>Book, or say "not now"</b> and we'll tell you how long it's safe to wait.</li>
            </ol>
            <p className="small muted"><Icon name="lock" size={14} /> Nothing private is shown until you verify.</p>
          </Card>
        </section>
      )}

      {shown && (
        <section className="col">
          <Card>
            <div className="label">Open safety recalls{car.recalls.length > 0 && ` (${car.recalls.length})`}</div>
            {car.recalls.length === 0 && <p className="with-ic green"><Icon name="check" /> No open recalls.</p>}
            {car.recalls.map((r) => <Recall key={r.campaign} recall={r} />)}
          </Card>
        </section>
      )}
    </div>
  )
}
