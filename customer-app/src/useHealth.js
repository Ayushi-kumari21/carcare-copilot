import { useEffect, useState } from 'react'
import { getHealth } from './api'
import { useApp } from './AppState'

// Loads the private car-health data for the current VIN.
export function useHealth() {
  const { car } = useApp()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!car) return
    getHealth(car.vin).then(setData).catch((e) => setError(e.message))
  }, [car])
  return { data, error }
}
