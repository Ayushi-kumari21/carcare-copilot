// Screen 9: Ask Copilot. Questions about your own car, answered from its record.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { askCopilot } from '../api'
import { useApp } from '../AppState'
import { Card, Spinner } from '../components/ui'

const SUGGESTIONS = ['Can I wait on my brakes?', "What's due soon?", 'Do I have any recalls?', 'When is my next appointment?']
const SOURCE_ICON = { car: '🚗', item: '🔧', recall: '⚠️', promise: '⏸️', booking: '📅' }

// Where a source chip should take you, if anywhere.
function sourceLink(s) {
  if (s.type === 'item' && s.id?.startsWith('item:')) return `/item/${s.id.slice(5)}`
  if (s.type === 'booking') return '/outbox'
  return null
}

export default function AskCopilot() {
  const { car } = useApp()
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState([]) // oldest first
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function ask(text) {
    const q = text.trim()
    if (!q || busy) return
    setBusy(true); setError(''); setQuestion('')
    try {
      const res = await askCopilot(car.vin, q)
      setHistory((h) => [...h, res])
    } catch (e) {
      setError(e.status === 422 ? 'Please type a question (up to 500 characters).' : e.message)
      setQuestion(q)
    }
    setBusy(false)
  }

  return (
    <div className="narrow wide-ask">
      <h1>Ask Copilot 💬</h1>
      <p className="muted">Ask anything about your {car.year} {car.make} {car.model}. Answers come from your car's own record.</p>

      {history.length === 0 && (
        <div className="suggestions">
          {SUGGESTIONS.map((s) => <button key={s} className="add-chip" onClick={() => ask(s)}>{s}</button>)}
        </div>
      )}

      <div className="chat">
        {history.map((h, i) => (
          <div key={i} className="chat-turn">
            <div className="bubble me">{h.question}</div>
            <Card className={'bubble bot' + (h.outOfScope ? ' out' : '')}>
              {h.outOfScope && <div className="small muted">I can't help with that one.</div>}
              <p>{h.answer}</p>
              {h.sources?.length > 0 && (
                <div className="sources">
                  {h.sources.map((s) => {
                    const to = sourceLink(s)
                    const label = <>{SOURCE_ICON[s.type] || '📄'} {s.label}</>
                    return to
                      ? <Link key={s.id} to={to} className="source-chip">{label}</Link>
                      : <span key={s.id} className="source-chip">{label}</span>
                  })}
                </div>
              )}
              {h.note && <p className="small muted">{h.note}</p>}
            </Card>
          </div>
        ))}
        {busy && <Spinner text="Checking your car's record…" />}
      </div>

      {error && <p className="error">{error}</p>}
      <form className="ask-form" onSubmit={(e) => { e.preventDefault(); ask(question) }}>
        <input
          placeholder="e.g. Can I wait on my brakes?" maxLength={500} value={question}
          onChange={(e) => setQuestion(e.target.value)} autoFocus
        />
        <button className="btn" disabled={busy || !question.trim()}>Ask</button>
      </form>
      <p className="small muted center">Copilot only knows about this car. For anything urgent, call your service center.</p>
    </div>
  )
}
