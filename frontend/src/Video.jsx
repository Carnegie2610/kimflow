import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { Check, Icon } from './ui.jsx'
import { BUSY, STEPS, currentStep, isBusy } from './steps.js'
import { Export, Publish, Script, Transcript, Voice } from './Steps.jsx'
import Clips from './Clips.jsx'

const PANELS = { transcript: Transcript, script: Script, voice: Voice, assemble: Clips, export: Export, publish: Publish }
const LABEL = { queued: 'Waiting', running: 'Working', review: 'Needs your review', error: 'Needs attention' }

export default function Video({ id, notes, ...shared }) {
  const { attempt, settings, saveSettings } = shared
  const [video, setVideo] = useState(null)
  const [tab, setTab] = useState(null)
  const [slot, setSlot] = useState(null) // the place in the header for the buttons of the open step
  const last = useRef(null)

  const load = useCallback(() => attempt(async () => setVideo(await api('/videos/' + id))), [id, attempt])
  useEffect(() => { load() }, [load])
  const busy = video && isBusy(video)
  useEffect(() => {
    if (!busy) return
    const t = setInterval(load, 1000)
    return () => clearInterval(t)
  }, [busy, load])
  const states = video && JSON.stringify(Object.values(video.steps).map(s => s.status))
  useEffect(() => {
    if (!states) return
    // Follow the work: move to the step that is running or that needs the user.
    const now = STEPS.find(s => BUSY.includes(video.steps[s.id].status))?.id || (last.current === null ? currentStep(video) : null)
    if (now) setTab(now)
    last.current = states
  }, [states]) // eslint-disable-line

  const act = async (path, options) => {
    const v = await attempt(() => api(`/videos/${id}${path}`, { method: 'POST', ...options }))
    if (v?.steps) setVideo(v)
    return v
  }
  const patch = body => act('', { method: 'PATCH', body })
  const approve = async step => {
    const v = await act('/approve/' + step)
    if (v) { setTab(STEPS[STEPS.findIndex(s => s.id === step) + 1].id); scrollTo(0, 0) }
  }
  const remove = async () => {
    if (!confirm('Delete this video and all its files from KimFlow? Your clips and anything on YouTube stay.')) return
    if (await attempt(() => api('/videos/' + id, { method: 'DELETE' }))) location.hash = 'home'
  }
  const at = STEPS.findIndex(s => s.id === tab)
  const waiting = video && at > 0 && STEPS.slice(0, at).find(s => video.steps[s.id].status !== 'approved')
  const state = video?.steps[tab], working = state && BUSY.includes(state.status)
  const Panel = PANELS[tab]
  return (
    <div className="editor">
      <header className="bar">
        <a className="back" href="#home"><Icon name="back" />Videos</a>
        <h1>{video ? video.title || (busy ? 'Reading the link…' : 'Untitled video') : 'Loading…'}</h1>
        <fieldset className="top" disabled={!!busy} ref={setSlot} />
      </header>
      <nav className="rail" aria-label="Steps">
        <ol className="steps">{video && STEPS.map((s, i) => {
          const { status, progress } = video.steps[s.id]
          return <li key={s.id}><button className={status} aria-current={tab === s.id ? 'step' : undefined} onClick={() => setTab(s.id)}>
            <i>{status === 'approved' ? <Icon name="tick" size={14} /> : i + 1}</i>
            <span>{s.name}{LABEL[status] && <small>{LABEL[status]}{status === 'running' && progress > 0 && ` ${progress}%`}</small>}</span></button></li>
        })}</ol>
        {tab && tab !== 'publish' && <Check label={<>Approve this step for me<small>KimFlow goes straight on next time.</small></>}
          checked={settings.auto[tab]} onChange={on => saveSettings({ auto: { [tab]: on } })} />}
        {video?.url && <a href={video.url} target="_blank" rel="noreferrer">Reference video</a>}
        <button className="plain" onClick={remove}>Delete this video</button>
      </nav>
      <main>
        {notes}
        {working && <div className="working" role="status"><p>{state.message}</p><progress aria-label="Progress" max="100" value={state.progress} /></div>}
        {state?.status === 'error' && <div className="alert inline">{state.message}</div>}
        {tab && slot && (waiting && !working ? <p className="blocked">Approve the {waiting.name.toLowerCase()} step first. <button className="plain" onClick={() => setTab(waiting.id)}>Go to {waiting.name}</button></p>
          : <fieldset className="panel" disabled={!!busy}><Panel key={tab} step={tab} {...{ video, busy, state, act, patch, approve, load, slot }} {...shared} /></fieldset>)}
      </main>
    </div>
  )
}
