import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { Choice, Field, FormatTiles, Icon, Range, Ratio, Saved, Stepper, Switch, Tile, Upload, toggle, useListen } from './ui.jsx'
import { SHARED } from './Usage.jsx'
import { hasKey } from './Steps.jsx'
import { TransitionPicture } from './pictures/transitions.jsx'
import bee from './pictures/bee.svg'
import hives from './pictures/hives.svg'

const PROMPTS = [['script', 'Script'], ['title', 'Title'], ['description', 'Description'], ['tags', 'Tags'], ['thumbnail_text', 'Thumbnail text'],
  ['thumbnail_wide', 'AI thumbnail, horizontal'], ['thumbnail_tall', 'AI thumbnail, Short']]
const LISTENING = [['base', 'Fastest', 'base'], ['small', 'Fast', 'small'], ['medium', 'Accurate', 'medium'], ['large-v3-turbo', 'Best, slowest', 'large turbo']]
const MODELS = [['gemini_model', 'Gemini, scripts'], ['gemini_light_model', 'Gemini, small tasks'], ['gemini_voice_model', 'Gemini, voice'], ['openai_model', 'OpenAI, text'],
  ['openai_voice_model', 'OpenAI, voice'], ['openai_transcribe_model', 'OpenAI, transcription'], ['openai_image_model', 'OpenAI, images']]
const AUTO = [['transcript', 'Transcript', 'Go on as soon as the words are found.'], ['script', 'Script', 'Go on without reading the script first.'], ['voice', 'Voice', 'Go on without listening to the voiceover.'],
  ['assemble', 'Clips', 'Go on with the clips KimFlow picked.'], ['export', 'Export', 'Go on to Publish when the videos are made.']]
const LANGUAGES = { same: 'Same as the reference', en: 'English', fil: 'Filipino' }
const CAPTIONS = [['off', 'Off'], ['burn', 'In the picture'], ['file', 'CC file'], ['both', 'Both']]

const SECTIONS = [
  ['ai', 'AI services', 'One key is enough: Gemini or OpenAI. Keys stay on this computer and are only sent to the service they belong to.', Services],
  ['channels', 'YouTube channels', 'You pick the channel for each video when you publish it.', Channels],
  ['writing', 'Writing', 'What KimFlow tells the AI when it writes for you.', Writing],
  ['voice', 'Voice', 'What each new video starts with. You can change the voice on the video.', Voices],
  ['clips', 'Clips and music', 'Where your files are, and how KimFlow cuts them together.', ClipSettings],
  ['export', 'Export', 'What each new video starts with. You can change it on the video.', ExportSettings],
  ['approvals', 'Approvals', 'KimFlow stops after each step so you can check it. Turn a step on to let it go straight on.', Approvals],
  ['app', 'Updates and models', 'KimFlow asks before it downloads anything.', AppSettings],
]
const GROUPS = [['Accounts', 0, 2], ['Every new video', 2, 7], ['The app', 7, 8]]

const Group = ({ title, hint, children }) => <section className="group"><h2>{title}</h2>{hint && <p className="muted">{hint}</p>}{children}</section>
const Line = ({ title, hint, children }) => <div className="line"><div><b>{title}</b>{hint && <p className="muted">{hint}</p>}</div>{children}</div>

export default function Settings({ section, notes, settings, saveSettings, choices, attempt, update }) {
  const [channels, setChannels] = useState(null)
  const [saved, setSaved] = useState(false)
  const timer = useRef(null)
  useEffect(() => { attempt(async () => setChannels(await api('/channels'))) }, [attempt])
  useEffect(() => () => clearTimeout(timer.current), [])
  useEffect(() => setSaved(false), [section])
  const save = useCallback(async change => {
    const ok = await saveSettings(change)
    setSaved(!!ok)
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setSaved(false), 2500)
    return ok
  }, [saveSettings])

  const s = settings, auto = AUTO.filter(([id]) => s.auto[id]).length
  const voice = id => id === 'auto' ? 'Automatic' : choices.voices.find(v => v.id === id)?.name || 'Automatic'
  const now = {
    ai: [s.gemini_key_saved && 'Gemini', s.openai_key_saved && 'OpenAI', s.azure_key_saved && 'Azure'].filter(Boolean).join(', ') || 'No key yet',
    channels: channels ? channels.channels.length ? `${channels.channels.length} connected` : 'None connected' : '',
    writing: LANGUAGES[s.script_language],
    voice: [...new Set([voice(s.voice_en), voice(s.voice_fil)])].join(', '),
    clips: `${s.clip_min} to ${s.clip_max} s, ${s.transitions.length} ${s.transitions.length === 1 ? 'transition' : 'transitions'}`,
    export: `${s.quality === 2160 ? '4K' : s.quality + 'p'}, ${s.formats.map(f => f === 'custom' ? s.custom_ratio : f).join(', ')}`,
    approvals: auto ? `${auto} of 5 go straight on` : 'You check every step',
    app: update.info?.current ? 'Version ' + update.info.current : 'YouTube reader, AI models',
  }
  const [id, title, about, Panel] = SECTIONS.find(x => x[0] === section) || SECTIONS[0]
  return (
    <div className="settings">
      <nav className="rail" aria-label="Settings">{GROUPS.map(([name, from, to]) => (
        <div key={name}><p>{name}</p>{SECTIONS.slice(from, to).map(([key, label]) => (
          <a key={key} href={'#settings/' + key} aria-current={key === id ? 'page' : undefined}><b>{label}</b><small>{now[key]}</small></a>))}</div>))}</nav>
      <main>
        {notes}
        <header className="head"><div><h1>{title}</h1><p className="muted">{about}</p></div><span className="saved" role="status">{saved && 'Saved'}</span></header>
        <Panel key={id} {...{ s, save, choices, attempt, update, channels, setChannels }} />
      </main>
    </div>
  )
}

