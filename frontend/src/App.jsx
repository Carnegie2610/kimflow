import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import Home from './Home.jsx'
import Settings from './Settings.jsx'
import Video from './Video.jsx'
import UsageNote from './Usage.jsx'
import { UpdateNote, useUpdate } from './Update.jsx'

function readHash() {
  const [page, id] = location.hash.slice(1).split('/')
  return { page: page || 'home', id }
}

export default function App() {
  const [at, setAt] = useState(readHash)
  const [settings, setSettings] = useState(null)
  const [choices, setChoices] = useState(null)
  const [error, setError] = useState('')

  const attempt = useCallback(async work => {
    setError('')
    try { return await work() } catch (e) { setError(e.message) }
  }, [])
  useEffect(() => {
    const on = () => { setAt(readHash()); setError(''); scrollTo(0, 0) }
    addEventListener('hashchange', on)
    attempt(async () => { setSettings(await api('/settings')); setChoices(await api('/choices')) })
    return () => removeEventListener('hashchange', on)
  }, [attempt])

  const saveSettings = useCallback(change => attempt(async () => { setSettings(await api('/settings', { method: 'PUT', body: change })); return true }), [attempt])
  const update = useUpdate(attempt)
  const shared = { attempt, settings, choices, saveSettings, update }
  const notes = <>
    {error && <div className="alert floating" role="alert">{error}<button className="plain" aria-label="Close" onClick={() => setError('')}>×</button></div>}
    <UpdateNote {...update} />
    {settings && <UsageNote {...{ settings, saveSettings }} />}
  </>

  if (!settings || !choices) return <div className="page">{notes}<p className="muted">Loading…</p></div>
  if (at.page === 'video') return <Video key={at.id} id={at.id} notes={notes} {...shared} />
  return (
    <>
      <header className="bar">
        <a className="logo" href="#home"><img src="/logo.svg" alt="" width="36" height="36" />KimFlow</a>
        <nav><a href="#home" aria-current={at.page !== 'settings' ? 'page' : undefined}>Videos</a>
          <a href="#settings" aria-current={at.page === 'settings' ? 'page' : undefined}>Settings</a></nav>
      </header>
      {at.page === 'settings' ? <Settings section={at.id} notes={notes} {...shared} /> : <Home notes={notes} {...shared} />}
    </>
  )
}
