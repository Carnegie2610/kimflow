// The dashboard's server side (site/api), with a pretend Upstash.  Run: node --test tests/dashboard.test.mjs
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import net from 'node:net'

process.env.KV_REST_API_URL = 'https://db.example'
process.env.KV_REST_API_TOKEN = 'token'
const PASSWORD = process.env.DASHBOARD_PASSWORD = 'a long password'
const { POST: send } = await import('../site/api/usage.mjs')
const { GET: stats, POST: signIn } = await import('../site/api/stats.mjs')

let data
beforeEach(() => { data = {} })
const run = ([name, key, ...a]) => ({
  SET: () => data[key] === undefined ? (data[key] = a[0], 'OK') : null,
  INCR: () => ++data[key],
  EXPIRE: () => 1,
  HEXISTS: () => data[key]?.[a[0]] === undefined ? 0 : 1,
  HLEN: () => Object.keys(data[key] || {}).length,
  HGETALL: () => Object.entries(data[key] || {}).flat(),
  HSET: () => { (data[key] ||= {})[a[0]] = a[1]; return 1 },
  HSETNX: () => { (data[key] ||= {})[a[0]] ??= a[1]; return 1 },
})[name]()
globalThis.fetch = async (url, { headers, body }) => {
  assert.equal(url, 'https://db.example/pipeline')
  assert.equal(headers.Authorization, 'Bearer token')
  return Response.json(JSON.parse(body).map(c => ({ result: run(c) })))
}

const today = new Date().toISOString().slice(0, 10)
const call = (body, headers = {}) => new Request('https://x.example/api', { method: 'POST', body: JSON.stringify(body), headers })
const use = (change = {}) => ({ id: 'a'.repeat(32), version: '1.0.2', system: 'Windows 11', days: { [today]: { opened: 1 } }, ...change })
const enter = async (password = PASSWORD) => signIn(call({ password }))
const look = cookie => stats(new Request('https://x.example/api', { headers: cookie ? { cookie } : {} }))

test('numbers go in, and only the password gets them out', async () => {
  assert.equal((await send(call(use(), { 'x-vercel-ip-country': 'CM' }))).status, 204)
  assert.equal((await send(call(use({ version: '1.0.3', days: { [today]: { opened: 2, 'done:export': 1 } } })))).status, 204)
  assert.equal((await look()).status, 401)
  assert.equal((await enter('wrong')).status, 401)
  const entered = await enter()
  assert.match(entered.headers.get('set-cookie'), /HttpOnly; Secure; SameSite=Strict/)
  const cookie = entered.headers.get('set-cookie').split(';')[0]
  const { users, days } = await (await look(cookie)).json()
  assert.equal(users.length, 1)
  assert.deepEqual([users[0].version, users[0].first], ['1.0.3', today])
  assert.deepEqual(days.at(-1), { date: today, use: { ['a'.repeat(32)]: { opened: 2, 'done:export': 1 } } })  // the day is replaced, not added
  assert.equal(days.length, 90)

  const [until, proof] = cookie.split('=')[1].split('.')
  assert.equal((await look(`kimflow_dashboard=${+until + 1}.${proof}`)).status, 401)  // a changed date
  process.env.DASHBOARD_PASSWORD = 'another long password'
  assert.equal((await look(cookie)).status, 401)  // a new password signs everyone out
  process.env.DASHBOARD_PASSWORD = 'short'
  assert.equal((await enter('short')).status, 503)
  delete process.env.DASHBOARD_PASSWORD
  assert.equal((await enter('')).status, 503)
  process.env.DASHBOARD_PASSWORD = PASSWORD
})

test('guessing the password is slow', async () => {
  for (let i = 0; i < 10; i++) assert.equal((await enter('wrong' + i)).status, 401)
  assert.equal((await enter()).status, 429)
  assert.ok(!Object.keys(data).some(k => k.includes('1.2.3.4')))
})

test('anything else is refused', async () => {
  const bad = [use({ id: '<script>' }), use({ version: '<b>' }), use({ system: 'x'.repeat(99) }), use({ days: { '2020-01-01': { opened: 1 } } }),
    use({ days: { [today]: { 'https://secret': 1, opened: -1 } } }), use({ days: null }), null, []]
  for (const body of bad) assert.equal((await send(call(body))).status, 400, JSON.stringify(body))
  assert.equal((await send(new Request('https://x.example', { method: 'POST', body: '{' }))).status, 400)
  assert.equal(data['kimflow:users'], undefined)
})

test('a missing database gives a clear message', async () => {
  delete process.env.KV_REST_API_URL
  const r = await enter()
  process.env.KV_REST_API_URL = 'https://db.example'
  assert.equal(r.status, 503)
  assert.match((await r.json()).error, /No database/)
})

test('a prefix before the names in Vercel is fine', async () => {
  const { KV_REST_API_URL: url, KV_REST_API_TOKEN: token } = process.env
  delete process.env.KV_REST_API_URL
  delete process.env.KV_REST_API_TOKEN
  Object.assign(process.env, { STORAGE_KV_REST_API_URL: url, STORAGE_KV_REST_API_TOKEN: token })
  assert.equal((await enter()).status, 200)
  delete process.env.STORAGE_KV_REST_API_URL
  Object.assign(process.env, { KV_REST_API_URL: url, KV_REST_API_TOKEN: token })
})

test('a database with a redis:// address works too', async () => {
  const { KV_REST_API_URL: url } = process.env, seen = []
  const encode = v => v === null ? '$-1\r\n' : typeof v === 'number' ? `:${v}\r\n` : Array.isArray(v) ? `*${v.length}\r\n${v.map(encode).join('')}` : `$${Buffer.byteLength(v)}\r\n${v}\r\n`
  const server = net.createServer(socket => {
    socket.on('error', () => {})
    socket.on('data', async all => {
      const parts = all.toString().split('\r\n')
      let out = ''
      while (parts.length > 1) {
        const n = +parts.shift().slice(1), command = Array.from({ length: n }, () => (parts.shift(), parts.shift()))
        seen.push(command)
        out += command[0] === 'AUTH' ? command[2] === 'pass@word' ? '+OK\r\n' : '-WRONGPASS wrong\r\n' : encode(run(command))
      }
      for (let i = 0; i < out.length; i += 9) {  // in small pieces, as a slow connection does
        socket.write(out.slice(i, i + 9))
        await new Promise(setImmediate)
      }
    })
  })
  await new Promise(r => server.listen(0, '127.0.0.1', r))
  delete process.env.KV_REST_API_URL
  const address = password => `redis://default:${password}@127.0.0.1:${server.address().port}`
  try {
    process.env.REDIS_URL = address('pass%40word')
    assert.equal((await send(call(use(), { 'x-vercel-ip-country': 'CM' }))).status, 204)
    const cookie = (await enter()).headers.get('set-cookie').split(';')[0]
    const { users } = await (await look(cookie)).json()
    assert.equal(users[0].country, 'CM')
    assert.deepEqual(seen[0], ['AUTH', 'default', 'pass@word'])
    process.env.REDIS_URL = address('wrong')
    const r = await enter()
    assert.equal(r.status, 503)
    assert.match((await r.json()).error, /connected but does not answer/)
  } finally {
    delete process.env.REDIS_URL
    process.env.KV_REST_API_URL = url
    server.close()
  }
})
