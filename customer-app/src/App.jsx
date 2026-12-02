import { BrowserRouter, Routes, Route, Navigate, NavLink, useNavigate } from 'react-router-dom'
import { AppStateProvider, useApp } from './AppState'
import { resetDemo } from './api'
import VinScreen from './pages/VinScreen'
import UnlockScreen from './pages/UnlockScreen'
import HealthCard from './pages/HealthCard'
import ItemDetail from './pages/ItemDetail'
import Booking from './pages/Booking'
import Outbox from './pages/Outbox'
import WarningLight from './pages/WarningLight'

// Private pages: only visible after OTP. Otherwise send the user to unlock.
function Private({ children }) {
  const { car, verified } = useApp()
  if (!car) return <Navigate to="/" replace />
  if (!verified) return <Navigate to="/unlock" replace />
  return children
}

function Header() {
  const { car, verified, outbox, reset } = useApp()
  const navigate = useNavigate()
  return (
    <header className="header">
      <div className="brand" onClick={() => navigate(verified ? '/health' : '/')}>🚗 CarCare <b>Copilot</b></div>
      <nav>
        {verified && car && <NavLink to="/health">My car</NavLink>}
        {verified && car && <NavLink to="/warning-light">Warning light</NavLink>}
        <NavLink to="/outbox">Outbox{outbox.length > 0 && <span className="pill">{outbox.length}</span>}</NavLink>
        <button className="link" onClick={() => { resetDemo(); reset(); navigate('/') }}>Reset</button>
      </nav>
    </header>
  )
}

export default function App() {
  return (
    <AppStateProvider>
      <BrowserRouter>
        <Header />
        <main className="container">
          <Routes>
            <Route path="/" element={<VinScreen />} />
            <Route path="/unlock" element={<UnlockScreen />} />
            <Route path="/health" element={<Private><HealthCard /></Private>} />
            <Route path="/item/:id" element={<Private><ItemDetail /></Private>} />
            <Route path="/book" element={<Private><Booking /></Private>} />
            <Route path="/warning-light" element={<Private><WarningLight /></Private>} />
            <Route path="/outbox" element={<Outbox />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </main>
      </BrowserRouter>
    </AppStateProvider>
  )
}
