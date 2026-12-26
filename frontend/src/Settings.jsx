import { useEffect, useState } from 'react'
import { api } from './api.js'
import { Check, Field, Saved, Upload } from './ui.jsx'
import { VersionCard } from './Update.jsx'
import { FORMATS, SUBTITLES, toggle } from './Steps.jsx'

const PROMPTS = [
  ['script', 'Script style', 7], ['title', 'Title', 2], ['description', 'Description', 3], ['tags', 'Tags', 2],
  ['thumbnail_text', 'Thumbnail text', 2], ['thumbnail_wide', 'AI thumbnail, horizontal', 3], ['thumbnail_tall', 'AI thumbnail, Short', 3],
]

function Key({ name, label, hint, settings, saveSettings }) {
  const saved = settings[name + '_saved']
  const [round, setRound] = useState(0) // a new round empties the box once the key is saved
  return (
    <Field label={label} hint={hint}>
      <span className="key"><Saved key={round} type="password" autoComplete="off" value="" placeholder={saved ? 'Saved. Type a new key to replace it.' : 'Paste the key'} onSave={async v => { if (await saveSettings({ [name]: v })) setRound(round + 1) }} />
        {saved && <button type="button" onClick={() => saveSettings({ [name]: '-' })}>Remove</button>}</span>
    </Field>
  )
}

