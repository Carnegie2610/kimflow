import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api, fileUrl } from './api.js'
import { Check, Choice, Field, FormatTiles, Icon, Range, Ratio, SUBTITLES, Saved, Upload, countWords, formatName, readRatio, thumb, time, toggle, useListen } from './ui.jsx'
import { STEPS } from './steps.js'
import { Wave } from './Wave.jsx'

/** Buttons for the top of the page. */
export const Top = ({ slot, children }) => createPortal(children, slot)

/** The run and approve buttons every step has. */
export function Actions({ step, slot, state, act, approve, run, again, dirty, save, children }) {
  const made = ['review', 'approved'].includes(state.status)
  const next = STEPS[STEPS.findIndex(s => s.id === step) + 1].name
  const start = () => (!made || confirm('Run this step again? The current result and the later steps will be replaced.')) && act('/run/' + step)
  return (
    <Top slot={slot}>
      {children}
      {run && <button className={made || dirty ? '' : 'primary'} onClick={start}>{made ? again : run}</button>}
      {dirty ? <button className="primary" onClick={save}>Save changes</button>
        : made && <button className="primary" onClick={() => approve(step)}>{state.status === 'approved' ? `Go to ${next}` : `Approve and go to ${next}`}</button>}
    </Top>
  )
}

function useDraft(value) {
  const [text, setText] = useState(value || '')
  useEffect(() => setText(value || ''), [value])
  return [text, setText, text.trim() !== (value || '').trim()]
}

export function Transcript({ video, state, act, approve, slot }) {
  const [text, setText, dirty] = useDraft(video.transcript)
  const [language, setLanguage] = useState(video.language || 'en')
  useEffect(() => { video.language && setLanguage(video.language) }, [video.language])
  const put = body => act('/text/transcript', { method: 'PUT', body })
  return (
    <div className="split">
      <section className="write">
        <div className="head"><h2 id="transcript">Transcript</h2><span className="muted">{countWords(text)} words</span></div>
        <textarea className="big" aria-labelledby="transcript" value={text} onChange={e => setText(e.target.value)} placeholder="Paste the transcript here" />
      </section>
      <aside className="side">
        <h2>{video.transcript ? 'Before you approve' : 'Three ways to start'}</h2>
        <p className="muted">{video.transcript ? `This came from ${video.transcript_source}. Fix any mistakes, because the script is written from it.` : 'Get it from the link, upload the audio, or paste it on the left.'}</p>
        <Field label="Language of the reference video">
          <select value={language} onChange={e => { setLanguage(e.target.value); video.transcript && put({ text, language: e.target.value }) }}>
            <option value="en">English</option><option value="fil">Filipino</option>
            {!['en', 'fil'].includes(language) && <option value={language}>{language}</option>}
          </select>
        </Field>
        <Upload label="Upload audio instead" accept="audio/*,video/*" onFile={file => act('/audio/transcript', { file })} />
      </aside>
      <Actions {...{ step: 'transcript', slot, state, act, approve, dirty }} save={() => put({ text, language })} run={video.url && 'Get the transcript'} again="Get it again" />
    </div>
  )
}

