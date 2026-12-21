import { useEffect, useState } from 'react'

export default function DeliveryMap({ allocation }) {
  const { latitude, longitude, location_at, ngo_member_name } = allocation
  const [show, setShow] = useState(false)
  const [expired, setExpired] = useState(null)
  useEffect(() => {
    if (!location_at) return
    const timeout = setTimeout(() => setExpired(location_at), 45000)
    return () => clearTimeout(timeout)
  }, [location_at])

  if (latitude == null || longitude == null || expired === location_at) {
    return <p>In transit · No recent location shared.</p>
  }
  const bounds = [longitude - 0.01, latitude - 0.007, longitude + 0.01, latitude + 0.007]
  const query = new URLSearchParams({
    bbox: bounds.join(','), layer: 'mapnik', marker: [latitude, longitude].join(','),
  })
  return <section className="location-controls">
    <strong>{ngo_member_name} · In transit</strong>
    <p>Location updated {new Date(location_at).toLocaleTimeString()}</p>
    <button type="button" aria-expanded={show} onClick={() => setShow(!show)}>
      {show ? 'Hide map' : 'View live map'}
    </button>
    {show ? <iframe title={'Delivery location for ' + allocation.food_name}
      referrerPolicy="no-referrer" src={'https://www.openstreetmap.org/export/embed.html?' + query} />
      : <p>Opening the map sends the displayed coordinates to OpenStreetMap.</p>}
  </section>
}
