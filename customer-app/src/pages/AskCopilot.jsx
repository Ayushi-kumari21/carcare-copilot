// Screen 9: Ask Copilot, shown to customers as "Techy". Questions about your own car, answered from its record.
// The same conversation shows in the floating chat bubble (components/ChatWidget.jsx) and on /ask.
import { useEffect, useRef, useState } from 'react'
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

// The conversation itself: suggestions, messages with source chips, and the question box.
// onNavigate lets the chat bubble close itself when a source chip opens another page.
export function CopilotChat({ compact = false, onNavigate }) {
  const { car, chat, setChat } = useApp()
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const endRef = useRef(null)
  const history = chat.filter((h) => h.vin === car.vin) // only this car's conversation

  useEffect(() => { endRef.current?.scrollIntoView({ block: 'end' }) }, [history.length, busy])

  async function ask(text) {
    const q = text.trim()
    if (!q || busy) return
    setBusy(true); setError(''); setQuestion('')
    try {
      const res = await askCopilot(car.vin, q)
      setChat((h) => [...h, { ...res, vin: car.vin }])
    } catch (e) {
      setError(e.status === 422 ? 'Please type a question (up to 500 characters).' : e.message)
      setQuestion(q)
    }
    setBusy(false)
  }

  return (
    <div className={'copilot' + (compact ? ' compact' : '')}>
      <div className="chat">
        <div className="chat-turn">
          <div className="bubble bot card">
            <p>Hi, I'm Techy. Ask me anything about your car.</p>
            <p className="small muted">I answer from your {car.year} {car.make} {car.model}'s own record.</p>
          </div>
        </div>
        {history.length === 0 && (
          <div className="suggestions">
            {SUGGESTIONS.map((s) => <button key={s} className="add-chip" onClick={() => ask(s)}>{s}</button>)}
          </div>
        )}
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
                      ? <Link key={s.id} to={to} className="source-chip" onClick={onNavigate}>{label}</Link>
                      : <span key={s.id} className="source-chip">{label}</span>
                  })}
                </div>
              )}
              {h.note && <p className="small muted">{h.note}</p>}
            </Card>
          </div>
        ))}
        {busy && <Spinner text="Checking your car's record…" />}
        <div ref={endRef} />
      </div>

      {error && <p className="error small">{error}</p>}
      <form className="ask-form" onSubmit={(e) => { e.preventDefault(); ask(question) }}>
        <input
          placeholder="e.g. Can I wait on my brakes?" maxLength={500} value={question}
          onChange={(e) => setQuestion(e.target.value)} autoFocus
        />
        <button className="btn" disabled={busy || !question.trim()} aria-label="Send">{compact ? '➤' : 'Ask'}</button>
      </form>
      <p className="small muted center chat-foot">Techy only knows about this car. For anything urgent, call your service center.</p>
    </div>
  )
}

export default function AskCopilot() {
  const { car } = useApp()
  return (
    <div className="narrow wide-ask">
      <h1>Ask Techy 🤖</h1>
      <p className="muted">Ask anything about your {car.year} {car.make} {car.model}. Techy is your car assistant and answers from your car's own record.</p>
      <CopilotChat />
    </div>
  )
}
