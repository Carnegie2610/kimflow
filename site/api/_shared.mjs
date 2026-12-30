// Storage, limits and sign-in for the two addresses in this folder. Vercel does not serve files that start with "_".
import { createHash, createHmac, timingSafeEqual } from 'node:crypto'

export const KEY = 'kimflow:'
const MONTH = 30 * 86400
const env = name => process.env[name] || ''

export const answer = (status, body, headers = {}) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', ...headers } })

/** Runs Redis commands in one request and returns their results. */
export async function redis(...commands) {
  const url = env('KV_REST_API_URL') || env('UPSTASH_REDIS_REST_URL'), token = env('KV_REST_API_TOKEN') || env('UPSTASH_REDIS_REST_TOKEN')
  if (!url || !token) throw new Error('No database is connected')
  const r = await fetch(url.replace(/\/$/, '') + '/pipeline', { method: 'POST', headers: { Authorization: `Bearer ${token}` }, body: JSON.stringify(commands) })
  if (!r.ok) throw new Error(`The database answered ${r.status}`)
  return (await r.json()).map(x => { if (x.error) throw new Error(x.error); return x.result })
}

/** At most `most` requests an hour from one address. The address is stored only as a keyed hash, for an hour. */
export async function tooMany(request, what, most) {
  const from = request.headers.get('x-real-ip') || request.headers.get('x-forwarded-for') || ''
  const key = `${KEY}limit:${what}:${createHmac('sha256', env('KV_REST_API_TOKEN') || env('UPSTASH_REDIS_REST_TOKEN')).update(from).digest('hex').slice(0, 24)}`
  const [, tries] = await redis(['SET', key, 0, 'EX', 3600, 'NX'], ['INCR', key])
  return tries > most
}

const digest = text => createHash('sha256').update(text).digest()
const same = (a, b) => timingSafeEqual(digest(a), digest(b))
const sign = until => createHmac('sha256', digest('kimflow dashboard ' + env('DASHBOARD_PASSWORD'))).update(until).digest('hex')

export const passwordReady = () => env('DASHBOARD_PASSWORD').length >= 12
export const passwordRight = text => passwordReady() && same(String(text), env('DASHBOARD_PASSWORD'))

const cookie = (value, seconds) => `kimflow_dashboard=${value}; Path=/api; Max-Age=${seconds}; HttpOnly; Secure; SameSite=Strict`
export function signIn() {
  const until = String(Date.now() + MONTH * 1000)
  return cookie(`${until}.${sign(until)}`, MONTH)
}
export const signOut = () => cookie('', 0)
export function signedIn(request) {
  const [, until, proof] = /(?:^|;\s*)kimflow_dashboard=(\d+)\.([0-9a-f]+)/.exec(request.headers.get('cookie') || '') || []
  return !!until && passwordReady() && same(proof, sign(until)) && Number(until) > Date.now()
}