export function Script({ video, state, act, approve, patch, settings, attempt, slot }) {
  const [text, setText, dirty] = useDraft(video.script)
  const [copied, setCopied] = useState(false)
  const box = useRef(null)
  const save = () => act('/text/script', { method: 'PUT', body: { text } })
  const copy = () => attempt(async () => {
    const { prompt } = await api(`/videos/${video.id}/prompt`)
    await navigator.clipboard.writeText(prompt)
    setCopied(true)
    setTimeout(() => setCopied(false), 2500)
  })
  // The check compares plain words, so allow any punctuation between them.
  const find = phrase => text.match(new RegExp(phrase.split(/\s+/).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('[^\\p{L}\\p{N}]+'), 'iu'))
  const show = phrase => {
    const m = find(phrase), el = box.current
    if (!m) return
    el.focus()
    el.setSelectionRange(m.index, m.index)
    el.setSelectionRange(m.index, m.index + m[0].length)
    el.scrollTop = Math.max(0, m.index / text.length * el.scrollHeight - el.clientHeight / 2)
  }
  const words = countWords(text), c = video.script && video.check
  return (
    <div className="split">
      <section className="write">
        <div className="head"><h2 id="script">Your script</h2><span className="muted">{words} words, about {time(words / 150 * 60)}</span></div>
        <textarea className="big" ref={box} aria-labelledby="script" value={text} onChange={e => setText(e.target.value)} placeholder="Write it with AI, or paste your own" />
        <div className="row">
          <Field label="Script language">
            <select value={video.script_language || settings.script_language} onChange={e => patch({ script_language: e.target.value, voice: null })}>
              <option value="same">Same as the reference</option><option value="en">English</option><option value="fil">Filipino</option>
            </select>
          </Field>
          <Field label="My angle" className="wide"><Saved value={video.angle} onSave={angle => patch({ angle })} placeholder="Your opinion, an example or an extra fact" /></Field>
        </div>
      </section>
      <aside className="side">
        {c && <><h2>Before you approve</h2>
          {dirty ? <p className="note">Save your changes to check the script again.</p> : <>
            {c.copied.length ? <div className="note warn"><p><b>{c.copied_percent}% of the script still matches the reference word for word.</b> Say these your own way:</p>
              <ul className="phrases">{c.copied.slice(0, 8).map((x, i) => <li key={i}>“{x}” {find(x) && <button className="plain" onClick={() => show(x)}>Show it</button>}</li>)}</ul></div>
              : <p className="note good"><b>No long phrases are copied from the reference.</b></p>}
            {c.new_numbers.length > 0 && <p className="note warn">Check these numbers, they are not in the reference: <b>{c.new_numbers.join(', ')}</b></p>}</>}</>}
        <h2>What the reference says</h2>
        <div className="reading">{video.transcript}</div>
        <p className="muted">The tone comes from your <a href="#settings/writing">writing instructions</a>.</p>
      </aside>
      <Actions {...{ step: 'script', slot, state, act, approve, dirty, save }} run="Write the script" again="Write it again">
        <button onClick={copy}>{copied ? 'Copied' : 'Copy prompt'}</button></Actions>
    </div>
  )
}

const ENGINE = { gemini: 'Google Gemini, free tier', openai: 'OpenAI, uses your credit', azure: 'Azure Speech, free tier', edge: 'Microsoft Edge, for testing only' }
export const hasKey = s => ({ gemini: s.gemini_key_saved, openai: s.openai_key_saved, azure: !!(s.azure_key_saved && s.azure_region), edge: true })

export function Voice({ video, state, act, approve, patch, settings, choices, attempt, slot }) {
  const wanted = video.script_language || settings.script_language
  const lang = ['en', 'fil'].includes(wanted) ? wanted : video.language === 'fil' ? 'fil' : 'en'
  const voice = video.voice || settings.voice_now[lang], speed = video.voice_speed ?? settings.voice_speed
  const [loading, listen] = useListen(attempt)
  const [who, setWho] = useState('all')
  const has = hasKey(settings), made = video.voice_made
  const voices = choices.voices.filter(v => v.lang === lang && (who === 'all' || v.gender === who))
  const changed = video.voice_seconds && made && !video.own_voice && (made.voice !== voice || made.speed !== speed)
  const name = made ? choices.voices.find(v => v.id === made.voice)?.name : null
  const list = some => <div className="voices">{some.map(v => (
    <div key={v.id} className={voice === v.id ? 'on' : ''}>
      <button className="round" aria-label={`Listen to ${v.name}`} disabled={!has[v.engine] || !!loading} onClick={() => listen(v.id, lang)}>{loading === v.id ? '…' : <Icon name="play" size={15} />}</button>
      <button className="name" aria-pressed={voice === v.id} disabled={!has[v.engine]} onClick={() => patch({ voice: v.id })}><span><b>{v.name}</b>, {v.gender}</span><small>{ENGINE[v.engine]}</small></button>
    </div>))}</div>
  const more = voices.filter(v => !has[v.engine])
  return (
    <div className="pad">
      {video.voice_seconds && <Player url={fileUrl(video, '3_voice.wav', video.voice_version)} seconds={video.voice_seconds}
        title={video.own_voice ? 'Your own recording' : name ? `Voiceover by ${name}` : 'Voiceover'} note={changed && 'You changed the voice or speed. Make it again to hear it.'} />}
      {video.own_voice
        ? <p className="note">Using the audio you uploaded. <button className="plain" onClick={() => act('/audio/voice', { method: 'DELETE' })}>Use an AI voice instead</button></p>
        : <section className="stack"><div className="head"><h2>Choose a voice</h2>
            <Choice label="Which voices" options={[['all', 'All'], ['male', 'Male'], ['female', 'Female']]} value={who} onChange={setWho} /></div>
          {list(voices.filter(v => has[v.engine]))}
          {more.length > 0 && <details><summary>{more.length} more voices when you add a key</summary><p className="muted"><a href="#settings/ai">Add a key in Settings</a> to use these.</p>{list(more)}</details>}</section>}
      <div className="row end">
        {!video.own_voice && <Range min="-30" max="30" step="5" value={speed} onSave={voice_speed => patch({ voice_speed })} />}
        <Upload label="Use my own recording" accept="audio/*" onFile={file => act('/audio/voice', { file })} />
      </div>
      <Actions {...{ step: 'voice', slot, state, act, approve }} run="Make the voiceover" again="Make it again" />
    </div>
  )
}

