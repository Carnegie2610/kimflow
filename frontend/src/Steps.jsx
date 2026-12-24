import { useEffect, useRef, useState } from 'react'
import { api, fileUrl } from './api.js'
import { Check, Field, Saved, Upload, countWords, time } from './ui.jsx'

export const STEPS = [
  { id: 'transcript', name: 'Transcript' }, { id: 'script', name: 'Script' }, { id: 'voice', name: 'Voice' },
  { id: 'assemble', name: 'Clips' }, { id: 'export', name: 'Export' }, { id: 'publish', name: 'Publish' },
]
const PANELS = { transcript: Transcript, script: Script, voice: Voice, assemble: Clips, export: Export, publish: Publish }

export function StepPanel(p) {
  const { step, video, busy, settings, saveSettings } = p
  const state = video.steps[step]
  const i = STEPS.findIndex(s => s.id === step)
  const waiting = STEPS.slice(0, i).find(s => video.steps[s.id].status !== 'approved')
  const working = ['queued', 'running'].includes(state.status)
  const Panel = PANELS[step]
  return (
    <section className="card">
      {working && <div className="working"><p>{state.message}</p><progress max="100" value={state.progress} /></div>}
      {state.status === 'error' && <div className="alert">{state.message}</div>}
      {waiting && !working ? <p className="muted">Approve the {waiting.name.toLowerCase()} step first.</p>
        : <fieldset disabled={busy}><Panel {...p} state={state} /></fieldset>}
      {step !== 'publish' && <div className="auto"><Check label={`Auto-continue: approve the ${STEPS[i].name.toLowerCase()} step for me and go straight on`}
        checked={settings.auto[step]} onChange={on => saveSettings({ auto: { [step]: on } })} /></div>}
    </section>
  )
}

/** The run and approve buttons every step ends with. */
function Actions({ step, state, act, approve, run, again = 'Run again', dirty, save, children }) {
  const made = ['review', 'approved'].includes(state.status)
  return (
    <div className="actions">
      {dirty ? <button className="primary" onClick={save}>Save changes</button>
        : made && <button className="primary" onClick={() => approve(step)}>{state.status === 'approved' ? 'Next step' : 'Approve and continue'}</button>}
      <button className={made ? '' : 'primary'} onClick={() => (!made || state.status === 'error' || confirm('Run this step again? The current result and the later steps will be replaced.')) && act('/run/' + step)}>{made ? again : run}</button>
      {children}
    </div>
  )
}

function useDraft(value) {
  const [text, setText] = useState(value || '')
  useEffect(() => setText(value || ''), [value])
  return [text, setText, text.trim() !== (value || '').trim()]
}

function Transcript({ video, state, act, approve }) {
  const [text, setText, dirty] = useDraft(video.transcript)
  const [language, setLanguage] = useState(video.language || 'en')
  useEffect(() => { video.language && setLanguage(video.language) }, [video.language])
  const save = () => act('/text/transcript', { method: 'PUT', body: { text, language } })
  return (
    <>
      <h3>Transcript</h3>
      <p className="muted">{video.transcript ? `${countWords(text)} words, from ${video.transcript_source}. Fix any mistakes before you approve.` : 'Get it from the link, upload the audio, or paste it below.'}</p>
      <textarea rows="16" value={text} onChange={e => setText(e.target.value)} placeholder="Paste the transcript here" />
      <Field label="Language of the reference video">
        <select value={language} onChange={e => { setLanguage(e.target.value); video.transcript && act('/text/transcript', { method: 'PUT', body: { text, language: e.target.value } }) }}>
          <option value="en">English</option><option value="fil">Filipino</option>
          {!['en', 'fil'].includes(language) && <option value={language}>{language}</option>}
        </select>
      </Field>
      {video.url || video.transcript
        ? <Actions {...{ step: 'transcript', state, act, approve, dirty, save }} run="Get the transcript">
            <Upload label="Upload audio" accept="audio/*,video/*" onFile={file => act('/audio/transcript', { file })} /></Actions>
        : <div className="actions"><button className="primary" disabled={!dirty} onClick={save}>Save transcript</button>
            <Upload label="Upload audio" accept="audio/*,video/*" onFile={file => act('/audio/transcript', { file })} /></div>}
    </>
  )
}

