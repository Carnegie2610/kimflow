// The numbers behind the dashboard. POST signs in with the password, GET needs that sign-in, DELETE signs out.
import { KEY, answer, passwordReady, passwordRight, redis, signIn, signOut, signedIn, tooMany } from './_shared.mjs'

const DAYS = 90
const broken = e => {
  console.error(e)
  return answer(503, { error: e.missing ? 'No database is connected to this version of the page. In Vercel, open Storage, connect a Redis database to this project, and redeploy.'
    : 'The database is connected but does not answer. In Vercel, open Storage and check that it is active. The details are in the project logs.' })
}
const pairs = list => Array.from({ length: (list || []).length / 2 }, (_, i) => [list[2 * i], list[2 * i + 1]])

export async function POST(request) {
  if (!passwordReady()) return answer(503, { error: 'Add DASHBOARD_PASSWORD, with at least 12 characters, to the environment variables in Vercel, and redeploy.' })
  const { password } = await request.json().catch(() => null) || {}
  try {
    if (await tooMany(request, 'password', 10)) return answer(429, { error: 'Too many tries. Wait an hour and try again.' })
  } catch (e) { return broken(e) }
  if (!passwordRight(password ?? '')) return answer(401, { error: 'That password is not right.' })
  return answer(200, {}, { 'Set-Cookie': signIn() })
}

export const DELETE = () => answer(200, {}, { 'Set-Cookie': signOut() })

export async function GET(request) {
  if (!signedIn(request)) return answer(401, { error: 'Sign in first.' })
  const dates = Array.from({ length: DAYS }, (_, i) => new Date(Date.now() - (DAYS - 1 - i) * 86400e3).toISOString().slice(0, 10))
  try {
    const [first, users, ...days] = await redis(['HGETALL', KEY + 'first'], ['HGETALL', KEY + 'users'], ...dates.map(d => ['HGETALL', `${KEY}day:${d}`]))
    const since = Object.fromEntries(pairs(first))
    return answer(200, {
      users: pairs(users).map(([id, about]) => ({ id, first: since[id], ...JSON.parse(about) })),
      days: dates.map((date, i) => ({ date, use: Object.fromEntries(pairs(days[i]).map(([id, n]) => [id, JSON.parse(n)])) })),
    })
  } catch (e) { return broken(e) }
}
