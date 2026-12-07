// Shared app state: the current car (from the VIN lookup) and whether the owner is verified.
// Bookings, deferrals and the outbox live on the backend (see api.js).
import { createContext, useContext, useState } from 'react'

const Ctx = createContext(null)

export function AppStateProvider({ children }) {
  const [car, setCar] = useState(null) // public car info from VIN lookup
  const [verified, setVerified] = useState(!!sessionStorage.getItem('otpToken'))
  // Bumped after demo actions (simulate time) so screens re-fetch their data.
  const [dataVersion, setDataVersion] = useState(0)
  const refreshAll = () => setDataVersion((v) => v + 1)
  // Ask Copilot conversation, shared by the chat bubble and the /ask page.
  const [chat, setChat] = useState([])
  // Small confirmation pop-up ("toast") at the bottom of the screen.
  const [toast, setToast] = useState(null)
  const showToast = (text) => {
    const id = Date.now()
    setToast({ id, text })
    setTimeout(() => setToast((t) => (t?.id === id ? null : t)), 3200)
  }

  function unlock(token) {
    sessionStorage.setItem('otpToken', token)
    setVerified(true)
  }

  function reset() {
    sessionStorage.removeItem('otpToken')
    setCar(null); setVerified(false); setChat([])
  }

  return (
    <Ctx.Provider value={{ car, setCar, verified, unlock, reset, dataVersion, refreshAll, chat, setChat, toast, showToast }}>
      {children}
    </Ctx.Provider>
  )
}

export const useApp = () => useContext(Ctx)
