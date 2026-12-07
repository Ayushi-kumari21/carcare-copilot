// "Your service center: Apex Honda · Change" row on the health card.
import { useEffect, useState } from 'react'
import { getOwner, getServiceCenters, updateServiceCenter } from '../api'
import { Card, Icon } from './ui'

export default function ServiceCenterRow({ vin, onChanged }) {
  const [current, setCurrent] = useState(null)
  const [centers, setCenters] = useState([])
  const [editing, setEditing] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    getOwner(vin).then((o) => setCurrent(o.serviceCenter)).catch(() => {})
    getServiceCenters().then(setCenters)
  }, [vin])

  async function choose(dealerId) {
    setError('')
    try {
      const res = await updateServiceCenter(vin, dealerId)
      setCurrent(res.serviceCenter)
      setEditing(false)
      onChanged?.() // prices differ per service center, so reload the health card
    } catch (err) { setError(err.message) }
  }

  if (!current) return null

  return (
    <Card className="center-row">
      {editing ? (
        <>
          <div className="label">Choose your service center</div>
          <select value={current.id} onChange={(e) => choose(e.target.value)} autoFocus>
            {centers.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.distance}</option>)}
          </select>
          <button className="link small" onClick={() => setEditing(false)}>Cancel</button>
        </>
      ) : (
        <div className="row between">
          <span className="with-ic"><Icon name="store" /> Your service center: <b>{current.name}</b></span>
          <button className="link" onClick={() => setEditing(true)}>Change</button>
        </div>
      )}
      {error && <p className="error small">{error}</p>}
    </Card>
  )
}