function Script({ video, state, act, approve, patch, settings, attempt }) {
  const [text, setText, dirty] = useDraft(video.script)
  const [copied, setCopied] = useState(false)
  const save = () => act('/text/script', { method: 'PUT', body: { text } })
  const copy = () => attempt(async () => {
    const { prompt } = await api(`/videos/${video.id}/prompt`)
    await navigator.clipboard.writeText(prompt)
    setCopied(true)
    setTimeout(() => setCopied(false), 2500)
  })
  const c = video.check
  return (
    <>
      <h3>Script</h3>
      <div className="row">
        <Field label="Script language">
          <select value={video.script_language || settings.script_language} onChange={e => patch({ script_language: e.target.value, voice: null })}>
            <option value="same">Same as the reference</option><option value="en">English</option><option value="fil">Filipino</option>
          </select>
        </Field>
        <Field label="My angle"><Saved value={video.angle} onSave={angle => patch({ angle })} placeholder="Your opinion, an example or an extra fact" /></Field>
      </div>
      <div className="two">
        <Field label={`Reference transcript (${countWords(video.transcript)} words)`}><textarea rows="18" readOnly value={video.transcript || ''} /></Field>
        <Field label={`Your script (${countWords(text)} words, about ${time(countWords(text) / 150 * 60)})`}>
          <textarea rows="18" value={text} onChange={e => setText(e.target.value)} placeholder="Write it with AI, or paste your own" /></Field>
      </div>
      {c && !dirty && (
        <div className={'note' + (c.copied.length ? ' warn' : ' good')}>
          {c.copied.length ? <><b>{c.copied_percent}% of the script still matches the reference word for word.</b> Reword these:
            <ul>{c.copied.slice(0, 8).map((x, i) => <li key={i}>“{x}”</li>)}</ul></> : <b>No long phrases are copied from the reference.</b>}
          {c.new_numbers.length > 0 && <p>Check these numbers, they are not in the reference: {c.new_numbers.join(', ')}</p>}
        </div>
      )}
      <p className="muted">The writing style comes from your script prompt in <a href="#settings">Settings</a>.</p>
      <Actions {...{ step: 'script', state, act, approve, dirty, save }} run="Write the script" again="Write it again">
        <button onClick={copy}>{copied ? 'Copied' : 'Copy prompt'}</button></Actions>
    </>
  )
}

function Voice({ video, state, act, approve, patch, settings, choices, attempt }) {
  const wanted = video.script_language || settings.script_language
  const lang = ['en', 'fil'].includes(wanted) ? wanted : video.language === 'fil' ? 'fil' : 'en'
  const voice = video.voice || settings.voice_now[lang]
  const [playing, setPlaying] = useState('')
  const player = useRef(null)
  const listen = id => attempt(async () => {
    setPlaying(id)
    try {
      const sound = await api('/voices/preview', { method: 'POST', body: { voice: id, lang }, raw: true })
      player.current?.pause()
      player.current = new Audio(URL.createObjectURL(sound))
      await player.current.play()
    } finally { setPlaying('') }
  })
  useEffect(() => () => player.current?.pause(), [])
  const has = { gemini: settings.gemini_key_saved, openai: settings.openai_key_saved, azure: settings.azure_key_saved && settings.azure_region, edge: true }
  return (
    <>
      <h3>Voice</h3>
      {video.own_voice
        ? <p className="note">Using the audio you uploaded. <button className="plain" onClick={() => act('/audio/voice', { method: 'DELETE' })}>Use an AI voice instead</button></p>
        : Object.entries(choices.engines).map(([engine, name]) => (
          <div key={engine} className="engine">
            <h4>{name}{!has[engine] && <a href="#settings"> Add the key</a>}</h4>
            <div className="voices">
              {choices.voices.filter(v => v.engine === engine && v.lang === lang).map(v => (
                <div key={v.id} className={voice === v.id ? 'on' : ''}>
                  <label><input type="radio" name="voice" checked={voice === v.id} onChange={() => patch({ voice: v.id })} />{v.name}<small>{v.gender}</small></label>
                  <button disabled={!has[engine] || !!playing} onClick={() => listen(v.id)}>{playing === v.id ? 'Loading…' : 'Listen'}</button>
                </div>
              ))}
            </div>
          </div>
        ))}
      <Field label={`Speed: ${video.voice_speed ?? settings.voice_speed}%`} hint="0 is normal.">
        <Range min="-30" max="30" step="5" value={video.voice_speed ?? settings.voice_speed} onSave={voice_speed => patch({ voice_speed })} /></Field>
      {video.voice_seconds && <div className="result"><b>Voiceover, {time(video.voice_seconds)}</b><audio controls src={fileUrl(video, '3_voice.wav', video.voice_version)} /></div>}
      <Actions {...{ step: 'voice', state, act, approve }} run="Make the voiceover" again="Make it again">
        <Upload label="Upload my own audio" accept="audio/*" onFile={file => act('/audio/voice', { file })} /></Actions>
    </>
  )
}

