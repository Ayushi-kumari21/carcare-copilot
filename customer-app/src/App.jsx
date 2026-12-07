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

function Header() {
  const { car, verified } = useApp()
  const navigate = useNavigate()
  const onDealer = useLocation().pathname.startsWith('/dealer')
  if (onDealer) {
    return (
      <header className="header">
        <div className="brand" onClick={() => navigate('/dealer')}><span className="logo-mark" aria-hidden="true">C</span>CarCare <b>Copilot</b> <span className="brand-tag">Dealer console</span></div>
        <nav><NavLink to={verified ? '/health' : '/'}>Customer app</NavLink></nav>
      </header>
    )
  }
  return (
    <header className="header">
      <div className="brand" onClick={() => navigate(verified ? '/health' : '/')}><span className="logo-mark" aria-hidden="true">C</span>CarCare <b>Copilot</b></div>
      <nav>
        {verified && car && <NavLink to="/health">My car</NavLink>}
        {verified && car && <NavLink to="/warning-light">Warning light</NavLink>}
        {verified && car && <NavLink to="/outbox">Outbox</NavLink>}
      </nav>
    </header>
  )
}

// The dealer console uses the full screen width; customer pages keep their own layout.
function Main({ children }) {
  const { pathname } = useLocation()
  const wide = pathname.startsWith('/dealer')
  // key = path, so each page fades in when you move between pages.
  return <main className={'container' + (wide ? ' wide' : '')}><div key={pathname} className="page">{children}</div></main>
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
