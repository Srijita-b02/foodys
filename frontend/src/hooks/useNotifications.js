import { useCallback, useEffect, useRef, useState } from 'react'
import { apiRequest } from '../api'
import { markLocally, newAlerts } from './notificationFeed'

export default function useNotifications(token) {
  const [feed, setFeed] = useState(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [toast, setToast] = useState(null)
  const previous = useRef(null)
  const revision = useRef(0)
  const writing = useRef(false)

  const refresh = useCallback(async () => {
    if (writing.current || document.hidden) return
    const request = ++revision.current
    try {
      const data = await apiRequest('/notifications/my', { token })
      // A newer fetch or a read action supersedes this snapshot.
      if (request !== revision.current) return
      const alerts = newAlerts(previous.current, data.notifications)
      previous.current = data.notifications
      if (alerts.length) setToast(alerts)
      setFeed(data)
      setError('')
    } catch {
      if (request === revision.current) setError('Couldn’t refresh notifications.')
    }
  }, [token])

  useEffect(() => {
    const version = revision
    const initial = setTimeout(refresh, 0)
    const timer = setInterval(refresh, 20000)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      ++version.current
      clearTimeout(initial)
      clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [refresh])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), 6000)
    return () => clearTimeout(timer)
  }, [toast])

  async function markRead(id) {
    if (writing.current) return false
    writing.current = true
    setSaving(true)
    const request = ++revision.current
    try {
      const path = id == null ? 'read-all' : id + '/read'
      await apiRequest('/notifications/' + path, { method: 'PATCH', token })
      if (request !== revision.current) return false
      setFeed(current => markLocally(current, id))
      setError('')
      return true
    } catch {
      setError('Couldn’t mark as read. Please try again.')
      return false
    } finally {
      writing.current = false
      setSaving(false)
    }
  }

  return { feed, error, saving, refresh, markRead, toast, dismiss: () => setToast(null) }
}
