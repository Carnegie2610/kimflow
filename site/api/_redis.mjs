// A small Redis connection for databases that give a redis:// address instead of a web address.
import net from 'node:net'
import tls from 'node:tls'

/** Reads one answer from `data` at `at`: [value, next position], or null when the rest has not arrived yet. */
function read(data, at) {
  const end = data.indexOf('\r\n', at)
  if (end < 0) return null
  const kind = String.fromCharCode(data[at]), text = data.toString('utf8', at + 1, end), next = end + 2
  if (kind === '+') return [text, next]
  if (kind === '-') return [new Error(text), next]
  if (kind === ':') return [Number(text), next]
  const length = Number(text)
  if (length < 0) return [null, next]
  if (kind === '$') return data.length < next + length + 2 ? null : [data.toString('utf8', next, next + length), next + length + 2]
  if (kind !== '*') throw new Error('Not a Redis answer')
  const list = []
  let from = next
  for (let i = 0; i < length; i++) {
    const item = read(data, from)
    if (!item) return null
    list.push(item[0])
    from = item[1]
  }
  return [list, from]
}

const write = parts => `*${parts.length}\r\n` + parts.map(p => `$${Buffer.byteLength(String(p))}\r\n${p}\r\n`).join('')

/** Runs the commands on one connection, closes it and returns their answers. */
export function run(address, commands) {
  const url = new URL(address), secure = url.protocol === 'rediss:'
  const name = decodeURIComponent(url.username), password = decodeURIComponent(url.password)
  const all = password ? [['AUTH', ...(name ? [name] : []), password], ...commands] : commands
  const to = { host: url.hostname, port: Number(url.port) || 6379 }
  return new Promise((done, fail) => {
    const socket = secure ? tls.connect({ ...to, servername: to.host }) : net.connect(to)
    const answers = []
    let data = Buffer.alloc(0)
    const stop = error => { socket.destroy(); fail(error) }
    socket.setTimeout(8000, () => stop(new Error('Redis did not answer in time')))
    socket.on('error', stop)
    socket.on('close', () => fail(new Error('Redis closed the connection')))
    socket.on(secure ? 'secureConnect' : 'connect', () => socket.write(all.map(write).join('')))
    socket.on('data', more => {
      data = Buffer.concat([data, more])
      try {
        while (answers.length < all.length) {
          const got = read(data, 0)
          if (!got) return
          if (got[0] instanceof Error) return stop(got[0])
          answers.push(got[0])
          data = data.subarray(got[1])
        }
      } catch (e) { return stop(e) }
      done(password ? answers.slice(1) : answers)
      socket.end()
    })
  })
}
