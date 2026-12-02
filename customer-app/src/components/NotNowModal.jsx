// Screen 5: "Not now" popup. Pick a reason -> see a matching fix -> or sign a deferral contract.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { declineReasons } from '../mockData'
import { useApp } from '../AppState'
import { createDecline } from '../api'
import { money } from './ui'

function addDays(days) {
  const d = new Date(); d.setDate(d.getDate() + days)
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

export default function NotNowModal({ item, onClose }) {
  const { car, setDeferrals, sendMessage } = useApp()
  const navigate = useNavigate()
  const [reason, setReason] = useState(null)
  const [step, setStep] = useState('reason') // reason -> fix -> contract -> done
  const cheapest = [...item.options].sort((a, b) => a.price - b.price)[0]
  const remindDate = addDays(30)
  const remindMiles = 1000

  const fixes = {
    cost: {
      title: 'Here’s a cheaper way',
      text: `The ${cheapest.label} option is ${money(cheapest.price)}. You can also split it into 3 payments of ${money(Math.ceil(cheapest.price / 3))}.`,
      cta: 'Book the cheaper option',
      go: () => navigate('/book', { state: { itemIds: [item.id], optionId: cheapest.id } }),
    },
    time: {
      title: 'We can work around you',
      text: 'Saturday slots are open, and this job takes under an hour. Free shuttle or pickup available.',
      cta: 'See Saturday slots',
      go: () => navigate('/book', { state: { itemIds: [item.id] } }),
    },
    trust: {
      title: 'Here’s the evidence',
      text: `${item.finding} ${item.why} Waiting 6 months could cost ${money(item.skipCost[6].max)}.`,
      cta: 'OK, book it',
      go: () => navigate('/book', { state: { itemIds: [item.id] } }),
    },
  }

  async function signContract() {
    await createDecline({ vin: car.vin, itemId: item.id, reason, deferred: true, until: remindDate, miles: remindMiles })
    setDeferrals((d) => [...d, {
      itemId: item.id, itemName: item.name, reason, until: remindDate, miles: remindMiles, signedAt: new Date(),
    }])
    sendMessage('sms', 'Sarah', `CarCare: You deferred "${item.name}". We'll remind you on ${remindDate} or in ${remindMiles} mi, whichever comes first.`)
    setStep('done')
  }

  const fix = reason && fixes[reason]

  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <button className="close" onClick={onClose}>✕</button>

        {step === 'reason' && (
          <>
            <h2>No problem. What's holding you back?</h2>
            <div className="stack">
              {declineReasons.map((r) => (
                <button key={r.id} className="btn ghost full" onClick={() => { setReason(r.id); setStep('fix'); createDecline({ vin: car.vin, itemId: item.id, reason: r.id, deferred: false }) }}>{r.label}</button>
              ))}
            </div>
          </>
        )}

        {step === 'fix' && fix && (
          <>
            <h2>{fix.title}</h2>
            <p>{fix.text}</p>
            <button className="btn full" onClick={fix.go}>{fix.cta}</button>
            <button className="btn ghost full" onClick={() => setStep('contract')}>Still defer</button>
          </>
        )}

        {step === 'contract' && (
          <>
            <h2>📝 Deferral contract</h2>
            <div className="contract">
              <div className="row between"><span>Service</span><b>{item.name}</b></div>
              <div className="row between"><span>Price locked at</span><b>{money(item.costNow)}</b></div>
              <div className="row between"><span>Remind me</span><b>{remindDate} or +{remindMiles} mi</b></div>
              <div className="row between"><span>Risk if I wait 3 mo</span><b className="red">{item.skipCost[3].risk}</b></div>
            </div>
            <p className="small muted">We'll hold today's price until the reminder date and text you once. No spam.</p>
            <button className="btn full" onClick={signContract}>I agree, remind me later</button>
          </>
        )}

        {step === 'done' && (
          <>
            <h2>✅ Got it</h2>
            <p>We'll remind you on <b>{remindDate}</b>. A confirmation text is in your outbox.</p>
            <button className="btn full" onClick={() => navigate('/health')}>Back to my car</button>
          </>
        )}
      </div>
    </div>
  )
}
