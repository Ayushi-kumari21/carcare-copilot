// Honest wording for messages: only say "sent" for what really goes out.
// delivery = { email, sms } from the health card (true only when Gmail / Twilio is set up for the demo contact).
// Everything else is only shown in the Outbox.
const NAME = { email: 'Email', sms: 'SMS' }

// Short label, e.g. for the alert banner: "Email and SMS sent", "Email sent · SMS in Outbox", "Saved in Outbox".
export function sentLabel(channels, delivery) {
  const real = channels.filter((c) => delivery?.[c])
  const onlyOutbox = channels.filter((c) => !delivery?.[c])
  if (real.length === 0) return 'Saved in Outbox'
  const sent = real.map((c) => NAME[c]).join(' and ') + ' sent'
  return onlyOutbox.length ? `${sent} · ${onlyOutbox.map((c) => NAME[c]).join(' and ')} in Outbox` : sent
}

// Sentence for the booking confirmation (email + SMS are recorded for every booking).
export function bookingSentence(delivery) {
  if (delivery?.email && delivery?.sms) return 'We sent a text and an email with the details.'
  if (delivery?.email) return 'We emailed you the details. You can also see them in your Outbox.'
  if (delivery?.sms) return 'We texted you the details. You can also see them in your Outbox.'
  return 'Your confirmation is in your Outbox.'
}
