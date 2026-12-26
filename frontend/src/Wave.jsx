import { useEffect, useState } from 'react'

const kept = new Map() // the last few voiceovers, so changing steps does not read them again

/** Loudness of a 16-bit mono WAV file, as numbers from 0 to 1. */
async function peaks(url, count) {
  const data = await (await fetch(url)).arrayBuffer()
  const view = new DataView(data)
  let at = 12
  while (at + 8 < data.byteLength && view.getUint32(at) !== 0x64617461) at += 8 + view.getUint32(at + 4, true) // find "data"
  const sound = new Int16Array(data, at + 8, Math.floor((data.byteLength - at - 8) / 2))
  const width = sound.length / count, step = Math.max(1, Math.floor(width / 150))
  const out = Array.from({ length: count }, (_, i) => {
    let top = 0
    for (let n = Math.floor(i * width); n < (i + 1) * width; n += step) top = Math.max(top, Math.abs(sound[n]))
    return top
  })
  const loudest = Math.max(1, ...out)
  return out.map(x => x / loudest)
}

export function Wave({ url, count = 200, height = 40 }) {
  const [bars, setBars] = useState(null)
  useEffect(() => {
    let old = false
    const key = url + count
    if (!kept.has(key)) {
      kept.set(key, peaks(url, count).catch(() => []))
      if (kept.size > 4) kept.delete(kept.keys().next().value)
    }
    kept.get(key).then(b => old || setBars(b))
    return () => { old = true }
  }, [url, count])
  const d = (bars || []).map((b, i) => { const h = Math.max(1, b * (height - 4) / 2); return `M${i + 0.5} ${height / 2 - h}v${2 * h}` }).join('')
  return <svg className="wave" aria-hidden="true" viewBox={`0 0 ${count} ${height}`} preserveAspectRatio="none" style={{ height }}><path d={d} vectorEffect="non-scaling-stroke" /></svg>
}
