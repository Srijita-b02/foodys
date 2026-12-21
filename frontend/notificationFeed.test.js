import test from 'node:test'
import assert from 'node:assert/strict'
import { destination, markLocally, newAlerts } from './src/hooks/notificationFeed.js'

const items = [{ id: 2, is_read: false }, { id: 1, is_read: true }]

test('first load is quiet and only new unread items trigger alerts', () => {
  assert.deepEqual(newAlerts(null, items), [])
  assert.deepEqual(newAlerts([], items), [items[0]])
  assert.deepEqual(newAlerts(items, items), [])
})

test('read actions preserve the server total beyond the latest page', () => {
  const feed = { unread_count: 30, notifications: items }
  const one = markLocally(feed, 2)
  assert.equal(one.unread_count, 29)
  assert.equal(one.notifications[0].is_read, true)
  assert.equal(markLocally(feed).unread_count, 0)
  assert.equal(feed.notifications[0].is_read, false)
})

test('donors and NGOs open role-specific dashboard pages', () => {
  assert.equal(destination('donor', { type: 'picked_up' }), 'donations')
  assert.equal(destination('ngo', { type: 'request_accepted' }), 'deliveries')
  assert.equal(destination('ngo', { type: 'request_fulfilled' }), 'my-requests')
})
