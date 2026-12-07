// Floating "Ask Techy" bubble (Techy = the Ask Copilot bot) (bottom-right), like the chat widgets in other apps.
// Shown on the private customer pages after unlock; not on VIN/unlock, /ask or /dealer.
import { useState } from 'react'
import { useLocation } from 'react-router-dom'
import { useApp } from '../AppState'
import { CopilotChat } from '../pages/AskCopilot'
import { Icon } from './ui'

const HIDDEN_ON = ['/', '/unlock', '/ask', '/dealer']

export default function ChatWidget() {
  const { car, verified } = useApp()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)

  if (!car || !verified || HIDDEN_ON.includes(pathname)) return null

  if (!open) {
    return (
      <button className="chat-fab" onClick={() => setOpen(true)} aria-label="Ask Techy" title="Ask Techy">
        <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
          <path fill="currentColor" d="M12 3C6.5 3 2 6.6 2 11c0 2.4 1.3 4.5 3.4 6l-.9 3.3c-.1.4.3.7.7.5L9.3 19c.9.2 1.8.3 2.7.3 5.5 0 10-3.6 10-8.1S17.5 3 12 3Z" />
          <circle cx="8" cy="11" r="1.3" className="fab-dot" /><circle cx="12" cy="11" r="1.3" className="fab-dot" /><circle cx="16" cy="11" r="1.3" className="fab-dot" />
        </svg>
      </button>
    )
  }

  return (
    <div className="chat-panel" role="dialog" aria-label="Techy, your car assistant">
      <div className="chat-head">
        <div>
          <b className="with-ic"><Icon name="sparkle" /> Techy</b>
          <div className="chat-sub">Your car assistant · {car.year} {car.make} {car.model}</div>
        </div>
        <button className="chat-close" onClick={() => setOpen(false)} aria-label="Close">✕</button>
      </div>
      <div className="chat-body">
        <CopilotChat compact onNavigate={() => setOpen(false)} />
      </div>
    </div>
  )
}
