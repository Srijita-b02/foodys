import { useEffect, useRef, useState } from 'react'
import { apiRequest } from '../api'

export default function ShareLocation({ id, token }) {
  const [active, setActive] = useState(false)
  const [status, setStatus] = useState('')
  const pending = useRef(Promise.resolve())

  useEffect(() => {
    if (!active) return
    let stopped = false
    let attemptedUpload = false
    let timer
    const path = '/deliveries/' + id + '/location'
    function fail(message) {
      if (stopped) return
      setActive(false)
      setStatus(message)
    }
    function locate() {
      navigator.geolocation.getCurrentPosition(({ coords }) => {
        if (stopped) return
        const body = { latitude: coords.latitude, longitude: coords.longitude }
        pending.current = pending.current.then(async () => {
          if (stopped) return
          attemptedUpload = true
          await apiRequest(path, { method: 'PATCH', token, body })
          if (stopped) return
          setStatus('Sharing · Updated ' + new Date().toLocaleTimeString())
          timer = setTimeout(locate, 10000)
        }).catch(error => fail(error.message))
      }, error => {
        const reason = {
          1: 'Location access denied',
          2: 'Location unavailable',
          3: 'Location request timed out',
        }[error.code] ?? 'Location request failed'
        fail(`${reason} (code ${error.code}). ${error.message}`)
      }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 })
    }
    locate()
    return () => {
      stopped = true
      clearTimeout(timer)
      if (!attemptedUpload) return
      // Clear after any in-flight upload, so a late response cannot restore the pin.
      pending.current = pending.current.then(() =>
        apiRequest(path, { method: 'PATCH', token })
      ).catch(() => setStatus(message => message + ' The last pin may remain visible for up to a minute.'))
    }
  }, [active, id, token])

  return <section className="location-controls">
    <strong>Live location</strong>
    <p>Share this device’s position with the donor. Keep Deliveries open. Leaving this page or completing the delivery stops sharing.</p>
    <button type="button" onClick={() => {
      if (!navigator.geolocation || !window.isSecureContext) {
        setStatus('Location requires HTTPS or localhost and browser support.')
        return
      }
      setStatus(active ? 'Sharing stopped.' : 'Finding your location…')
      setActive(!active)
    }}>{active ? 'Stop sharing' : 'Share live location'}</button>
    <p role="status">{status}</p>
  </section>
}
