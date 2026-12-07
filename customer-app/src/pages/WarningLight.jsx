// Screen 8: Warning-light photo. Upload a photo or tap one of 3 samples.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { analyzeWarningLight, analyzeWarningLightPhoto } from '../api'
import { warningLightSamples } from '../mockData'
import { Card, Spinner, UrgencyBadge, Icon } from '../components/ui'

const MAX_BYTES = 5 * 1024 * 1024

function readAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => resolve(r.result)
    r.onerror = () => reject(new Error('Could not read that file.'))
    r.readAsDataURL(file)
  })
}

export default function WarningLight() {
  const navigate = useNavigate()
  const [preview, setPreview] = useState(null)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function run(img, fn) {
    setPreview(img); setResult(null); setError(''); setLoading(true)
    try { setResult(await fn()) } catch (e) { setError(e.message) }
    setLoading(false)
  }

  async function onUpload(e) {
    const file = e.target.files?.[0]
    e.target.value = '' // let the same file be picked again
    if (!file) return
    if (file.size > MAX_BYTES) { setError('That photo is too big (max 5 MB). Try a smaller one.'); return }
    const dataUrl = await readAsDataUrl(file)
    run(dataUrl, () => analyzeWarningLightPhoto(dataUrl))
  }

  const unknown = result?.id === 'unknown'

  return (
    <>
      <h1>What's that light?</h1>
      <p className="muted">Snap a photo of your dashboard and we'll tell you what it means.</p>
      <div className="split light-layout">
      <section className="col">
      <Card>
        <label className="upload">
          <input type="file" accept="image/jpeg,image/png,image/webp,image/gif" capture="environment" onChange={onUpload} hidden />
          <Icon name="camera" /> Upload or take a photo
        </label>
        <div className="label">Or try a sample</div>
        <div className="samples">
          {warningLightSamples.map((s) => (
            <button key={s.id} className="sample" onClick={() => run(s.img, () => analyzeWarningLight(s.id))}>
              <img src={s.img} alt={s.name} />
              <span>{s.name}</span>
            </button>
          ))}
        </div>
      </Card>

      </section>
      <section className="col">
      {!preview && !error && <Card className="center muted desktop-only">Pick a sample or upload a photo to see what the light means.</Card>}
      {preview && <img className="preview" src={preview} alt="Your photo" />}
      {loading && <Spinner text="Reading your dashboard…" />}
      {error && <p className="error">{error}</p>}
      {result && (
        <Card>
          <div className="row between">
            <h2>{unknown ? "We couldn't tell which light" : `${result.name} light`}</h2>
            {result.severity && <UrgencyBadge level={result.severity} />}
          </div>
          <p><b>What it means:</b> {result.meaning}</p>
          <p><b>What to do:</b> {result.action}</p>
          {result.costRange?.text && <p><b>Typical cost:</b> {result.costRange.text}</p>}
          {result.source === 'photo' && result.confidence && result.confidence !== 'high' && (
            <p className="small muted">Read from your photo with {result.confidence} confidence. If it doesn't look right, try a clearer photo.</p>
          )}
          <button className="btn full" onClick={() => navigate('/book')}>Book a check</button>
        </Card>
      )}
      </section>
      </div>
    </>
  )
}
