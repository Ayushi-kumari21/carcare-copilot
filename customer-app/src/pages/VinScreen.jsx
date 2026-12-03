// Screen 1: VIN entry. Shows ONLY public NHTSA data (specs + recalls).
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { lookupVin } from '../api'
import { DEMO_VIN } from '../mockData'
import { useApp } from '../AppState'
import { Card, Spinner } from '../components/ui'

// One recall: short headline always visible, full NHTSA text behind "Details".
function Recall({ recall: r }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="recall">
      <div className="row between">
        <b>⚠️ {r.component || 'Safety recall'}</b>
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

  return (
    <>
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
        <button className="btn ghost full" onClick={() => { setVin(DEMO_VIN); search(DEMO_VIN) }}>
          ✨ Load Sarah's Demo Car
        </button>
        {error && <p className="error">{error}</p>}
      </Card>

      {loading && <Spinner text="Checking NHTSA records…" />}

      {car && !loading && (
        <>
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
              <div><span>Engine</span>{car.engine}</div>
              <div><span>Body</span>{car.bodyClass}</div>
              <div><span>Built in</span>{car.plant}</div>
              <div><span>VIN</span><code>{car.vin}</code></div>
            </div>
          </Card>

          <Card>
            <div className="label">Open safety recalls{car.recalls.length > 0 && ` (${car.recalls.length})`}</div>
            {car.recalls.length === 0 && <p>✅ No open recalls.</p>}
            {car.recalls.map((r) => <Recall key={r.campaign} recall={r} />)}
          </Card>

          <Card className="locked">
            <div className="lock-icon">🔒</div>
            <p><b>Your service health, repair costs and dealer options are private.</b></p>
            <p className="muted">Verify you own this car to see them.</p>
            <button className="btn full" onClick={() => navigate('/unlock')}>Unlock my car</button>
          </Card>
        </>
      )}
    </>
  )
}
