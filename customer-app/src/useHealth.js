import { useCallback, useEffect, useState } from 'react'
import { getHealth } from './api'
import { useApp } from './AppState'

// Loads the private car-health data for the current VIN.
// Call reload() after something changes on the server (e.g. a new mileage reading).
export function useHealth() {
  const { car, dataVersion } = useApp()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const reload = useCallback(() => {
    if (!car) return
    getHealth(car.vin).then(setData).catch((e) => setError(e.message))
  }, [car])
  useEffect(() => { reload() }, [reload, dataVersion])
  return { data, error, reload }
}
