export async function api(path, { method = 'GET', body, file, raw } = {}) {
  const headers = { 'X-KimFlow': '1' }
  let data
  if (file) {
    data = new FormData()
    data.append('file', file)
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    data = JSON.stringify(body)
  }
  let r
  try {
    r = await fetch('/api' + path, { method, headers, body: data })
  } catch {
    throw new Error('KimFlow is not running. Start it again, then reload this page.')
  }
  if (!r.ok) {
    const e = await r.json().catch(() => ({}))
    throw new Error(e.error || 'Something went wrong (' + r.status + ').')
  }
  return raw ? r.blob() : r.json()
}
export const fileUrl = (v, name, version) => `/api/videos/${v.id}/file/${name}?v=${version || 0}`
