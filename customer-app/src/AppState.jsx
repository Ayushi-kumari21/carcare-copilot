// Shared app state: current VIN, verified flag, bookings, deferrals and outbox.
import { createContext, useContext, useState } from 'react'

const Ctx = createContext(null)

export function AppStateProvider({ children }) {
  const [car, setCar] = useState(null) // public car info from VIN lookup
  const [verified, setVerified] = useState(!!sessionStorage.getItem('otpToken'))
  const [bookings, setBookings] = useState([])
  const [deferrals, setDeferrals] = useState([])
  const [outbox, setOutbox] = useState([])

  function sendMessage(channel, to, text) {
    setOutbox((o) => [{ id: Date.now() + Math.random(), channel, to, text, time: new Date() }, ...o])
  }

  function unlock(token) {
    sessionStorage.setItem('otpToken', token)
    setVerified(true)
  }

  function reset() {
    sessionStorage.removeItem('otpToken')
    setCar(null); setVerified(false); setBookings([]); setDeferrals([]); setOutbox([])
  }

  return (
    <Ctx.Provider value={{
      car, setCar, verified, unlock, reset,
      bookings, setBookings, deferrals, setDeferrals, outbox, sendMessage,
    }}>
      {children}
    </Ctx.Provider>
  )
}

export const useApp = () => useContext(Ctx)
