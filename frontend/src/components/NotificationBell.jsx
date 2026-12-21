import { useEffect, useRef, useState } from 'react'
import useNotifications from '../hooks/useNotifications'
import { destination } from '../hooks/notificationFeed'
import './NotificationBell.css'

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export default function NotificationBell({ token, role, onNavigate }) {
  const { feed, error, saving, refresh, markRead, toast, dismiss } = useNotifications(token)
  const [open, setOpen] = useState(false)
  const root = useRef(null)
  const trigger = useRef(null)
  const count = feed?.unread_count ?? 0

  useEffect(() => {
    if (!open) return
    function outside(event) {
      if (!root.current?.contains(event.target)) setOpen(false)
    }
    function escape(event) {
      if (event.key === 'Escape') {
        setOpen(false)
        trigger.current?.focus()
      }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  async function visit(item) {
    if (!item.is_read && !(await markRead(item.id))) return
    setOpen(false)
    dismiss()
    onNavigate(destination(role, item))
    trigger.current?.focus()
  }

  return <div className="notifications" ref={root}>
    <button className="bell-toggle" ref={trigger} aria-expanded={open}
      aria-label={`Notifications, ${count} unread`} onClick={() => {
        dismiss()
        if (!open) refresh()
        setOpen(!open)
      }}>
      <svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M18 9a6 6 0 0 0-12 0c0 5-2 6-2 8h16c0-2-2-3-2-8Z M10 20a2.5 2.5 0 0 0 4 0 M12 2v1"/>
      </svg>
      {count > 0 && <span>{count > 99 ? '99+' : count}</span>}
    </button>
    {open && <section className="bell-panel" aria-label="Notifications">
      <header>
        <strong>Notifications</strong>
        <button disabled={saving || !count} onClick={() => markRead()}>Mark all as read</button>
      </header>
      {error && <p role="alert">{error} <button onClick={refresh}>Retry</button></p>}
      {!error && !feed && <p role="status">Loading notifications…</p>}
      {!error && feed?.notifications.length === 0 && <p>No notifications yet. Pickup and delivery updates will appear here.</p>}
      {feed?.notifications.map(item =>
        <button key={item.id} disabled={saving} className="bell-row" onClick={() => visit(item)}>
          <strong>{!item.is_read && <span aria-label="Unread" role="img">● </span>}{item.title}</strong>
          {item.message}
          <time dateTime={item.created_at}>{dateFormat.format(new Date(item.created_at))}</time>
        </button>
      )}
      {count > 20 && <p>Showing the 20 most recent notifications.</p>}
    </section>}
    {!open && toast && <div className="bell-toast" role="status">
      <button aria-label="Dismiss notification" onClick={dismiss}>×</button>
      <strong>{toast[0].title}</strong>
      {toast.length > 1 ? toast.length + ' new notifications' : toast[0].message}
    </div>}
  </div>
}
