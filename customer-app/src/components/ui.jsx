// Small shared building blocks so every screen looks the same.
export const URGENCY = {
  critical: { label: 'Fix now', color: 'var(--red)', bg: 'var(--red-bg)', icon: '!' },
  high: { label: 'Soon', color: 'var(--orange)', bg: 'var(--orange-bg)', icon: '⏱' },
  medium: { label: 'Plan it', color: 'var(--yellow)', bg: 'var(--yellow-bg)', icon: '◷' },
  low: { label: 'Can wait', color: 'var(--green)', bg: 'var(--green-bg)', icon: '✓' },
}

// overdue: past its due point but not a safety emergency, so say "Overdue" rather than "Soon".
export function UrgencyBadge({ level, overdue = false }) {
  const u = overdue && level !== 'critical' && level !== 'low' ? { ...URGENCY.high, label: 'Overdue' } : URGENCY[level]
  return (
    <span className={'badge badge-' + (overdue && level !== 'critical' && level !== 'low' ? 'high' : level)} style={{ color: u.color, background: u.bg }}>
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

// Line icons (24x24, stroke) used across the app instead of emojis in headings and labels.
const ICON_PATHS = {
  car: 'M5 17h14M6 17v2M18 17v2M4 13l2-5.5A2 2 0 0 1 7.9 6h8.2a2 2 0 0 1 1.9 1.5L20 13v4H4v-4Zm0 0h16M7.5 14.5h.01M16.5 14.5h.01',
  alert: 'M12 3 2 20h20L12 3Zm0 6v5m0 3h.01',
  light: 'M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9V16h7v-2.1A6 6 0 0 0 12 3Z',
  outbox: 'M4 5h16v14H4zM4 6l8 7 8-7',
  dash: 'M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-8 9a8 8 0 0 1 16 0',
  lock: 'M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3',
  calendar: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4',
  pause: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM10 9v6M14 9v6',
  store: 'M4 10v10h16V10M3 10l2-6h14l2 6H3Zm6 10v-5h6v5',
  wrench: 'M14.5 6.5a4 4 0 0 0 5 5L13 18a2.1 2.1 0 0 1-3-3l6.5-6.5a4 4 0 0 0-2-2ZM6 6l3 3M4 4l2 2',
  ruler: 'M3 17 17 3l4 4L7 21l-4-4Zm4-4 2 2m1-5 2 2m1-5 2 2',
  camera: 'M4 8h3l2-3h6l2 3h3v11H4V8Zm8 9a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z',
  chat: 'M4 5h16v11H9l-5 4V5Z',
  sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
  sunset: 'M17 18a5 5 0 0 0-10 0M12 9V3M4.2 10.2l1.4 1.4M1 18h2M21 18h2M18.4 11.6l1.4-1.4M23 22H1M8 6l4-4 4 4',
  bulb: 'M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9V16h7v-2.1A6 6 0 0 0 12 3Z',
  check: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm-4-9 3 3 5-6',
  sparkle: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3ZM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z',
  note: 'M6 3h9l4 4v14H6zM14 3v5h5M9 13h6M9 17h6',
  logout: 'M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10',
  database: 'M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3ZM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-13v5l3 2',
}
export function Icon({ name, size = 18, className = '' }) {
  return (
    <svg className={'ic ' + className} viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICON_PATHS[name]} /></svg>
  )
}
