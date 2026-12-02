// Screen 1: VIN entry. Shows ONLY public NHTSA data (specs + recalls).
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { lookupVin } from '../api'
import { DEMO_VIN } from '../mockData'
import { useApp } from '../AppState'
import { Card, Spinner } from '../components/ui'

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
            <div className="label">Public vehicle info · NHTSA</div>
            <h2>{car.year} {car.make} {car.model} {car.trim}</h2>
            <div className="specs">
              <div><span>Engine</span>{car.engine}</div>
              <div><span>Body</span>{car.bodyClass}</div>
              <div><span>Built in</span>{car.plant}</div>
              <div><span>VIN</span><code>{car.vin}</code></div>
            </div>
          </Card>

          <Card>
            <div className="label">Open safety recalls</div>
            {car.recalls.length === 0 && <p>✅ No open recalls.</p>}
            {car.recalls.map((r) => (
              <div key={r.campaign} className="recall">
                <b>⚠️ {r.component}</b> <small className="muted">#{r.campaign}</small>
                <p>{r.summary}</p>
                <p className="muted">Fix: {r.remedy}</p>
              </div>
            ))}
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
