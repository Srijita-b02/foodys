export function destination(role, item) {
  if (role === 'donor') return 'donations'
  return item.type === 'request_fulfilled' ? 'my-requests' : 'deliveries'
}

export function newAlerts(previous, items) {
  if (!previous) return []
  const seen = new Set(previous.map(item => item.id))
  return items.filter(item => !item.is_read && !seen.has(item.id))
}

export function markLocally(feed, id) {
  return {
    unread_count: id == null ? 0 : Math.max(0, feed.unread_count - 1),
    notifications: feed.notifications.map(item =>
      id == null || item.id === id ? { ...item, is_read: true } : item
    ),
  }
}
