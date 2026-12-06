// Confirmation pop-up after booking, OTP, "Not now" and demo actions (see showToast in AppState).
import { useApp } from '../AppState'

export default function Toast() {
  const { toast } = useApp()
  if (!toast) return null
  return <div key={toast.id} className="toast" role="status">{toast.text}</div>
}
