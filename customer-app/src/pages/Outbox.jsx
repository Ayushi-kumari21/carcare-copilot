// Screen 7: Outbox. Every text and email the backend "sent" for this car (so judges can see it).
import { useEffect, useState } from 'react'
import { useApp } from '../AppState'
import { getOutbox } from '../api'
import { Card, Spinner, Icon } from '../components/ui'

const KIND_LABEL = { otp: 'Login code', deferral: 'Reminder set', booking: 'Booking', reminder: 'Reminder', alert: 'Urgency alert' }
const TIER = { critical: 'Critical', high: 'Urgent', medium: 'Plan soon' }

export default function Outbox() {
  const { car, verified, dataVersion } = useApp()
  const [messages, setMessages] = useState(null)

  useEffect(() => {
    if (car && verified) getOutbox(car.vin).then(setMessages).catch(() => setMessages([]))
  }, [car, verified, dataVersion])

  return (
    <>
      <h1>Outbox</h1>
      <p className="muted">Every text and email for this car. Ones marked "Sent" really went out; the rest are shown here for the demo.</p>
      {!(car && verified) && <Card className="center muted">Unlock a car to see its messages.</Card>}
      {car && verified && !messages && <Spinner />}
      {messages?.length === 0 && <Card className="center muted">No messages yet. Book a service or defer an item.</Card>}
      <div className="outbox-grid">
      {messages?.map((m) => (
        <Card key={m.id} className={'msg ' + m.channel}>
          <div className="row between small">
            <b><Icon name={m.channel === 'sms' ? 'chat' : 'outbox'} size={15} /> {m.channel === 'sms' ? 'SMS' : 'Email'} → {m.to}</b>
            <span className="muted">{new Date(m.createdAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
          </div>
          <div className="row small msg-meta">
            {m.kind && <span className="muted">{KIND_LABEL[m.kind] || m.kind}{m.kind === 'alert' && TIER[m.urgency] ? ` · ${TIER[m.urgency]}` : ''}</span>}
            {m.status === 'sent' && <span className="msg-status sent">Sent ✓</span>}
            {m.status === 'failed' && <span className="msg-status failed">Not delivered</span>}
            {m.status === 'recorded' && <span className="msg-status">Shown here only</span>}
          </div>
          {m.subject && <p><b>{m.subject}</b></p>}
          <p>{m.body}</p>
        </Card>
      ))}
      </div>
    </>
  )
}