function Player({ url, seconds, title, note }) {
  const audio = useRef(null)
  const [at, setAt] = useState(0)
  const [playing, setPlaying] = useState(false)
  const seek = s => { audio.current.currentTime = s; setAt(s) }
  return (
    <section className="player">
      <audio ref={audio} src={url} preload="metadata" onTimeUpdate={e => setAt(e.target.currentTime)} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} />
      <div className="head"><h2>{title}</h2><span className="clock">{time(at)} / {time(seconds)}</span></div>
      <div className="track"><Wave url={url} height={84} /><i style={{ left: `${at / seconds * 100}%` }} />
        <input type="range" aria-label="Position" min="0" max={seconds} step="0.1" value={at} onChange={e => seek(Number(e.target.value))} /></div>
      <div className="row middle"><button className="light" onClick={() => playing ? audio.current.pause() : audio.current.play()}><Icon name={playing ? 'pause' : 'play'} />{playing ? 'Pause' : 'Play'}</button>
        {note && <span>{note}</span>}</div>
    </section>
  )
}

/** Mirrors options() in backend/steps/export.py. */
function exportOptions(video, s) {
  const formats = video.formats?.length ? video.formats : s.formats
  return { formats, quality: Number(video.quality ?? s.quality), music_on: !!(video.music_on ?? s.music_on),
    subtitles_wide: video.subtitles_wide ?? s.subtitles_wide, subtitles_tall: video.subtitles_tall ?? s.subtitles_tall,
    custom_ratio: formats.includes('custom') ? video.custom_ratio ?? s.custom_ratio : null }
}
const same = (a, b) => Object.keys(a).every(k => k === 'formats' ? [...a[k]].sort().join() === [...b[k]].sort().join() : a[k] === b[k])

