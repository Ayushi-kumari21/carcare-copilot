// Screen 7: Outbox. Every SMS and email the app "sent" (so judges can see it).
import { useApp } from '../AppState'
import { Card } from '../components/ui'

export default function Outbox() {
  const { outbox } = useApp()
  return (
    <>
      <h1>Outbox</h1>
      <p className="muted">Texts and emails sent to the customer during this demo.</p>
      {outbox.length === 0 && <Card className="center muted">No messages yet. Book a service or defer an item.</Card>}
      {outbox.map((m) => (
        <Card key={m.id} className={'msg ' + m.channel}>
          <div className="row between small">
            <b>{m.channel === 'sms' ? '💬 SMS' : '✉️ Email'} → {m.to}</b>
            <span className="muted">{m.time.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
          </div>
          <p>{m.text}</p>
        </Card>
      ))}
    </>
  )
}
