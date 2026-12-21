import assert from 'node:assert/strict'
import test from 'node:test'
import { topics, matchQuestion, pickupAnswer, summarize } from './src/components/chatRules.js'

test('typed suggestions match the corresponding button', () => {
  for (const [role, rules] of Object.entries(topics)) {
    for (const rule of rules) assert.equal(matchQuestion(role, rule.label), rule)
  }
})
test('role determines which personal endpoint can be selected', () => {
  assert.equal(matchQuestion('donor', 'Has my food been picked up?').path, '/donations/my/allocations')
  assert.equal(matchQuestion('ngo', 'PENDING deliveries??').path, '/deliveries/my')
  assert.equal(matchQuestion('ngo', 'How do I donate?'), undefined)
  assert.equal(matchQuestion('donor', 'Weather today?'), undefined)
  assert.equal(matchQuestion('donor', 'Can I cancel my donation?').path, undefined)
})
test('summaries count each allocation and handle empty lists', () => {
  assert.equal(summarize([]), 'No records yet.')
  assert.equal(summarize([{delivery_status:'picked_up'}, {delivery_status:'picked_up'}]), '2 total · 2 picked up')
  assert.equal(summarize([{status:'open'}]), '1 total · 1 open')
})

test('delivery counts and update instructions are distinct', () => {
  assert.equal(matchQuestion('ngo', 'How many deliveries are pending?').path, '/deliveries/my')
  assert.equal(matchQuestion('ngo', 'How do I update a delivery?').path, undefined)
  assert.equal(matchQuestion('ngo', 'Any pending requests?').path, '/requests/my')
})

test('assignment alerts and pickup details have separate answers', () => {
  const track = matchQuestion('donor', 'i want to track my delivery, i need to know who is picking up and when')
  assert.equal(track.path, '/donations/my/allocations')
  const alert = matchQuestion('donor', 'how can i be notified, when it is assigned')
  assert.match(alert.answer, /automatic pickup alerts/)
  assert.equal(alert.path, undefined)
})

test('pickup details distinguish assignment from actual collection', () => {
  assert.match(pickupAnswer([]), /No pickup has been assigned/)
  const row = { food_name: 'Rice', donation_id: 3, allocated_quantity: 2, unit: 'kg',
    ngo_member_name: 'Sam', organization_name: 'Food Bank', delivery_status: 'assigned',
    assigned_at: '2026-05-01T09:00:00Z' }
  const waiting = pickupAnswer([row])
  assert.match(waiting, /Sam \(Food Bank\)/)
  assert.match(waiting, /ETA/)
  assert.doesNotMatch(waiting, /Pickup recorded on/)
  assert.match(pickupAnswer([{ ...row, delivery_status: 'picked_up', pickup_time: row.assigned_at }]), /Pickup recorded on/)
})

