// Receives the anonymous numbers that KimFlow sends (backend/usage.py). Anyone can call this, so it checks everything.
import { KEY, answer, redis, tooMany } from './_shared.mjs'

const MOST_USERS = 5000, KEEP = 400 * 86400
const WHAT = /^(opened|started|done:[a-z]{1,20}|failed:[a-z]{1,20}:[\w.]{1,80})$/

function read(text) {
  if (text.length > 20_000) return null
  let data
  try { data = JSON.parse(text) } catch { return null }
  const { id, version, system, days } = data || {}
  if (!/^[0-9a-f]{32}$/.test(id) || !/^(source|\d+(\.\d+){1,3})$/.test(version) || !/^[\w .-]{1,30}$/.test(system)) return null
  const today = Date.now(), good = []
  for (const [day, numbers] of Object.entries(days || {})) {
    const age = /^\d{4}-\d\d-\d\d$/.test(day) ? (today - Date.parse(day)) / 86400e3 : NaN
    if (!(age > -1 && age < 16)) continue
    const kept = Object.entries(numbers || {}).filter(([k, n]) => WHAT.test(k) && Number.isInteger(n) && n > 0 && n < 100_000).slice(0, 60)
    if (kept.length) good.push([day, Object.fromEntries(kept)])
  }
  return good.length ? { id, version, system, days: good } : null
}

export async function POST(request) {
  const use = read(await request.text())
  if (!use) return answer(400, { error: 'Not usage numbers' })
  try {
    if (await tooMany(request, 'usage', 200)) return answer(429, { error: 'Too many requests' })
    const [known, users] = await redis(['HEXISTS', KEY + 'users', use.id], ['HLEN', KEY + 'users'])
    if (!known && users >= MOST_USERS) return answer(429, { error: 'Full' })
    const country = /^[A-Z]{2}$/.exec(request.headers.get('x-vercel-ip-country') || '')?.[0] || ''
    const about = { version: use.version, system: use.system, country, last: new Date().toISOString() }
    await redis(['HSETNX', KEY + 'first', use.id, use.days.map(d => d[0]).sort()[0]], ['HSET', KEY + 'users', use.id, JSON.stringify(about)],
      ...use.days.flatMap(([day, numbers]) => [['HSET', `${KEY}day:${day}`, use.id, JSON.stringify(numbers)], ['EXPIRE', `${KEY}day:${day}`, KEEP]]))
    return answer(204)
  } catch (e) {
    console.error(e)
    return answer(503, { error: 'Not saved' })
  }
}
