import { BrowserRouter, Routes, Route, Navigate, NavLink, useNavigate, useLocation } from 'react-router-dom'
import { AppStateProvider, useApp } from './AppState'
import VinScreen from './pages/VinScreen'
import UnlockScreen from './pages/UnlockScreen'
import HealthCard from './pages/HealthCard'
import ItemDetail from './pages/ItemDetail'
import Booking from './pages/Booking'
import Outbox from './pages/Outbox'
import WarningLight from './pages/WarningLight'
import AskCopilot from './pages/AskCopilot'
import DealerConsole from './pages/DealerConsole'
import Recalls from './pages/Recalls'
import DemoBar from './components/DemoBar'
import ChatWidget from './components/ChatWidget'
import Toast from './components/Toast'

// Private pages: only visible after OTP. Otherwise send the user to unlock.
function Private({ children }) {
  const { car, verified } = useApp()
  if (!car) return <Navigate to="/" replace />
  if (!verified) return <Navigate to="/unlock" replace />
  return children
}

// Small line icons for the side navigation.
const ICONS = {
  car: 'M5 17h14M6 17v2M18 17v2M4 13l2-5.5A2 2 0 0 1 7.9 6h8.2a2 2 0 0 1 1.9 1.5L20 13v4H4v-4Zm0 0h16M7.5 14.5h.01M16.5 14.5h.01',
  recall: 'M12 3 2 20h20L12 3Zm0 6v5m0 3h.01',
  light: 'M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9V16h7v-2.1A6 6 0 0 0 12 3Z',
  outbox: 'M4 5h16v14H4zM4 6l8 7 8-7',
  dash: 'M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-8 9a8 8 0 0 1 16 0',
}
function Icon({ name }) {
  return (
    <svg className="nav-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICONS[name]} /></svg>
  )
}

const PAGE_TITLES = [
  ['/dealer', 'Service', 'Dealer console'], ['/health', 'My car', 'Health card'], ['/item', 'My car', 'Service item'],
  ['/book', 'My car', 'Book service'], ['/recalls', 'My car', 'Recalls'], ['/warning-light', 'Tools', 'Warning light'],
  ['/ask', 'Tools', 'Ask Techy'], ['/outbox', 'Messages', 'Outbox'], ['/unlock', 'Welcome', 'Verify ownership'],
  ['/', 'Welcome', 'Look up your car'],
]

// Laptop only: a white bar above each page with where you are and who is signed in.
function TopBar() {
  const { car, verified } = useApp()
  const { pathname } = useLocation()
  const [, section, title] = PAGE_TITLES.find(([p]) => (p === '/' ? pathname === '/' : pathname.startsWith(p)))
  const onDealer = pathname.startsWith('/dealer')
  return (
    <div className="topbar">
      <div className="crumbs"><span>{section}</span><span className="crumb-sep">/</span><b>{title}</b></div>
      <div className="topbar-right">
        {onDealer ? <><span className="avatar">SD</span><span className="who">Service director</span></>
          : verified && car ? <><span className="avatar"><Icon name="car" /></span><span className="who">{car.year} {car.make} {car.model}</span></>
          : <span className="who muted">Not signed in</span>}
      </div>
    </div>
  )
}

function Header() {
  const { car, verified } = useApp()
  const navigate = useNavigate()
  const onDealer = useLocation().pathname.startsWith('/dealer')
  const brand = (to) => (
    <div className="brand" onClick={() => navigate(to)}><span className="logo-mark" aria-hidden="true">C</span>CarCare <b>Copilot</b></div>
  )
  if (onDealer) {
    return (
      <header className="header">
        {brand('/dealer')}
        <nav>
          <span className="nav-section">Service</span>
          <NavLink to="/dealer"><Icon name="dash" />Dealer console</NavLink>
          <span className="nav-section">Switch view</span>
          <NavLink to={verified ? '/health' : '/'} end><Icon name="user" />Customer app</NavLink>
        </nav>
      </header>
    )
  }
  return (
    <header className="header">
      {brand(verified ? '/health' : '/')}
      <nav>
        {!(verified && car) && <span className="nav-section">Get started</span>}
        {!(verified && car) && <NavLink to="/" end><Icon name="car" />Look up your car</NavLink>}
        {verified && car && <span className="nav-section">My car</span>}
        {verified && car && <NavLink to="/health"><Icon name="car" />My car</NavLink>}
        {verified && car && <NavLink to="/recalls"><Icon name="recall" />Recalls</NavLink>}
        {verified && car && <span className="nav-section">Tools</span>}
        {verified && car && <NavLink to="/warning-light"><Icon name="light" />Warning light</NavLink>}
        {verified && car && <NavLink to="/outbox"><Icon name="outbox" />Outbox</NavLink>}
      </nav>
    </header>
  )
}

// The dealer console uses the full screen width; customer pages keep their own layout.
function Main({ children }) {
  const { pathname } = useLocation()
  const wide = pathname.startsWith('/dealer')
  // key = path, so each page fades in when you move between pages.
  return (
    <div className="shell-main">
      <TopBar />
      <main className={'container' + (wide ? ' wide' : '')}><div key={pathname} className="page">{children}</div></main>
    </div>
  )
}

export default function App() {
  return (
    <AppStateProvider>
      <BrowserRouter>
        <Header />
        <DemoBar />
        <Main>
          <Routes>
            <Route path="/" element={<VinScreen />} />
            <Route path="/unlock" element={<UnlockScreen />} />
            <Route path="/health" element={<Private><HealthCard /></Private>} />
            <Route path="/item/:id" element={<Private><ItemDetail /></Private>} />
            <Route path="/book" element={<Private><Booking /></Private>} />
            <Route path="/warning-light" element={<Private><WarningLight /></Private>} />
            <Route path="/ask" element={<Private><AskCopilot /></Private>} />
            <Route path="/recalls" element={<Private><Recalls /></Private>} />
            <Route path="/dealer" element={<DealerConsole />} />
            <Route path="/outbox" element={<Outbox />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </Main>
        <ChatWidget />
        <Toast />
      </BrowserRouter>
    </AppStateProvider>
  )
}
