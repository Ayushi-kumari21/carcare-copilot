// Small shared building blocks so every screen looks the same.
export const URGENCY = {
  critical: { label: 'Fix now', color: 'var(--red)', bg: 'var(--red-bg)', icon: '!' },
  high: { label: 'Soon', color: 'var(--orange)', bg: 'var(--orange-bg)', icon: '⏱' },
  medium: { label: 'Plan it', color: 'var(--yellow)', bg: 'var(--yellow-bg)', icon: '◷' },
  low: { label: 'Can wait', color: 'var(--green)', bg: 'var(--green-bg)', icon: '✓' },
}

export function UrgencyBadge({ level }) {
  const u = URGENCY[level]
  return (
    <span className={'badge badge-' + level} style={{ color: u.color, background: u.bg }}>
      <span className="badge-icon" style={{ background: u.color }}>{u.icon}</span>{u.label}
    </span>
  )
}

export function Card({ children, className = '', ...rest }) {
  return <div className={'card ' + className} {...rest}>{children}</div>
}

// Loading state: a few shimmering placeholder blocks instead of a blank screen.
export function Spinner({ text = 'Loading…' }) {
  return (
    <div className="skeleton-wrap" aria-busy="true">
      <div className="spinner"><span className="dot" /> {text}</div>
      <div className="skeleton sk-title" />
      <div className="skeleton sk-card" />
      <div className="skeleton sk-card short" />
    </div>
  )
}

// Ring gauge: value 0..1, coloured by tone (green | amber | red).
export function Ring({ value, tone = 'green', size = 92, children }) {
  const r = 40, c = 2 * Math.PI * r
  const color = { green: 'var(--green)', amber: 'var(--orange)', red: 'var(--red)' }[tone]
  return (
    <div className="ring" style={{ width: size, height: size }}>
      <svg viewBox="0 0 100 100" width={size} height={size}>
        <circle cx="50" cy="50" r={r} fill="none" stroke="var(--border)" strokeWidth="9" />
        <circle cx="50" cy="50" r={r} fill="none" stroke={color} strokeWidth="9" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - Math.max(0, Math.min(1, value)))}
          transform="rotate(-90 50 50)" className="ring-arc" />
      </svg>
      <div className="ring-center">{children}</div>
    </div>
  )
}

export const money = (n) => '$' + n.toLocaleString()
