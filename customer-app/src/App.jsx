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
import { Icon } from './components/ui'

// Private pages: only visible after OTP. Otherwise send the user to unlock.
function Private({ children }) {
  const { car, verified } = useApp()
  if (!car) return <Navigate to="/" replace />
  if (!verified) return <Navigate to="/unlock" replace />
  return children
}

const PAGE_TITLES = [
  ['/dealer', 'Service', 'Dealer console'], ['/health', 'My car', 'Health card'], ['/item', 'My car', 'Service item'],
  ['/book', 'My car', 'Book service'], ['/recalls', 'My car', 'Recalls'], ['/warning-light', 'Tools', 'Warning light'],
  ['/ask', 'Tools', 'Ask Techy'], ['/outbox', 'Messages', 'Outbox'], ['/unlock', 'Welcome', 'Verify ownership'],
  ['/', 'Welcome', 'Look up your car'],
]

// Laptop only: a white bar above each page with where you are and who is signed in.
// Sign out: forget the OTP session and the car on this device, back to the start.
function useSignOut() {
  const { reset, showToast } = useApp()
  const navigate = useNavigate()
  return () => { reset(); navigate('/'); showToast('Signed out.') }
}

function TopBar() {
  const { car, verified } = useApp()
  const { pathname } = useLocation()
  const signOut = useSignOut()
  // Unknown address (it redirects home): fall back to the first title instead of crashing.
  const [, section, title] = PAGE_TITLES.find(([p]) => (p === '/' ? pathname === '/' : pathname.startsWith(p))) || PAGE_TITLES[0]
  const onDealer = pathname.startsWith('/dealer')
  return (
    <div className="topbar">
      <div className="crumbs"><span>{section}</span><span className="crumb-sep">/</span><b>{title}</b></div>
      <div className="topbar-right">
        {onDealer ? <><span className="avatar">SD</span><span className="who">Service director</span></>
          : verified && car ? <><span className="avatar"><Icon name="car" className="nav-icon" /></span><span className="who">{car.year} {car.make} {car.model}</span></>
          : <span className="who muted">Not signed in</span>}
        {!onDealer && verified && (
          <button className="signout" onClick={signOut} title="Sign out"><Icon name="logout" size={16} /> Sign out</button>
        )}
      </div>
    </div>
  )
}

function Header() {
  const { car, verified } = useApp()
  const navigate = useNavigate()
  const signOut = useSignOut()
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
          <NavLink to="/dealer"><Icon name="dash" className="nav-icon" />Dealer console</NavLink>
          <span className="nav-section">Switch view</span>
          <NavLink to={verified ? '/health' : '/'} end><Icon name="user" className="nav-icon" />Customer app</NavLink>
        </nav>
      </header>
    )
  }
  return (
    <header className="header">
      {brand(verified ? '/health' : '/')}
      <nav>
        {!(verified && car) && <span className="nav-section">Get started</span>}
        {!(verified && car) && <NavLink to="/" end><Icon name="car" className="nav-icon" />Look up your car</NavLink>}
        {verified && car && <span className="nav-section">My car</span>}
        {verified && car && <NavLink to="/health"><Icon name="car" className="nav-icon" />My car</NavLink>}
        {verified && car && <NavLink to="/recalls"><Icon name="alert" className="nav-icon" />Recalls</NavLink>}
        {verified && car && <span className="nav-section">Tools</span>}
        {verified && car && <NavLink to="/warning-light"><Icon name="light" className="nav-icon" />Warning light</NavLink>}
        {verified && car && <NavLink to="/outbox"><Icon name="outbox" className="nav-icon" />Outbox</NavLink>}
        {verified && <button className="nav-signout" onClick={signOut}><Icon name="logout" className="nav-icon" />Sign out</button>}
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