function Range({ value, onSave, ...rest }) {
  const [v, setV] = useState(value)
  useEffect(() => setV(value), [value])
  const done = () => Number(v) !== value && onSave(Number(v))
  return <input type="range" {...rest} value={v} onChange={e => setV(e.target.value)} onPointerUp={done} onKeyUp={done} />
}

export const toggle = (list, x) => list.includes(x) ? list.filter(y => y !== x) : [...list, x]

function Clips({ video, state, act, approve, patch, settings, choices, attempt }) {
  const [library, setLibrary] = useState(null)
  const [items, setItems] = useState(video.timeline || [])
  const [dirty, setDirty] = useState(false)
  const [every, setEvery] = useState(5)
  const [words, setWords] = useState([])
  const [open, setOpen] = useState(null) // the row whose clip is being swapped, or added after
  useEffect(() => { attempt(async () => setLibrary(await api('/library'))) }, [attempt])
  useEffect(() => { setItems(video.timeline || []); setDirty(false); setOpen(null) }, [JSON.stringify(video.timeline)]) // eslint-disable-line
  useEffect(() => { video.voice_seconds && api(`/videos/${video.id}/file/3_words.json?v=${video.voice_version}`).then(setWords, () => setWords([])) }, [video.id, video.voice_version, video.voice_seconds])
  const change = next => { setItems(next); setDirty(true) }
  const set = (i, values) => change(items.map((x, n) => n === i ? { ...x, ...values } : x))
  const move = (i, by) => { const n = [...items]; const [x] = n.splice(i, 1); n.splice(i + by, 0, x); setOpen(null); change(n) }
  const choose = async path => {
    const { i, add } = open
    const x = await attempt(() => api('/library/pick', { method: 'POST', body: { id: video.id, path, seconds: add ? null : items[i].seconds } }))
    if (!x) return
    change(add ? [...items.slice(0, i + 1), x, ...items.slice(i + 1)] : items.map((y, n) => n === i ? { ...x, transition: y.transition } : y))
    setOpen(null)
  }
  const save = () => act('/timeline', { method: 'PUT', body: items })
  const chosen = video.folders || library?.folders.map(f => f.name) || []
  const overlap = Number(settings.transition_seconds)
  const picking = video.clip_picking || settings.clip_picking
  const matching = picking === 'match'
  let at = 0
  return (
    <>
      <h3>Clips</h3>
      {library && (library.folders.length === 0
        ? <p className="note">No clips or images yet. Put some in <code>{library.root}</code>, one folder per topic, then <button className="plain" onClick={() => attempt(async () => setLibrary(await api('/library')))}>look again</button>.</p>
        : <Field label="Pick from these folders"><div className="chips">{library.folders.map(f => (
            <button key={f.name} type="button" className={chosen.includes(f.name) ? 'on' : ''} onClick={() => patch({ folders: toggle(chosen, f.name) })}>
              {f.name === '.' ? 'Main folder' : f.name}<small>{f.clips} clips, {f.images} images</small></button>))}</div></Field>)}
      <Field label="How to pick" hint={matching ? 'KimFlow sends one small picture of each new clip to your AI service, once per clip. The clips themselves stay on this PC.' : ''}>
        <select value={picking} onChange={e => patch({ clip_picking: e.target.value })}><option value="match">Match the script</option><option value="random">Random</option></select></Field>
      {video.match_note && <p className="note warn">{video.match_note}</p>}
      {items.length > 0 && <>
        <div className="row bar">
          <b>{items.length} clips for {time(video.voice_seconds || 0)} of voice</b>
          <span>Set every clip to <input type="number" min="1.5" max="60" step="0.5" value={every} onChange={e => setEvery(e.target.value)} /> seconds
            <button onClick={() => change(items.map(x => ({ ...x, seconds: Number(every) || 5 })))}>Apply to all</button></span>
        </div>
        <ol className="timeline">
          {items.map((x, i) => {
            const start = at
            at += x.seconds - overlap
            const until = i === items.length - 1 ? Infinity : at
            const says = words.filter(w => w[1] >= start - 0.01 && w[1] < until - 0.01).map(w => w[0]).join(' ')
            const toggleOpen = add => setOpen(open?.i === i && open.add === add ? null : { i, add, at: add ? at : start })
            return (
              <li key={x.id}>
                <img loading="lazy" alt="" src={'/api/library/thumb?path=' + encodeURIComponent(x.path)} />
                <div className="name"><b>{x.path.split('/').pop()}</b><small>starts at {time(start)}, {x.kind}</small>
                  {says && <q>{says}</q>}
                  {x.weak_at != null && Math.abs(x.weak_at - start) < 1 && <small className="weak">No good match in these folders</small>}</div>
                <label>Seconds<input type="number" min="1.5" max={x.kind === 'clip' ? x.clip_seconds : 60} step="0.5" value={x.seconds} onChange={e => set(i, { seconds: Number(e.target.value) })} /></label>
                <label>Then<select value={x.transition} onChange={e => set(i, { transition: e.target.value })}>
                  {Object.entries(choices.transitions).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></label>
                <span className="tools">
                  <button title="Move up" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
                  <button title="Move down" aria-label="Move down" disabled={i === items.length - 1} onClick={() => move(i, 1)}>↓</button>
                  <button aria-expanded={open?.i === i && !open.add} onClick={() => toggleOpen(false)}>Swap</button><button aria-expanded={open?.i === i && open.add} onClick={() => toggleOpen(true)}>Add after</button>
                  <button disabled={items.length === 1} onClick={() => { setOpen(null); change(items.filter((_, n) => n !== i)) }}>Remove</button>
                </span>
                {open?.i === i && <Chooser key={open.add + ':' + open.at} {...{ video, attempt, choose }} at={open.at} current={x.path} />}
              </li>
            )
          })}
        </ol>
        <p className="muted">If your changes leave a gap at the end, KimFlow fills it with more clips when you save.</p>
      </>}
      {video.preview_version > 0 && !dirty && <div className="result"><b>Quick preview (low quality)</b><video controls src={fileUrl(video, '5_preview.mp4', video.preview_version)} /></div>}
      <Actions {...{ step: 'assemble', state, act, approve, dirty, save }} run="Pick clips" again={matching ? 'Match the clips again' : 'Pick new random clips'}>
        {items.length > 0 && !dirty && <button onClick={() => act('/preview')}>Make a quick preview</button>}</Actions>
    </>
  )
}

/** Files for one moment of the video, the best matches first. */
function Chooser({ video, at, current, attempt, choose }) {
  const [search, setSearch] = useState('')
  const [found, setFound] = useState(null)
  useEffect(() => {
    let old = false
    const wait = setTimeout(() => attempt(async () => {
      const r = await api(`/videos/${video.id}/suggest?at=${at}&search=${encodeURIComponent(search)}`)
      old || setFound(r)
    }), search ? 300 : 0)
    return () => { old = true; clearTimeout(wait) }
  }, [video.id, at, search, attempt])
  const files = found?.files.filter(f => f.path !== current) || []
  return (
    <div className="chooser">
      <span><input autoFocus placeholder="Search names and what is in the clips" aria-label="Search clips" value={search} onChange={e => setSearch(e.target.value)} />
        <button onClick={() => choose(null)}>Random</button></span>
      {found && !files.length && <p className="muted">{search ? 'Nothing found.' : 'There are no other files in the chosen folders.'}</p>}
      <div>{files.map(f => (
        <button key={f.path} title={f.about || f.path} onClick={() => choose(f.path)}>
          <img loading="lazy" alt="" src={'/api/library/thumb?path=' + encodeURIComponent(f.path)} />
          <b>{f.path.split('/').pop()}</b>{f.fits && <small className="fits">Good match</small>}</button>))}</div>
      {found?.total > found?.files.length && <small>Showing {found.files.length} of {found.total}. Search to find others.</small>}
    </div>
  )
}

export const FORMATS = [['16:9', 'Horizontal 16:9'], ['9:16', 'Short 9:16'], ['1:1', 'Square 1:1'], ['custom', 'Custom size']]
export const SUBTITLES = [['off', 'Off'], ['burn', 'Shown in the picture'], ['file', 'Separate file (CC button)'], ['both', 'Both']]

function Export({ video, state, act, approve, patch, settings }) {
  const formats = video.formats || settings.formats
  const quality = video.quality || settings.quality
  return (
    <>
      <h3>Export</h3>
      <Field label="Which versions should I make?"><div className="chips">{FORMATS.map(([id, name]) => (
        <button key={id} type="button" className={formats.includes(id) ? 'on' : ''} onClick={() => patch({ formats: toggle(formats, id) })}>{name}
          {id === 'custom' && <small>{settings.custom_width} × {settings.custom_height}</small>}</button>))}</div></Field>
      {formats.includes('9:16') && video.voice_seconds > settings.short_max_seconds && Number(settings.short_max_seconds) > 0 &&
        <p className="note">The voice is {time(video.voice_seconds)} long. The Short will stop at the last full sentence before {time(settings.short_max_seconds)}, because YouTube only treats vertical videos of up to 3 minutes as Shorts.</p>}
      <div className="row">
        <Field label="Quality"><select value={quality} onChange={e => patch({ quality: Number(e.target.value) })}><option value="720">720p, fastest</option><option value="1080">1080p</option><option value="2160">4K, slow</option></select></Field>
        <Field label="Subtitles, horizontal"><select value={video.subtitles_wide || settings.subtitles_wide} onChange={e => patch({ subtitles_wide: e.target.value })}>{SUBTITLES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
        <Field label="Subtitles, Short"><select value={video.subtitles_tall || settings.subtitles_tall} onChange={e => patch({ subtitles_tall: e.target.value })}>{SUBTITLES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
      </div>
      <Check label="Background music from my music folder" checked={video.music_on ?? settings.music_on} onChange={music_on => patch({ music_on })} />
      <div className="exports">{Object.entries(video.exports || {}).map(([name, x]) => (
        <div key={name} className="result"><b>{name}, {x.width} × {x.height}, {time(x.seconds)}, {x.mb} MB</b>
          <video controls src={fileUrl(video, x.file, x.version)} />
          <small>{x.music ? 'Music: ' + x.music : 'No music'}</small>
          <span><a href={fileUrl(video, x.file) + '&download=true'}>Save video</a>{x.srt && <a href={fileUrl(video, x.srt) + '&download=true'}>Save subtitles</a>}</span></div>))}</div>
      <Actions {...{ step: 'export', state, act, approve }} run="Export" again="Export again" />
    </>
  )
}

function Publish({ video, act, patch, attempt, load, settings }) {
  const [channels, setChannels] = useState(null)
  const [when, setWhen] = useState('private')
  const [date, setDate] = useState('')
  const [synthetic, setSynthetic] = useState(false)
  const [again, setAgain] = useState(false)
  const names = Object.keys(video.exports || {})
  const [formats, setFormats] = useState(names)
  useEffect(() => { attempt(async () => setChannels((await api('/channels')).channels)) }, [attempt])
  const meta = video.meta || {}
  const set = change => patch({ meta: { ...meta, ...change } })
  const channel = video.channel || channels?.[0]?.id || ''
  const uploads = Object.values(video.uploads || {})
  const upload = () => {
    if (when === 'schedule' && !date) return attempt(() => { throw new Error('Choose a date and time.') })
    const how = { private: 'as private', unlisted: 'as unlisted', public: 'and make public now', schedule: 'and schedule' }[when]
    const title = channels.find(c => c.id === channel)?.title
    if (confirm(`Upload ${formats.join(' and ')} to ${title} ${how}?`))
      act('/publish', { body: { channel, formats, when, synthetic, again, publish_at: date ? new Date(date).toISOString() : null } })
  }
  return (
    <>
      <h3>Publish</h3>
      {uploads.length > 0 && <div className="note good"><b>Uploaded</b><ul>{uploads.map(u => <li key={u.youtube_id}>{u.format}: <a href={u.url} target="_blank" rel="noreferrer">{u.url}</a> {u.publish_at ? 'goes public ' + new Date(u.publish_at).toLocaleString() : '(' + u.when + ')'}</li>)}</ul></div>}
      {video.upload_notes?.length > 0 && <div className="note warn">{video.upload_notes.map(n => <p key={n}>{n}</p>)}</div>}
      {video.meta_note && <p className="note">{video.meta_note}</p>}
      <Field label={`Title (${(meta.title || '').length} of 100)`}><Saved maxLength="100" value={meta.title} onSave={title => set({ title })} /></Field>
      <Field label="Description"><Saved area rows="6" value={meta.description} onSave={description => set({ description })} /></Field>
      <Field label="Tags, separated by commas"><Saved value={meta.tags} onSave={tags => set({ tags })} /></Field>
      <button onClick={() => act('/details')}>Write these again with AI</button>
      <h4>Thumbnails</h4>
      <Field label="Text on the thumbnail"><Saved value={meta.thumbnail_text} onSave={thumbnail_text => set({ thumbnail_text })} /></Field>
      <div className="thumbs">{names.map(n => <Thumb key={n} name={n} {...{ video, attempt, settings }} text={meta.thumbnail_text || ''} />)}</div>
      <h4>Upload to YouTube</h4>
      {channels?.length === 0 ? <p className="note">No channel is connected. <a href="#settings">Connect one in Settings</a>, or save the videos from the Export step and upload them in YouTube Studio.</p> : channels && <>
        <div className="row">
          <Field label="Channel"><select value={channel} onChange={e => patch({ channel: e.target.value })}>{channels.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select></Field>
          <Field label="When"><select value={when} onChange={e => setWhen(e.target.value)}><option value="private">Private, only I can see it</option><option value="unlisted">Unlisted, anyone with the link</option><option value="schedule">Schedule</option><option value="public">Public now</option></select></Field>
          {when === 'schedule' && <Field label="Date and time (this PC's time)"><input type="datetime-local" value={date} onChange={e => setDate(e.target.value)} /></Field>}
        </div>
        <div className="chips">{names.map(n => <button key={n} type="button" className={formats.includes(n) ? 'on' : ''} onClick={() => setFormats(toggle(formats, n))}>{n}</button>)}</div>
        <Check label="Tell viewers this has realistic altered or AI-made content" checked={synthetic} onChange={setSynthetic} />
        {uploads.length > 0 && <Check label="Upload again (makes a second copy)" checked={again} onChange={setAgain} />}
        <div className="actions"><button className="primary" disabled={!formats.length || !channel} onClick={upload}>Upload</button></div>
      </>}
    </>
  )
}

function Thumb({ name, video, text, attempt, settings }) {
  const slug = { '16:9': 'wide', '9:16': 'short', '1:1': 'square', custom: 'custom' }[name]
  const [version, setVersion] = useState(1)
  const [clip, setClip] = useState(0)
  const [busy, setBusy] = useState('')
  const make = async (ai, n = clip) => {
    setBusy(ai ? 'ai' : 'frame')
    const r = await attempt(() => api(`/videos/${video.id}/thumbnail`, { method: 'POST', body: { format: name, text, clip: n, ai } }))
    if (r) { setVersion(r.version); setClip(n) }
    setBusy('')
  }
  return (
    <div>
      <img alt={`Thumbnail ${name}`} className={slug} src={fileUrl(video, `6_thumbnail_${slug}.jpg`, version)} />
      <span>
        <button disabled={!!busy} onClick={() => make(false)}>Update text</button>
        <button disabled={!!busy} onClick={() => make(false, clip + 1)}>Other picture</button>
        {settings.openai_key_saved && <button disabled={!!busy} onClick={() => confirm('Make an AI picture? This uses your OpenAI credit.') && make(true)}>{busy === 'ai' ? 'Drawing…' : 'AI picture (paid)'}</button>}
      </span>
    </div>
  )
}
