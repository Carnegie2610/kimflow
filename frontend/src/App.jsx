import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import Home from './Home.jsx'
import Settings from './Settings.jsx'
import Video from './Video.jsx'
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

  const saveSettings = change => attempt(async () => { setSettings(await api('/settings', { method: 'PUT', body: change })); return true })
  const update = useUpdate(attempt)
  const shared = { attempt, settings, choices, saveSettings, update }
  const notes = <>
    {error && <div className="alert floating" role="alert">{error}<button className="plain" aria-label="Close" onClick={() => setError('')}>×</button></div>}
    <UpdateNote {...update} />
  </>

  if (!settings || !choices) return <div className="page">{notes}<p className="muted">Loading…</p></div>
  if (at.page === 'video') return <Video key={at.id} id={at.id} notes={notes} {...shared} />
  return (
    <>
      <header className="bar">
        <a className="logo" href="#home"><svg aria-hidden="true" width="26" height="26" viewBox="0 0 26 26"><rect width="26" height="26" rx="6" /><path d="M9.5 7l9 6-9 6z" /></svg>KimFlow</a>
        <nav><a href="#home" aria-current={at.page !== 'settings' ? 'page' : undefined}>Videos</a>
          <a href="#settings" aria-current={at.page === 'settings' ? 'page' : undefined}>Settings</a></nav>
      </header>
      {at.page === 'settings' ? <Settings section={at.id} notes={notes} {...shared} /> : <Home notes={notes} {...shared} />}
    </>
  )
}
