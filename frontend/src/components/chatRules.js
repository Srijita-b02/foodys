const pages = {
  donate: 'New donation', donations: 'My donations', requests: 'Food requests',
  request: 'New request', 'my-requests': 'My requests', available: 'Available food',
  deliveries: 'Deliveries',
}

function rule(label, pattern, page, answer, path) {
  return { label, pattern, page, destination: pages[page], answer, path }
}

const lifecycle = rule('What happens after a reservation?',
  /lifecycle|life cycle|after .*reserv|once .*reserv|how .*donation.*work|how .*foodys.*work|how .*matching.*work|matching process/,
  null, 'A donor lists food. When an NGO reserves a quantity, Foodys creates a match and assigns a delivery to that NGO member. They record pickup, transit and delivery. A donation can be split across several deliveries, each with its own status.')

export const topics = {
  donor: [
    rule('Will I be notified when someone is assigned?',
      /notif|alert|remind|let me know|how (will|do|can) i know|tell me when|email me|text me/,
      'donations', 'Foodys doesn’t send automatic pickup alerts yet. Open My donations and refresh to check each portion. Assigned means an NGO member is responsible for pickup. Ask “Who is picking up?” here to see their name and the latest recorded times.'),
    rule('Can I edit or cancel?', /edit|cancel|delete|remove|change/, 'donations',
      'Open My donations. Edit and Cancel are available while the listing is marked Available.'),
    rule('How do I respond to a request?', /requests?|respond/, 'requests',
      'Open Food requests, select an NGO request and enter your offer. Accepting creates the donation, match and delivery together.'),
    lifecycle,
    rule('Who is picking up and when?',
      /collect|pick|deliver|track|transit|assign|who .*reserv|arrival|arrive|\beta\b|when will they|what time/,
      'donations', '', '/donations/my/allocations'),
    rule('How many donations have I made?', /how many|my donations?|status|count|total/, 'donations',
      'Your donation listings by status.', '/donations/my'),
    rule('How do I donate?', /donate|donating|donation|list food|give food|post food|surplus/, 'donate',
      'Open New donation. Enter the food details, quantity, unit, expiry and pickup address. Submit the form so NGOs can reserve the food.'),
  ],
  ngo: [
    rule('Can I edit or cancel?', /edit|cancel|delete|remove|change/, 'my-requests',
      'Open My requests. Edit and Cancel are available while the request is marked Open.'),
    lifecycle,
    rule('How do I update a delivery?', /how .*update.*deliver|mark|start delivery|record pickup|how .*complete.*deliver/, 'deliveries',
      'In Deliveries, choose Mark as picked up after collection, then Start delivery. At the destination choose Mark as delivered.'),
    rule('Any pending deliveries?', /deliver|pending deliveries|collect|pickup|pick up|transit|track/, 'deliveries',
      'Your deliveries by status. Assigned, picked up and in transit are still pending.', '/deliveries/my'),
    rule('Show my requests', /my requests?|active|pending requests|open requests|status|how many/, 'my-requests',
      'Your food requests by status.', '/requests/my'),
    rule('How do I request food?', /request|need food/, 'request',
      'Open New request, describe the food and quantity needed and submit. Follow its status in My requests.'),
    rule('How do I reserve food?', /reserv|available|find food|browse/, 'available',
      'In Available food, check the expiry and pickup address, select a quantity and reserve it. Your pickup will appear in Deliveries.'),
  ],
}

export function matchQuestion(role, question) {
  const text = question.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
  return topics[role]?.find(topic => topic.pattern.test(text))
}

export function pickupAnswer(rows) {
  if (!rows.length) {
    return 'No pickup has been assigned to your donations yet. When an NGO reserves food or you accept a request, Foodys assigns an NGO member. Check My donations to see which listings are still available. There’s no pickup ETA yet.'
  }

  const active = rows.filter(row => !['cancelled', 'delivered'].includes(row.delivery_status))
  const shown = (active.length ? active : rows).slice(0, 3)
  const heading = active.length
    ? 'Current pickups (up to three most recent):'
    : 'No active pickups. Here’s your recent history:'
  const time = value => new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
  const details = shown.map(row => {
    const item = row.food_name + ' #' + row.donation_id + ' · ' + row.allocated_quantity + ' ' + row.unit
    if (row.delivery_status === 'cancelled') return item + ' — pickup cancelled.'
    const member = row.ngo_member_name + (row.organization_name ? ' (' + row.organization_name + ')' : '')
    const events = [item, member + ' was assigned on ' + time(row.assigned_at) + '.']
    if (row.pickup_time) events.push('Pickup recorded on ' + time(row.pickup_time) + '.')
    if (row.delivery_status === 'in_transit') events.push('The food is on its way.')
    if (row.delivery_time) events.push('Delivered on ' + time(row.delivery_time) + '.')
    return events.join(' ')
  })
  if (active.some(row => row.delivery_status === 'assigned')) {
    details.push('Assigned means pickup hasn’t been recorded yet. Foodys doesn’t provide a scheduled pickup time or ETA.')
  }
  return [heading, ...details].join('\n\n')
}

export function summarize(rows) {
  if (!rows.length) return 'No records yet.'
  const counts = new Map()
  for (const row of rows) {
    const status = (row.delivery_status ?? row.status).replaceAll('_', ' ')
    counts.set(status, (counts.get(status) ?? 0) + 1)
  }
  return [rows.length + ' total', ...Array.from(counts, ([name, n]) => n + ' ' + name)].join(' · ')
}
