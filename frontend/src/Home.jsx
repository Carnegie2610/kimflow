import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import { Field } from './ui.jsx'
import { STEPS, currentStep, isBusy } from './steps.js'

const REVIEW = { transcript: 'Review transcript', script: 'Review script', voice: 'Review voice', assemble: 'Review clips', export: 'Review videos', publish: 'Publish it' }

function Picture({ src }) {
  const [broken, setBroken] = useState(false)
  useEffect(() => setBroken(false), [src])
  return src && !broken ? <img className="picture" loading="lazy" alt="" src={src} onError={() => setBroken(true)} />
    : <span className="picture empty"><svg aria-hidden="true" width="34" height="34" viewBox="0 0 24 24"><path d="M7 4l13 8-13 8z" /></svg></span>
}

function uploaded(video) {
  const all = Object.values(video.uploads || {})
  const later = all.map(u => u.publish_at).filter(t => t && new Date(t) > new Date()).sort()[0]
  if (later) return 'Goes public ' + new Date(later).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
  const how = { private: 'Private', unlisted: 'Unlisted', public: 'Public', schedule: 'Public' }
  return [...new Set(all.map(u => how[u.when]))].filter(Boolean).join(' and ') || 'Uploaded'
}

export default function Home({ attempt, settings, notes }) {
  const [videos, setVideos] = useState(null)
  const load = useCallback(() => attempt(async () => setVideos(await api('/videos'))), [attempt])
  useEffect(() => { load() }, [load])
  const working = (videos || []).filter(isBusy)
  const done = (videos || []).filter(v => !isBusy(v) && v.steps.publish.status === 'approved')
  const waiting = (videos || []).filter(v => !working.includes(v) && !done.includes(v))
  useEffect(() => {
    if (!working.length) return
    const t = setInterval(() => api('/videos').then(setVideos, () => {}), 2000)
    return () => clearInterval(t)
  }, [working.length])
  return (
    <main className="page">
      {notes}
      <NewVideo {...{ attempt, settings }} />
      {videos && <section className="stack">
        <h1>{waiting.length ? `${waiting.length} ${waiting.length === 1 ? 'video is' : 'videos are'} waiting for you`
          : working.length ? 'Nothing needs you right now' : videos.length ? 'Everything is done' : 'Your videos will show up here'}</h1>
        {!videos.length && <p className="muted">Paste a link above to start the first one.</p>}
        {waiting.length > 0 && <div className="cards">{waiting.map(v => <Card key={v.id} video={v} />)}</div>}
      </section>}
      {(working.length > 0 || done.length > 0) && <div className="columns">
        {working.length > 0 && <section className="stack"><h2>Working now</h2><ul className="list">{working.map(v => <Working key={v.id} video={v} />)}</ul></section>}
        {done.length > 0 && <section className="stack"><h2>Uploaded</h2><ul className="list">{done.map(v => (
          <li key={v.id}><a href={'#video/' + v.id}><Picture src={v.picture} /><span><b>{v.title || 'Untitled video'}</b><small>{uploaded(v)}</small></span></a></li>))}</ul></section>}
      </div>}
    </main>
  )
}

function Card({ video }) {
  const step = currentStep(video), n = STEPS.findIndex(s => s.id === step), { status } = video.steps[step]
  return (
    <article className="video">
      <Picture src={video.picture} />
      <div>
        <h2>{video.title || 'Untitled video'}</h2>
        <div className="progress" aria-hidden="true">{STEPS.map((s, i) => <i key={s.id} className={i < n ? 'done' : i === n ? 'now' : ''} />)}</div>
        <p><span className={status === 'error' ? 'problem' : 'muted'}>{status === 'error' ? `${STEPS[n].name} needs attention` : `Step ${n + 1} of ${STEPS.length}, ${STEPS[n].name}`}</span>
          <a className="button primary" href={'#video/' + video.id}>{status === 'error' ? 'See the problem' : status === 'review' ? REVIEW[step] : 'Continue'}</a></p>
      </div>
    </article>
  )
}

function Working({ video }) {
  const step = STEPS.find(s => ['queued', 'running'].includes(video.steps[s.id].status))
  const { message, progress } = video.steps[step.id]
  return (
    <li><a href={'#video/' + video.id}><Picture src={video.picture} />
      <span><b>{video.title || 'Reading the link…'}</b><progress aria-label={step.name} max="100" value={progress} /><small>{message || step.name}</small></span></a></li>
  )
}

function NewVideo({ attempt, settings }) {
  const [url, setUrl] = useState('')
  const [angle, setAngle] = useState('')
  const [sending, setSending] = useState(false)
  const start = async link => {
    setSending(true)
    const v = await attempt(() => api('/videos', { method: 'POST', body: { url: link, angle } }))
    setSending(false)
    if (v) location.hash = 'video/' + v.id
  }
  return (
    <form className="new" onSubmit={e => { e.preventDefault(); url.trim() && start(url) }}>
      <Field label="Start a new video"><input type="text" value={url} placeholder="Paste a YouTube link" onChange={e => setUrl(e.target.value)} /></Field>
      <Field label={<>My angle <i>(optional)</i></>}><input type="text" value={angle} placeholder="Your opinion, an example or an extra fact" onChange={e => setAngle(e.target.value)} /></Field>
      <button className="dark" disabled={sending || !url.trim()}>Get the transcript</button>
      <p className="muted">No link? <button type="button" className="plain" disabled={sending} onClick={() => start('')}>Paste a transcript or upload audio</button>. Your angle makes the script yours, which matters for a monetized channel.</p>
      {!settings.gemini_key_saved && !settings.openai_key_saved && <p className="note warn">No AI key is saved yet. <a href="#settings/ai">Add your Gemini or OpenAI key</a> so the app can write scripts.</p>}
    </form>
  )
}