function Key({ name, label, cost, children, s, save, more }) {
  const [key, setKey] = useState('')
  const [open, setOpen] = useState(false)
  const has = s[name + '_saved']
  const put = async e => { e.preventDefault(); if (key.trim() && await save({ [name]: key })) { setKey(''); setOpen(false) } }
  return (
    <section className="service">
      <div><h2>{label} <i>{cost}</i></h2><p className="muted">{children}</p></div>
      {has && !open ? <div className="row middle"><span className="good"><Icon name="tick" size={14} />Key saved</span><button onClick={() => setOpen(true)}>Replace</button><button onClick={() => save({ [name]: '-' })}>Remove</button></div>
        : <form className="row" onSubmit={put}><input type="password" autoComplete="off" autoFocus={open} aria-label={label + ' key'} placeholder="Paste the key" value={key} onChange={e => setKey(e.target.value)} />
          <button disabled={!key.trim()}>Save</button>{open && <button type="button" onClick={() => { setOpen(false); setKey('') }}>Cancel</button>}</form>}
      {more}
    </section>
  )
}

function Services({ s, save }) {
  const link = (url, text = 'Get a key') => <a href={url} target="_blank" rel="noreferrer">{text}</a>
  return <>
    <Key name="gemini_key" label="Google Gemini" cost="free tier" {...{ s, save }}>Scripts, voices and clip matching. {link('https://aistudio.google.com/apikey')}</Key>
    <Key name="openai_key" label="OpenAI" cost="uses your credit" {...{ s, save }}>Scripts, voices, backup transcription, and AI thumbnails when you ask. {link('https://platform.openai.com/api-keys')}</Key>
    <Key name="azure_key" label="Azure Speech" cost="optional" {...{ s, save }}
      more={<Field label="Azure region" className="short"><Saved value={s.azure_region} onSave={azure_region => save({ azure_region })} placeholder="for example westeurope" /></Field>}>More voices, Filipino ones included. It needs a key and a region.</Key>
    <Switch label="If Gemini fails, use OpenAI for scripts" hint="This can use your OpenAI credit." checked={s.use_openai_backup} onChange={use_openai_backup => save({ use_openai_backup })} />
  </>
}

function Channels({ channels, setChannels, attempt }) {
  const [connecting, setConnecting] = useState(false)
  const connect = async () => {
    setConnecting(true)
    const r = await attempt(() => api('/channels/connect', { method: 'POST' }))
    if (r) setChannels(r)
    setConnecting(false)
  }
  if (!channels) return <p className="muted">Loading…</p>
  const help = <a href="https://github.com/Carnegie2610/kimflow#connect-youtube" target="_blank" rel="noreferrer">See how to get it</a>
  return <>
    {channels.channels.length > 0 && <div>{channels.channels.map(c => (
      <Line key={c.id} title={c.title} hint="Connected"><button onClick={() => confirm(`Disconnect ${c.title}?`) && attempt(async () => setChannels(await api('/channels/' + c.id, { method: 'DELETE' })))}>Disconnect</button></Line>))}</div>}
    {!channels.client && <p className="note">First upload the client file from Google Cloud. You need it once. {help}.</p>}
    <div className="row">
      {channels.client && <button className="primary" disabled={connecting} onClick={connect}>{connecting ? 'Finish signing in, in your browser…' : 'Connect a channel'}</button>}
      <Upload label={channels.client ? 'Replace client file' : 'Upload client file'} accept=".json" onFile={file => attempt(async () => setChannels(await api('/channels/client', { method: 'POST', file })))} />
    </div>
    {channels.client && <p className="muted">The client file comes from Google Cloud. {help}.</p>}
  </>
}