export function Export({ video, state, act, approve, patch, settings, slot }) {
  const now = exportOptions(video, settings), { formats, quality } = now
  const ratio = video.custom_ratio ?? settings.custom_ratio
  const made = Object.entries(video.exports || {}), first = video.timeline?.[0]
  const finished = ['review', 'approved'].includes(state.status)
  const changed = finished && video.export_options && !same(now, video.export_options)
  const showShape = formats.includes('custom') && first && !(finished && video.exports?.custom?.ratio === ratio)
  const { shape } = readRatio(ratio)
  const pick = id => { const next = toggle(formats, id); next.length && patch({ formats: next }) }
  return (
    <div className="split">
      <section className="stage results">
        <h2>{made.length ? finished ? 'Your finished videos' : 'Videos from the last export' : 'Your videos will show up here'}</h2>
        {!made.length && !showShape && <p>Choose the versions on the right, then press Export.</p>}
        <div>{made.map(([name, x]) => (
          <figure key={name} className={x.width > x.height ? 'wide' : ''}><video controls preload="metadata" src={fileUrl(video, x.file, x.version)} style={{ aspectRatio: `${x.width} / ${x.height}` }} />
            <figcaption><b>{formatName(name, x.ratio)}</b><span>{x.width} × {x.height}, {time(x.seconds)}, {x.mb} MB</span>
              <span>{x.music ? 'Music: ' + x.music : 'No music'}</span>
              <span className="row"><a className="button" href={fileUrl(video, x.file) + '&download=true'}>Save</a>{x.srt && <a className="button" href={fileUrl(video, x.srt) + '&download=true'}>Save subtitles</a>}</span></figcaption></figure>))}
          {showShape && shape && <figure><img alt="Your first clip cut to your aspect ratio" src={thumb(first.path, '&large=true')} style={{ width: Math.min(230, 260 * shape), aspectRatio: shape }} />
            <figcaption><b>{formatName('custom', ratio)}</b><span>Preview of the shape.</span><span>{finished ? 'Export again to make it.' : 'Press Export to make it.'}</span></figcaption></figure>}
        </div>
      </section>
      <aside className="side">
        <section className="stack"><h2>Versions to make</h2>
          <FormatTiles chosen={formats} ratio={ratio} onToggle={pick} />
          {formats.includes('custom') && <Ratio value={ratio} quality={quality} onSave={custom_ratio => patch({ custom_ratio })} />}</section>
        {formats.includes('9:16') && Number(settings.short_max_seconds) > 0 && video.voice_seconds > settings.short_max_seconds &&
          <p className="note">The voice is {time(video.voice_seconds)} long. The Short will stop at the last full sentence before {time(settings.short_max_seconds)}, because YouTube only treats vertical videos of up to 3 minutes as Shorts.</p>}
        <Field label="Quality"><select value={quality} onChange={e => patch({ quality: Number(e.target.value) })}><option value="720">720p, fastest</option><option value="1080">1080p</option><option value="2160">4K, slow</option></select></Field>
        <Field label="Subtitles on wide and square videos"><select value={now.subtitles_wide} onChange={e => patch({ subtitles_wide: e.target.value })}>{SUBTITLES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
        <Field label="Subtitles on tall videos"><select value={now.subtitles_tall} onChange={e => patch({ subtitles_tall: e.target.value })}>{SUBTITLES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
        <Check label="Add music from my music folder" checked={now.music_on} onChange={music_on => patch({ music_on })} />
        {changed && <p className="note warn" role="status">Export again to use these changes.</p>}
      </aside>
      <Actions {...{ step: 'export', slot, state, act, approve }} run="Export" again="Export again" />
    </div>
  )
}

const WHEN = [['private', 'Private'], ['unlisted', 'Unlisted'], ['schedule', 'Schedule'], ['public', 'Public now']]
const GO = { private: 'Upload as private', unlisted: 'Upload as unlisted', schedule: 'Upload and schedule', public: 'Upload and make public' }
const ABOUT = { private: 'Only you can see it.', unlisted: 'Anyone with the link can see it.', schedule: 'It stays private until the time you choose.', public: 'Everyone can see it straight away.' }

export function Publish({ video, act, patch, attempt, load, settings, slot }) {
  const [channels, setChannels] = useState(null)
  const [when, setWhen] = useState('private')
  const [date, setDate] = useState('')
  const [synthetic, setSynthetic] = useState(false)
  const [again, setAgain] = useState(false)
  const names = Object.keys(video.exports || {}), label = n => formatName(n, video.exports[n].ratio)
  const [formats, setFormats] = useState(names)
  useEffect(() => { attempt(async () => setChannels((await api('/channels')).channels)) }, [attempt])
  const meta = video.meta || {}
  const set = change => patch({ meta: { ...meta, ...change } })
  const channel = channels?.find(c => c.id === video.channel)?.id || channels?.[0]?.id || ''
  const uploads = Object.values(video.uploads || {})
  const upload = () => {
    if (when === 'schedule' && !date) return attempt(() => { throw new Error('Choose a date and time.') })
    const how = { private: 'as private', unlisted: 'as unlisted', public: 'and make public now', schedule: 'and schedule' }[when]
    const title = channels.find(c => c.id === channel)?.title
    if (confirm(`Upload ${formats.map(label).join(' and ')} to ${title} ${how}?`))
      act('/publish', { body: { channel, formats, when, synthetic, again, publish_at: date ? new Date(date).toISOString() : null } })
  }
  return (
    <div className="split">
      <section className="write">
        {uploads.length > 0 && <div className="note good"><b>Uploaded</b><ul>{uploads.map(u => <li key={u.youtube_id}>{formatName(u.format, video.exports?.[u.format]?.ratio)}: <a href={u.url} target="_blank" rel="noreferrer">{u.url}</a> {u.publish_at ? 'goes public ' + new Date(u.publish_at).toLocaleString() : '(' + u.when + ')'}</li>)}</ul></div>}
        {video.upload_notes?.length > 0 && <div className="note warn">{video.upload_notes.map(n => <p key={n}>{n}</p>)}</div>}
        {video.meta_note && <p className="note">{video.meta_note}</p>}
        <div className="head"><h2>What viewers read</h2><button onClick={() => act('/details')}>Write these again with AI</button></div>
        <Field label={<>Title <i>{(meta.title || '').length} of 100</i></>}><Saved maxLength="100" value={meta.title} onSave={title => set({ title })} /></Field>
        <Field label="Description"><Saved area rows="6" value={meta.description} onSave={description => set({ description })} /></Field>
        <Field label="Tags, separated by commas"><Saved value={meta.tags} onSave={tags => set({ tags })} /></Field>
        <hr />
        <h2>Where and when</h2>
        {channels?.length === 0 ? <p className="note">No channel is connected. <a href="#settings/channels">Connect one in Settings</a>, or save the videos from the Export step and upload them in YouTube Studio.</p> : channels && <>
          <Field label="Channel"><select value={channel} onChange={e => patch({ channel: e.target.value })}>{channels.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select></Field>
          <div className="field"><span>Who can see it</span><Choice label="Who can see it" options={WHEN} value={when} onChange={setWhen} /><small>{ABOUT[when]}</small></div>
          {when === 'schedule' && <Field label="Date and time (this PC's time)" className="short"><input type="datetime-local" value={date} onChange={e => setDate(e.target.value)} /></Field>}
          <Check label="Tell viewers this has realistic altered or AI-made content" checked={synthetic} onChange={setSynthetic} />
          {uploads.length > 0 && <Check label="Upload again (makes a second copy)" checked={again} onChange={setAgain} />}</>}
      </section>
      <aside className="side tint">
        <Thumbnails {...{ video, names, label, set, attempt, load, settings }} text={meta.thumbnail_text || ''} />
        <section className="stack tight"><h2>Upload these</h2>
          {names.map(n => <Check key={n} label={label(n)} checked={formats.includes(n)} onChange={() => setFormats(toggle(formats, n))} />)}</section>
      </aside>
      <Top slot={slot}><button className="primary" disabled={!formats.length || !channel} onClick={upload}>{GO[when]}</button></Top>
    </div>
  )
}

const SLUG = { '16:9': 'wide', '9:16': 'short', '1:1': 'square', custom: 'custom' }

function Thumbnails({ video, names, label, text, set, attempt, load, settings }) {
  const [chosen, setChosen] = useState(names[0])
  const [busy, setBusy] = useState('')
  const thumbs = video.thumbs || {}
  const make = (name, body) => api(`/videos/${video.id}/thumbnail`, { method: 'POST', body: { format: name, text, ...body } })
  const work = async (what, job) => { setBusy(what); await attempt(job); await load(); setBusy('') }
  const newText = async words => {
    await set({ thumbnail_text: words })
    // AI pictures have their text drawn in and cost money, so they stay as they are.
    await work('text', async () => { for (const n of names) if (!thumbs[n]?.ai) await make(n, { text: words }) })
  }
  return (
    <section className="stack">
      <h2>How it will look</h2>
      <div className="thumbs">{names.map(n => { const { width, height } = video.exports[n]; return (
        <button key={n} type="button" aria-pressed={chosen === n} aria-label={`Thumbnail, ${label(n)}`} onClick={() => setChosen(n)} style={{ flexGrow: width / height }}>
          <img alt="" style={{ aspectRatio: n === 'custom' ? width / height : n.replace(':', '/') }} src={fileUrl(video, `6_thumbnail_${SLUG[n]}.jpg`, thumbs[n]?.version || video.exports[n].version)} /></button>) })}</div>
      <b className="title">{video.meta?.title}</b>
      <Field label="Text on the thumbnail" hint={names.some(n => thumbs[n]?.ai) ? 'AI pictures keep the text they were made with.' : ''}><Saved value={text} onSave={newText} /></Field>
      <div className="stack tight"><span className="label">Change the picture for {label(chosen)}</span>
        <div className="row"><button disabled={!!busy} onClick={() => work('frame', () => make(chosen, { clip: (thumbs[chosen]?.clip || 0) + 1 }))}>{busy === 'frame' ? 'Changing…' : 'Other picture'}</button>
          {settings.openai_key_saved && <button disabled={!!busy} onClick={() => confirm('Make an AI picture? This uses your OpenAI credit.') && work('ai', () => make(chosen, { ai: true }))}>{busy === 'ai' ? 'Drawing…' : 'AI picture (paid)'}</button>}</div></div>
    </section>
  )
}
