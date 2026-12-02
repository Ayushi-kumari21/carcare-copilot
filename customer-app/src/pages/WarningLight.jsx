// Screen 8: Warning-light photo. Upload a photo or tap one of 3 samples.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { analyzeWarningLight } from '../api'
import { warningLightSamples } from '../mockData'
import { Card, Spinner, UrgencyBadge } from '../components/ui'

export default function WarningLight() {
  const navigate = useNavigate()
  const [preview, setPreview] = useState(null)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)

  async function analyze(sampleId, img) {
    setPreview(img); setResult(null); setLoading(true)
    setResult(await analyzeWarningLight(sampleId))
    setLoading(false)
  }

  function onUpload(e) {
    const file = e.target.files?.[0]
    if (!file) return
    // Mock: uploaded photos are treated as "check engine" until the backend's vision model is ready.
    analyze('check-engine', URL.createObjectURL(file))
  }

  return (
    <>
      <h1>What's that light? 💡</h1>
      <p className="muted">Snap a photo of your dashboard and we'll tell you what it means.</p>
      <Card>
        <label className="upload">
          <input type="file" accept="image/*" capture="environment" onChange={onUpload} hidden />
          📷 Upload or take a photo
        </label>
        <div className="label">Or try a sample</div>
        <div className="samples">
          {warningLightSamples.map((s) => (
            <button key={s.id} className="sample" onClick={() => analyze(s.id, s.img)}>
              <img src={s.img} alt={s.name} />
              <span>{s.name}</span>
            </button>
          ))}
        </div>
      </Card>

      {preview && <img className="preview" src={preview} alt="Your photo" />}
      {loading && <Spinner text="Reading your dashboard…" />}
      {result && (
        <Card>
          <div className="row between"><h2>{result.name} light</h2><UrgencyBadge level={result.severity} /></div>
          <p><b>What it means:</b> {result.meaning}</p>
          <p><b>What to do:</b> {result.action}</p>
          <button className="btn full" onClick={() => navigate('/book')}>Book a check</button>
        </Card>
      )}
    </>
  )
}