function Writing({ s, save }) {
  const [id, setId] = useState('script')
  const name = PROMPTS.find(p => p[0] === id)[1], original = s.default_prompts[id]
  return <>
    <Field label="Script language" className="short"><select value={s.script_language} onChange={e => save({ script_language: e.target.value })}>{Object.entries(LANGUAGES).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
    <Group title="Instructions">
      <Choice label="Instructions for" options={PROMPTS} value={id} onChange={setId} />
      <Field label={`How to write the ${name.startsWith('AI') ? name : name.toLowerCase()}`}>
        <Saved key={id} area rows={id === 'script' ? 11 : 5} value={s.prompts[id]} onSave={v => save({ prompts: { [id]: v.trim() || original } })} /></Field>
      <button className="start" disabled={s.prompts[id] === original} onClick={() => save({ prompts: { [id]: original } })}>Back to the original text</button>
    </Group>
    <Group title="AI voice notice">
      <Field label="Added to the end of every description" hint="OpenAI requires you to tell viewers clearly that the voice is AI-generated."><Saved value={s.disclosure} onSave={disclosure => save({ disclosure })} /></Field></Group>
  </>
}

function Voices({ s, save, choices, attempt }) {
  const [loading, listen] = useListen(attempt)
  const has = hasKey(s)
  const pick = (lang, name) => {
    const id = s['voice_' + lang], actual = id === 'auto' ? s.voice_now[lang] : id, engine = actual.split(':')[0]
    return <div className="row listen"><Field label={`${name} voice`}><select value={id} onChange={e => save({ ['voice_' + lang]: e.target.value })}><option value="auto">Automatic, from your keys</option>
      {choices.voices.filter(v => v.lang === lang).map(v => <option key={v.id} value={v.id}>{v.name}, {v.gender} ({{ gemini: 'Gemini', openai: 'OpenAI', azure: 'Azure', edge: 'Edge' }[v.engine]}{has[v.engine] ? '' : ', needs a key'})</option>)}</select></Field>
      <button className="icon" aria-label={`Listen to the ${name} voice`} disabled={!!loading || !has[engine]} onClick={() => listen(actual, lang)}>{loading === actual ? '…' : <Icon name="play" />}</button></div>
  }
  return <>
    <div className="row wideapart">{pick('en', 'English')}{pick('fil', 'Filipino')}</div>
    <Range min="-30" max="30" step="5" value={s.voice_speed} onSave={voice_speed => save({ voice_speed })} />
    <Group title="Listening to reference videos" hint="Used only when a video has no captions. It runs on this computer, and a better one takes longer.">
      <div className="tiles">{LISTENING.map(([id, name, model]) => <Tile key={id} on={s.whisper_model === id} onClick={() => save({ whisper_model: id })}><b>{name}</b><small>{model}</small></Tile>)}</div></Group>
  </>
}

function ClipSettings({ s, save, choices }) {
  const flip = id => { const transitions = toggle(s.transitions, id); transitions.length && save({ transitions }) }
  return <>
    <div className="row"><Field label="Media folder" hint="One folder inside it per topic."><Saved value={s.library_folder} onSave={library_folder => save({ library_folder })} /></Field>
      <Field label="Music folder" hint="Only music you own or have a licence for."><Saved value={s.music_folder} onSave={music_folder => save({ music_folder })} /></Field></div>
    <Group title="Choosing clips">
      <Choice label="How to pick clips" options={[['match', 'Match the script'], ['random', 'Random']]} value={s.clip_picking} onChange={clip_picking => save({ clip_picking })} />
      <div className="row"><Stepper label="Shortest clip" unit="s" min={1.5} max={s.clip_max} step={0.5} value={s.clip_min} onSave={clip_min => save({ clip_min })} />
        <Stepper label="Longest clip" unit="s" min={s.clip_min} max={60} step={0.5} value={s.clip_max} onSave={clip_max => save({ clip_max })} />
        <Stepper label="Music volume" unit="%" max={100} value={s.music_volume} onSave={music_volume => save({ music_volume })} /></div>
      <Switch label="Add music to new videos" checked={s.music_on} onChange={music_on => save({ music_on })} />
    </Group>
    <Group title="Clips that do not fit the shape">
      <div className="tiles fit"><Tile on={s.fit === 'crop'} onClick={() => save({ fit: 'crop' })}><span><img className="crop" alt="" src={bee} /></span><b>Fill the screen, cut the edges</b></Tile>
        <Tile on={s.fit === 'blur'} onClick={() => save({ fit: 'blur' })}><span><img className="blurred" alt="" src={bee} /><img className="small" alt="" src={bee} /></span><b>Show all, blurred edges</b></Tile></div></Group>
    <Group title="Transitions" hint={`KimFlow mixes the ones you select. ${s.transitions.length} selected.`}>
      <div className="row middle"><span className="label">Length</span><Choice label="Transition length" options={[[0.3, '0.3 s'], [0.5, '0.5 s'], [0.8, '0.8 s'], [1, '1 s']]} value={Number(s.transition_seconds)} onChange={transition_seconds => save({ transition_seconds })} /></div>
      <div className="tiles transitions">{Object.entries(choices.transitions).map(([id, name]) => <Tile key={id} on={s.transitions.includes(id)} onClick={() => flip(id)}><TransitionPicture id={id} /><b>{name}</b></Tile>)}</div></Group>
  </>
}

function ExportSettings({ s, save }) {
  const flip = id => { const formats = toggle(s.formats, id); formats.length && save({ formats }) }
  const subtitles = (name, key, shape) => { const mode = s[key]; return (
    <div className="stack"><span className="label">{name}</span><div className="captions"><div style={{ aspectRatio: shape }}><img alt="" src={hives} />
      {['burn', 'both'].includes(mode) && <p>a row of wooden hives</p>}{['file', 'both'].includes(mode) && <b>CC</b>}</div></div>
      <Choice label={'Subtitles, ' + name} options={CAPTIONS} value={mode} onChange={v => save({ [key]: v })} /></div>) }
  return <>
    <section className="stack"><h2>Versions to make</h2><FormatTiles chosen={s.formats} ratio={s.custom_ratio} onToggle={flip} />
      {s.formats.includes('custom') && <Ratio value={s.custom_ratio} quality={s.quality} onSave={custom_ratio => save({ custom_ratio })} />}</section>
    <Group title="Quality"><Choice label="Quality" options={[[720, '720p, fastest'], [1080, '1080p'], [2160, '4K, slow']]} value={Number(s.quality)} onChange={quality => save({ quality })} /></Group>
    <Group title="Subtitles"><div className="columns">{subtitles('Wide and square videos', 'subtitles_wide', '16 / 9')}{subtitles('Tall videos', 'subtitles_tall', '9 / 16')}</div></Group>
    <Group title="Longest Short" hint="YouTube treats vertical videos of up to 3 minutes as Shorts. 0 means no limit.">
      <div className="short"><Stepper label="Stop after" unit="s" max={3600} step={5} value={s.short_max_seconds} onSave={short_max_seconds => save({ short_max_seconds })} /></div></Group>
  </>
}

function Approvals({ s, save }) {
  return <>
  <div>{AUTO.map(([id, name, hint]) => <Switch key={id} label={name} hint={hint} checked={s.auto[id]} onChange={on => save({ auto: { [id]: on } })} />)}</div>
  <p className="note"><b>Publishing always waits for you.</b> KimFlow never uploads by itself.</p>
  </>
}

function AppSettings({ s, save, attempt, update }) {
  const [reader, setReader] = useState(null)
  const [busy, setBusy] = useState('')
  const [latest, setLatest] = useState(false)
  useEffect(() => { attempt(async () => setReader(await api('/reader'))) }, [attempt])
  const look = async () => {
    setBusy('app'); setLatest(false)
    const now = await update.act('check')
    setLatest(!!now && !now.new)
    setBusy('')
  }
  const refresh = async () => {
    setBusy('reader')
    const r = await attempt(() => api('/reader/update', { method: 'POST' }))
    if (r) setReader(r)
    setBusy('')
  }
  return <>
    <div>
      {update.info?.current && <Line title={`KimFlow ${update.info.current}`} hint={latest ? 'You have the latest version.' : 'KimFlow looks for a new version each time it opens.'}>
        <button disabled={!!busy} onClick={look}>{busy === 'app' ? 'Checking…' : 'Check for a new version'}</button></Line>}
      <Line title={`YouTube reader${reader ? ' ' + reader.version : ''}`} hint={reader?.updated ? `Version ${reader.version} is ready. Close KimFlow and start it again to use it.` : 'YouTube changes often. Update this if KimFlow stops reading links. The download is small.'}>
        <button disabled={!!busy} onClick={refresh}>{busy === 'reader' ? 'Updating…' : 'Update the YouTube reader'}</button></Line>
    </div>
    {s.usage_ready && <Switch label="Share anonymous usage" hint={SHARED} checked={s.share_usage !== 'no'} onChange={on => save({ share_usage: on ? 'yes' : 'no' })} />}
    <Group title="AI models" hint="Change these only when a service retires a model.">
      <div className="models">{MODELS.map(([k, n]) => <Field key={k} label={n}><Saved value={s[k]} onSave={v => save({ [k]: v })} /></Field>)}</div></Group>
  </>
}
