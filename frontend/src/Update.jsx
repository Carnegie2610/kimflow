import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

const mb = bytes => Math.round(bytes / 1e6)

/** Looks for a new version when KimFlow opens, and follows the download. */
export function useUpdate(attempt) {
  const [info, setInfo] = useState(null)
  const [later, setLater] = useState(false)
  const act = useCallback(async action => {
    const now = await attempt(() => api('/update/' + action, { method: 'POST' }))
    if (now) { setInfo(now); setLater(false) }
    return now
  }, [attempt])
  // No message when this fails: KimFlow closes itself while it installs an update.
  const load = useCallback(() => api('/update').then(setInfo, () => {}), [])
  useEffect(() => { load() }, [load])
  const moving = ['downloading', 'installing'].includes(info?.state)
  useEffect(() => {
    if (!moving) return
    const t = setInterval(load, 1000)
    return () => clearInterval(t)
  }, [moving, load])
  return { info, act, later, setLater }
}

export function UpdateNote({ info, act, later, setLater }) {
  if (!info?.new || later) return null
  const { new: { version, notes, size }, state, done, error } = info
  const wait = <button onClick={() => setLater(true)}>Later</button>
  return (
    <section className="card update" aria-label="Update">
      {state === 'installing' ? <>
        <h3>Installing version {version}…</h3>
        <p className="muted">KimFlow closes now and opens again by itself. This takes a minute or two.</p>
      </> : state === 'ready' ? <>
        <h3>Version {version} is ready to install</h3>
        <p className="muted">KimFlow closes, installs it and opens again. This takes a minute or two. Your videos, settings and keys stay.</p>
        <div className="actions"><button className="primary" onClick={() => act('install')}>Restart and install</button>{wait}</div>
      </> : state === 'downloading' ? <>
        <h3>Downloading version {version}</h3>
        <progress aria-label="Download" max={size} value={done} />
        <p className="muted">{mb(done)} of {mb(size)} MB. You can keep working.</p>
        <div className="actions"><button onClick={() => act('stop')}>Stop</button></div>
      </> : <>
        <h3>A new version of KimFlow is available</h3>
        {notes && <p className="notes">{notes}</p>}
        <p className="muted">Version {version}. {done ? `${mb(size - done)} of ${mb(size)} MB left to download.` : `The download is ${mb(size)} MB.`} Your videos, settings and keys stay.</p>
        <div className="actions"><button className="primary" onClick={() => act('download')}>{done ? 'Continue the download' : 'Update now'}</button>{wait}</div>
      </>}
      {error && <p className="note">{error}</p>}
    </section>
  )
}

export function VersionCard({ info, act }) {
  const [state, setState] = useState('')
  if (!info?.current) return null // only the installed app updates itself
  const look = async () => {
    setState('busy')
    const now = await act('check')
    setState(now && !now.new ? 'latest' : '')
  }
  return (
    <section className="card">
      <h3>KimFlow version {info.current}</h3>
      <p className="muted">KimFlow looks for a new version each time it opens, and asks before it downloads anything.</p>
      <div className="actions"><button disabled={state === 'busy'} onClick={look}>{state === 'busy' ? 'Checking…' : 'Check for a new version'}</button>
        {state === 'latest' && <span className="muted">You have the latest version.</span>}</div>
    </section>
  )
}
