// Small shared building blocks so every screen looks the same.
export const URGENCY = {
  critical: { label: 'Fix now', color: 'var(--red)', bg: 'var(--red-bg)', icon: '🔴' },
  high: { label: 'Soon', color: 'var(--orange)', bg: 'var(--orange-bg)', icon: '🟠' },
  medium: { label: 'Plan it', color: 'var(--yellow)', bg: 'var(--yellow-bg)', icon: '🟡' },
  low: { label: 'Can wait', color: 'var(--green)', bg: 'var(--green-bg)', icon: '🟢' },
}

export function UrgencyBadge({ level }) {
  const u = URGENCY[level]
  return <span className="badge" style={{ color: u.color, background: u.bg }}>{u.icon} {u.label}</span>
}

export function Card({ children, className = '', ...rest }) {
  return <div className={'card ' + className} {...rest}>{children}</div>
}

export function Spinner({ text = 'Loading…' }) {
  return <div className="spinner"><span className="dot" /> {text}</div>
}

export const money = (n) => '$' + n.toLocaleString()