export default function Settings({ settings, saveSettings, choices, attempt, update: version }) {
  const [channels, setChannels] = useState(null)
  const [connecting, setConnecting] = useState(false)
  const [reader, setReader] = useState(null)
  const [updating, setUpdating] = useState(false)
  useEffect(() => { attempt(async () => setChannels(await api('/channels'))) }, [attempt])
  useEffect(() => { attempt(async () => setReader(await api('/reader'))) }, [attempt])
  const s = settings
  const save = name => value => saveSettings({ [name]: value })
  const num = name => value => saveSettings({ [name]: Number(value) || 0 })
  const voices = lang => choices.voices.filter(v => v.lang === lang).map(v => <option key={v.id} value={v.id}>{v.name}, {v.gender} ({v.engine})</option>)
  const connect = async () => {
    setConnecting(true)
    const r = await attempt(() => api('/channels/connect', { method: 'POST' }))
    if (r) setChannels(r)
    setConnecting(false)
  }
  const update = async () => {
    setUpdating(true)
    const r = await attempt(() => api('/reader/update', { method: 'POST' }))
    if (r) setReader(r)
    setUpdating(false)
  }
  return (
    <>
      <header className="top"><h2>Settings</h2><span className="muted">Changes save when you leave a box.</span></header>
      <section className="card">
        <h3>Keys</h3>
        <p className="muted">One key is enough: OpenAI or Gemini. Keys stay on this computer and are only sent to the service they belong to.</p>
        <Key name="gemini_key" label="Google Gemini (free tier)" hint={<>Writes scripts and speaks them. Get one at <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">aistudio.google.com/apikey</a>.</>} {...{ settings, saveSettings }} />
        <Key name="openai_key" label="OpenAI (uses your credit)" hint={<>Enough on its own for scripts, voice and backup transcription. Also used for AI thumbnails when you ask. Get one at <a href="https://platform.openai.com/api-keys" target="_blank" rel="noreferrer">platform.openai.com/api-keys</a>.</>} {...{ settings, saveSettings }} />
        <Check label="If Gemini fails, use OpenAI for scripts" checked={s.use_openai_backup} onChange={save('use_openai_backup')} />
        <div className="row"><Key name="azure_key" label="Azure Speech (optional)" {...{ settings, saveSettings }} />
          <Field label="Azure region"><Saved value={s.azure_region} onSave={save('azure_region')} placeholder="for example westeurope" /></Field></div>
      </section>
      <section className="card">
        <h3>YouTube channels</h3>
        {channels?.channels.map(c => <p key={c.id} className="line"><b>{c.title}</b><button onClick={() => confirm(`Disconnect ${c.title}?`) && attempt(async () => setChannels(await api('/channels/' + c.id, { method: 'DELETE' })))}>Disconnect</button></p>)}
        {channels && !channels.client && <p className="note">First upload the client file from Google Cloud. <a href="https://github.com/Carnegie2610/kimflow#connect-youtube" target="_blank" rel="noreferrer">See how to get it</a>.</p>}
        <div className="actions">
          {channels?.client && <button className="primary" disabled={connecting} onClick={connect}>{connecting ? 'Finish signing in, in the other tab…' : 'Connect a channel'}</button>}
          <Upload label={channels?.client ? 'Replace client file' : 'Upload client file'} accept=".json" onFile={file => attempt(async () => setChannels(await api('/channels/client', { method: 'POST', file })))} />
        </div>
      </section>
      <section className="card">
        <h3>Prompts</h3>
        {PROMPTS.map(([id, label, rows]) => (
          <Field key={id} label={label}><Saved area rows={rows} value={s.prompts[id]} onSave={v => saveSettings({ prompts: { [id]: v.trim() || s.default_prompts[id] } })} />
            {s.prompts[id] !== s.default_prompts[id] && <button className="plain" onClick={() => saveSettings({ prompts: { [id]: s.default_prompts[id] } })}>Back to the original</button>}</Field>
        ))}
        <Field label="AI voice notice, added to every description" hint="OpenAI requires you to tell viewers clearly that the voice is AI-generated."><Saved value={s.disclosure} onSave={save('disclosure')} /></Field>
      </section>
      <section className="card">
        <h3>Script and voice</h3>
        <div className="row">
          <Field label="Script language"><select value={s.script_language} onChange={e => save('script_language')(e.target.value)}><option value="same">Same as the reference</option><option value="en">English</option><option value="fil">Filipino</option></select></Field>
          <Field label="English voice"><select value={s.voice_en} onChange={e => save('voice_en')(e.target.value)}><option value="auto">Automatic, from your keys</option>{voices('en')}</select></Field>
          <Field label="Filipino voice"><select value={s.voice_fil} onChange={e => save('voice_fil')(e.target.value)}><option value="auto">Automatic, from your keys</option>{voices('fil')}</select></Field>
          <Field label="Speech-to-text model" hint="Bigger is more accurate but slower."><select value={s.whisper_model} onChange={e => save('whisper_model')(e.target.value)}><option value="base">base, fastest</option><option value="small">small</option><option value="medium">medium</option><option value="large-v3-turbo">large turbo, best</option></select></Field>
        </div>
      </section>
      <section className="card">
        <h3>Clips and export</h3>
        <Field label="Media folder" hint="Your clips and images, with one folder inside it per topic."><Saved value={s.library_folder} onSave={save('library_folder')} /></Field>
        <Field label="Music folder" hint="Only music you own or have a licence for."><Saved value={s.music_folder} onSave={save('music_folder')} /></Field>
        <div className="row">
          <Field label="How to pick clips"><select value={s.clip_picking} onChange={e => save('clip_picking')(e.target.value)}><option value="match">Match the script</option><option value="random">Random</option></select></Field>
          <Field label="Shortest clip (seconds)"><Saved type="number" step="0.5" min="1.5" value={s.clip_min} onSave={num('clip_min')} /></Field>
          <Field label="Longest clip (seconds)"><Saved type="number" step="0.5" min="1.5" value={s.clip_max} onSave={num('clip_max')} /></Field>
          <Field label="Transition (seconds)"><select value={s.transition_seconds} onChange={e => num('transition_seconds')(e.target.value)}><option value="0.3">0.3</option><option value="0.5">0.5</option><option value="0.8">0.8</option><option value="1">1</option></select></Field>
          <Field label="Music volume (%)"><Saved type="number" min="0" max="100" value={s.music_volume} onSave={num('music_volume')} /></Field>
        </div>
        <Field label="Transitions to choose from"><div className="chips">{Object.entries(choices.transitions).map(([id, name]) => <button key={id} type="button" className={s.transitions.includes(id) ? 'on' : ''} onClick={() => saveSettings({ transitions: toggle(s.transitions, id) })}>{name}</button>)}</div></Field>
        <Field label="Versions to make by default"><div className="chips">{FORMATS.map(([id, name]) => <button key={id} type="button" className={s.formats.includes(id) ? 'on' : ''} onClick={() => saveSettings({ formats: toggle(s.formats, id) })}>{name}</button>)}</div></Field>
        <div className="row">
          <Field label="Clips that do not fit the shape"><select value={s.fit} onChange={e => save('fit')(e.target.value)}><option value="crop">Fill the screen, cut the edges</option><option value="blur">Show all, blurred edges</option></select></Field>
          <Field label="Custom width"><Saved type="number" value={s.custom_width} onSave={num('custom_width')} /></Field>
          <Field label="Custom height"><Saved type="number" value={s.custom_height} onSave={num('custom_height')} /></Field>
          <Field label="Longest Short (seconds)" hint="0 means no limit."><Saved type="number" min="0" value={s.short_max_seconds} onSave={num('short_max_seconds')} /></Field>
        </div>
        <div className="row">
          <Field label="Subtitles, horizontal"><select value={s.subtitles_wide} onChange={e => save('subtitles_wide')(e.target.value)}>{SUBTITLES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
          <Field label="Subtitles, Short"><select value={s.subtitles_tall} onChange={e => save('subtitles_tall')(e.target.value)}>{SUBTITLES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
          <Field label="Quality"><select value={s.quality} onChange={e => num('quality')(e.target.value)}><option value="720">720p</option><option value="1080">1080p</option><option value="2160">4K</option></select></Field>
        </div>
      </section>
      <VersionCard {...version} />
      <section className="card">
        <h3>YouTube reader</h3>
        <p className="muted">YouTube changes often. If KimFlow stops reading links, update this part. The download is small.</p>
        <div className="actions"><button disabled={updating} onClick={update}>{updating ? 'Updating…' : 'Update the YouTube reader'}</button>
          {reader && <span className="muted">{reader.updated ? `Version ${reader.version} is ready. Close KimFlow and start it again to use it.` : `Version ${reader.version}`}</span>}</div>
      </section>
      <section className="card">
        <h3>AI models</h3>
        <p className="muted">Change these only when a service retires a model.</p>
        <div className="row">
          {[['gemini_model', 'Gemini, scripts'], ['gemini_light_model', 'Gemini, small tasks'], ['gemini_voice_model', 'Gemini, voice'], ['openai_model', 'OpenAI, text'], ['openai_voice_model', 'OpenAI, voice'], ['openai_transcribe_model', 'OpenAI, transcription'], ['openai_image_model', 'OpenAI, images']].map(([k, n]) =>
            <Field key={k} label={n}><Saved value={s[k]} onSave={save(k)} /></Field>)}
        </div>
      </section>
    </>
  )
}
