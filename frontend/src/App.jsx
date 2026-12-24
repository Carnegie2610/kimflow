import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { Field } from './ui.jsx'
import { STEPS, StepPanel } from './Steps.jsx'
import Settings from './Settings.jsx'
import { UpdateNote, useUpdate } from './Update.jsx'

const BUSY = ['queued', 'running']
export const isBusy = v => Object.values(v.steps).some(s => BUSY.includes(s.status))
const current = v => STEPS.find(s => v.steps[s.id].status !== 'approved')?.id || 'publish'

function readHash() {
  const [page, id] = location.hash.slice(1).split('/')
  return { page: page || 'new', id }
}

export default function App() {
  const [at, setAt] = useState(readHash)
  const [videos, setVideos] = useState([])
  const [settings, setSettings] = useState(null)
  const [choices, setChoices] = useState(null)
  const [error, setError] = useState('')

  const attempt = useCallback(async work => {
    setError('')
    try { return await work() } catch (e) { setError(e.message) }
  }, [])
  const refresh = useCallback(() => attempt(async () => setVideos(await api('/videos'))), [attempt])

  useEffect(() => {
    const on = () => { setAt(readHash()); setError('') }
    addEventListener('hashchange', on)
    refresh()
    attempt(async () => { setSettings(await api('/settings')); setChoices(await api('/choices')) })
    return () => removeEventListener('hashchange', on)
  }, [refresh, attempt])

  const saveSettings = change => attempt(async () => { setSettings(await api('/settings', { method: 'PUT', body: change })); return true })
  const update = useUpdate(attempt)
  const shared = { attempt, settings, choices, saveSettings, refresh, update }

  return (
    <div className="app">
      <aside>
        <h1><i>▶</i> KimFlow</h1>
        <a className="button primary" href="#new">New video</a>
        <nav>
          {videos.map(v => {
            const step = current(v), state = v.steps[step].status
            return (
              <a key={v.id} href={'#video/' + v.id} className={at.id === v.id ? 'on' : ''}>
                <b>{v.title || 'Reading the link…'}</b>
                <small className={state}>{v.steps.publish.status === 'approved' ? 'Uploaded' : `${STEPS.find(s => s.id === step).name}: ${LABEL[state]}`}</small>
              </a>
            )
          })}
        </nav>
        <a className={'settings' + (at.page === 'settings' ? ' on' : '')} href="#settings">Settings</a>
      </aside>
      <main>
        {error && <div className="alert" role="alert">{error}<button className="plain" aria-label="Close" onClick={() => setError('')}>×</button></div>}
        <UpdateNote {...update} />
        {!settings || !choices ? <p className="muted">Loading…</p>
          : at.page === 'settings' ? <Settings {...shared} />
          : at.page === 'video' ? <Video key={at.id} id={at.id} {...shared} />
          : <NewVideo {...shared} />}
      </main>
    </div>
  )
}

export const LABEL = { todo: 'not started', queued: 'waiting', running: 'working', review: 'needs your review', approved: 'done', error: 'needs attention' }

function NewVideo({ attempt, refresh, settings }) {
  const [url, setUrl] = useState('')
  const [angle, setAngle] = useState('')
  const [sending, setSending] = useState(false)
  const go = async e => {
    e.preventDefault()
    setSending(true)
    const v = await attempt(() => api('/videos', { method: 'POST', body: { url, angle } }))
    setSending(false)
    if (v) { refresh(); location.hash = 'video/' + v.id }
  }
  return (
    <form className="card narrow" onSubmit={go}>
      <h2>New video</h2>
      <Field label="Reference video link" hint="Leave empty to paste a transcript or upload audio instead.">
        <input autoFocus type="text" value={url} placeholder="https://www.youtube.com/watch?v=…" onChange={e => setUrl(e.target.value)} />
      </Field>
      <Field label="My angle (optional)" hint="Your opinion, an example or an extra fact. It makes the script yours, which matters for a monetized channel.">
        <textarea rows="3" value={angle} onChange={e => setAngle(e.target.value)} />
      </Field>
      {!settings.gemini_key_saved && !settings.openai_key_saved && <p className="note">No AI key is saved yet. <a href="#settings">Add your OpenAI or Gemini key</a> so the app can write scripts.</p>}
      <button className="primary" disabled={sending}>{url.trim() ? 'Get the transcript' : 'Start without a link'}</button>
    </form>
  )
}

function Video({ id, ...shared }) {
  const { attempt, refresh } = shared
  const [video, setVideo] = useState(null)
  const [tab, setTab] = useState(null)
  const last = useRef(null)

  const load = useCallback(() => attempt(async () => setVideo(await api('/videos/' + id))), [id, attempt])
  useEffect(() => { load() }, [load])
  const busy = video && isBusy(video)
  useEffect(() => {
    if (!busy) return
    const t = setInterval(load, 1000)
    return () => clearInterval(t)
  }, [busy, load])
  const state = video && JSON.stringify(Object.values(video.steps).map(s => s.status))
  useEffect(() => {
    if (!state) return
    refresh()
    // Follow the work: move to the step that is running or that needs the user.
    const now = STEPS.find(s => BUSY.includes(video.steps[s.id].status))?.id || (last.current === null ? current(video) : null)
    if (now) setTab(now)
    last.current = state
  }, [state]) // eslint-disable-line

  if (!video) return <p className="muted">Loading…</p>
  const act = async (path, options) => {
    const v = await attempt(() => api(`/videos/${id}${path}`, { method: 'POST', ...options }))
    if (v?.steps) setVideo(v)
    return v
  }
  const patch = body => act('', { method: 'PATCH', body })
  const approve = async step => {
    const v = await act('/approve/' + step)
    if (v) setTab(STEPS[STEPS.findIndex(s => s.id === step) + 1].id)
  }
  const remove = async () => {
    if (!confirm('Delete this video and all its files from KimFlow? Your clips and anything on YouTube stay.')) return
    if (await attempt(() => api('/videos/' + id, { method: 'DELETE' }))) { refresh(); location.hash = 'new' }
  }
  return (
    <>
      <header className="top">
        <h2>{video.title || 'Reading the link…'}</h2>
        {video.url && <a href={video.url} target="_blank" rel="noreferrer">Reference video</a>}
        <button className="plain" onClick={remove}>Delete</button>
      </header>
      <ol className="steps">
        {STEPS.map((s, i) => (
          <li key={s.id}>
            <button className={`${video.steps[s.id].status} ${tab === s.id ? 'on' : ''}`} onClick={() => setTab(s.id)}>
              <i>{video.steps[s.id].status === 'approved' ? '✓' : i + 1}</i><span>{s.name}<small>{LABEL[video.steps[s.id].status]}</small></span>
            </button>
          </li>
        ))}
      </ol>
      {tab && <StepPanel key={tab} step={tab} video={video} busy={busy} act={act} patch={patch} approve={approve} load={load} {...shared} />}
    </>
  )
}
