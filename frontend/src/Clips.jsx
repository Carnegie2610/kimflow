import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { api, fileUrl } from './api.js'
import { Check, Choice, Field, Icon, Stepper, formatName, shapeOf, thumb, time, toggle } from './ui.jsx'
import { Actions } from './Steps.jsx'
import { Wave } from './Wave.jsx'

const fileName = path => path.split('/').pop()

/** Subtitle lines, grouped like cues() in backend/steps/export.py. */
function cues(words, longest) {
  const out = []
  for (const [text, start, end] of words) {
    const line = out.at(-1)
    if (!line || /[.!?…]$/.test(line.text) || start - line.end > 0.8 || line.text.length + text.length + 1 > longest) out.push({ text, start, end })
    else { line.text += ' ' + text; line.end = end }
  }
  return out
}

export default function Clips({ video, state, act, approve, patch, settings, choices, attempt, busy, slot }) {
  const [library, setLibrary] = useState(null)
  const [items, setItems] = useState(video.timeline || [])
  const [past, setPast] = useState([])
  const [dirty, setDirty] = useState(false)
  const [sel, setSel] = useState(0)
  const [adding, setAdding] = useState(false)
  const [words, setWords] = useState([])
  const [playing, setPlaying] = useState(false)
  const [every, setEvery] = useState(5)
  const [shape, setShape] = useState(null)
  const media = useRef(null), head = useRef(null), clock = useRef(null), caption = useRef(null), track = useRef(null)
  const at = useRef(0)

  const look = useCallback(() => attempt(async () => setLibrary(await api('/library'))), [attempt])
  useEffect(() => { look() }, [look])
  const saved = JSON.stringify(video.timeline)
  useEffect(() => { setItems(video.timeline || []); setDirty(false); setPast([]); setAdding(false); setSel(s => Math.max(0, Math.min(s, (video.timeline?.length || 1) - 1))) }, [saved]) // eslint-disable-line
  useEffect(() => { video.voice_seconds && api(`/videos/${video.id}/file/3_words.json?v=${video.voice_version}`).then(setWords, () => setWords([])) }, [video.id, video.voice_version, video.voice_seconds])

  const overlap = Number(settings.transition_seconds), voice = video.voice_seconds || 0
  const shortest = Math.max(1.5, 2 * overlap + 0.5)
  const { starts, end } = useMemo(() => {
    let t = 0
    const starts = items.map(x => { const s = t; t += x.seconds - overlap; return s })
    return { starts, end: t + (items.length ? overlap : 0) }
  }, [items, overlap])
  const says = useMemo(() => starts.map((s, i) => words.filter(w => w[1] >= s - 0.01 && w[1] < (starts[i + 1] ?? Infinity) - 0.01).map(w => w[0]).join(' ')), [starts, words])

  const formats = video.formats?.length ? video.formats : settings.formats, ratio = video.custom_ratio ?? settings.custom_ratio
  const format = formats.includes(shape) ? shape : formats[0] || '16:9'
  const tall = shapeOf(format, ratio) < 1
  const made = video.preview_version > 0 && !dirty && (video.preview_format || formats[0]) === format
  const mode = tall ? video.subtitles_tall ?? settings.subtitles_tall : video.subtitles_wide ?? settings.subtitles_wide
  const lines = useMemo(() => ['burn', 'both'].includes(mode) ? cues(words, tall ? 22 : 42) : [], [words, tall, mode])

  // Everything that moves while playing is written straight to the page, so a long timeline stays smooth.
  const [room, setRoom] = useState(900)
  useLayoutEffect(() => {
    if (!track.current) return
    const o = new ResizeObserver(([e]) => setRoom(e.contentRect.width))
    o.observe(track.current)
    return () => o.disconnect()
  }, [items.length > 0]) // eslint-disable-line
  const length = Math.max(end, voice, 1), scale = Math.max(34, (room - 8) / length)
  const draw = useCallback((t, follow) => {
    at.current = t
    if (head.current) head.current.style.left = t * scale + 'px'
    if (clock.current) clock.current.textContent = `${time(t)} / ${time(voice)}`
    if (caption.current) caption.current.textContent = lines.find(l => t >= l.start && t < l.end + 0.25)?.text || ''
    const el = track.current
    if (follow && el && (t * scale < el.scrollLeft || t * scale > el.scrollLeft + el.clientWidth - 60)) el.scrollLeft = t * scale - 60
  }, [scale, voice, lines])
  useEffect(() => { draw(at.current) }, [draw, made, items.length])
  useEffect(() => {
    if (!playing) return
    let frame
    const go = () => {
      const t = media.current?.currentTime ?? 0
      draw(t, true)
      setSel(Math.max(0, starts.findLastIndex(s => t >= s)))
      frame = requestAnimationFrame(go)
    }
    go()
    return () => cancelAnimationFrame(frame)
  }, [playing, starts, draw])
  const jump = t => { if (media.current) media.current.currentTime = t; draw(t) }
  const play = () => playing ? media.current.pause() : attempt(() => media.current.play())
  useEffect(() => { setPlaying(false); if (media.current) media.current.currentTime = at.current }, [made, format])

  const change = (next, to = sel) => {
    media.current?.pause()
    setPast(p => [...p, { items, sel }].slice(-50))
    setItems(next); setDirty(true); setSel(to); setAdding(false)
    const t = next.slice(0, to).reduce((n, x) => n + x.seconds - overlap, 0)
    jump(t + 0.05)
  }
  const undo = () => { const p = past.at(-1); media.current?.pause(); setItems(p.items); setSel(p.sel); setPast(past.slice(0, -1)); setDirty(JSON.stringify(p.items) !== saved) }
  const set = values => change(items.map((x, n) => n === sel ? { ...x, ...values } : x))
  const move = by => { const n = [...items], [x] = n.splice(sel, 1); n.splice(sel + by, 0, x); change(n, sel + by) }
  const choose = async path => {
    const x = await attempt(() => api('/library/pick', { method: 'POST', body: { id: video.id, path, seconds: adding ? null : items[sel].seconds } }))
    if (!x) return
    if (adding) change([...items.slice(0, sel + 1), x, ...items.slice(sel + 1)], sel + 1)
    else change(items.map((y, n) => n === sel ? { ...x, transition: y.transition } : y))
  }
  const select = i => { media.current?.pause(); setSel(i); setAdding(false); jump(starts[i] + 0.05) }

  const picking = video.clip_picking || settings.clip_picking, matching = picking === 'match'
  const chosen = video.folders?.length ? video.folders : library?.folders.map(f => f.name) || []
  const actions = <Actions {...{ step: 'assemble', slot, state, act, approve, dirty }} save={() => act('/timeline', { method: 'PUT', body: items })}
    run={matching ? 'Match clips to the script' : 'Pick clips'} again={matching ? 'Match the script again' : 'Pick new random clips'} />
  const setup = library && (library.folders.length === 0
    ? <p className="note">No clips or images yet. Put some in <code>{library.root}</code>, one folder per topic, then <button className="plain" onClick={look}>look again</button>.</p>
    : <>
      <div className="field"><span>Pick from these folders</span>{library.folders.map(f => (
        <Check key={f.name} label={<>{f.name === '.' ? 'Main folder' : f.name} <i>{f.clips} clips, {f.images} images</i></>} checked={chosen.includes(f.name)}
          onChange={() => { const next = toggle(chosen, f.name); next.length && patch({ folders: next }) }} />))}</div>
      <div className="field"><span>How to pick</span><Choice label="How to pick" options={[['match', 'Match the script'], ['random', 'Random']]} value={picking} onChange={clip_picking => patch({ clip_picking })} />
        {matching && <small>KimFlow sends one small picture of each new clip to your AI service, once per clip. The clips themselves stay on this PC.</small>}</div></>)
  if (!items.length) return <div className="pad narrow"><h2>Choose where the clips come from</h2>{setup}{actions}</div>

  const cur = items[Math.min(sel, items.length - 1)], start = starts[Math.min(sel, items.length - 1)] || 0
  const weak = (x, i) => x.weak_at != null && Math.abs(x.weak_at - starts[i]) < 1
  const next = items[sel + 1]
  const listeners = { ref: media, onPlay: () => setPlaying(true), onPause: () => setPlaying(false), onEnded: () => setPlaying(false) }
  const gap = voice + 0.6 - end
  return (
    <div className="clips">
      {actions}
      <section className="stage" aria-label="Preview">
        <div className="screen"><div style={{ '--shape': shapeOf(format, ratio) }}>
          {made ? <video key={'v' + video.preview_version} {...listeners} preload="auto" src={fileUrl(video, '5_preview.mp4', video.preview_version)} onClick={play} />
            : <><img className={settings.fit === 'blur' ? 'whole' : ''} alt={fileName(cur.path)} key={cur.path} src={thumb(cur.path)} />
              <img className={settings.fit === 'blur' ? 'whole' : ''} alt="" key={cur.id + cur.path} src={thumb(cur.path, `&large=true&at=${(cur.start || 0).toFixed(1)}`)} onError={e => { e.target.style.display = 'none' }} />
              {next && <img hidden alt="" src={thumb(next.path, `&large=true&at=${(next.start || 0).toFixed(1)}`)} />}
              <p ref={caption} className={tall ? 'tall' : ''} />
              <audio key="a" {...listeners} preload="auto" src={fileUrl(video, '3_voice.wav', video.voice_version)} /></>}
        </div></div>
        <div className="controls"><button className="light" onClick={play}><Icon name={playing ? 'pause' : 'play'} />{playing ? 'Pause' : 'Play'}</button><span className="clock" ref={clock} />
          <span className="space">{made ? 'Quick preview, low quality' : 'Stills with your voiceover'}</span>
          {!made && !dirty && <button onClick={() => act('/preview', { body: { format } })}>Make a moving preview</button>}
          {formats.length > 1 && <Choice label="Shape" options={formats.map(f => [f, formatName(f, ratio).split(' ')[0]])} value={format} onChange={f => { media.current?.pause(); setShape(f) }} />}</div>
      </section>
      <section className="inspector" aria-label="Selected clip">
        <div><small>Clip {sel + 1} of {items.length}, starts at {time(start)}</small><h2>{fileName(cur.path)}</h2>
          {weak(cur, sel) && <p className="problem">No good match in these folders.</p>}</div>
        <div className="row">
          <Stepper key={cur.id} instant label="Seconds" value={cur.seconds} min={shortest} max={cur.kind === 'clip' ? cur.clip_seconds : 60} step={0.5} onSave={seconds => seconds !== cur.seconds && set({ seconds })} />
          <Field label="Then"><select value={cur.transition} onChange={e => set({ transition: e.target.value })}>{Object.entries(choices.transitions).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field></div>
        <div className="row tools">
          <button className="icon" title="Move earlier" aria-label="Move earlier" disabled={sel === 0} onClick={() => move(-1)}><Icon name="left" /></button>
          <button className="icon" title="Move later" aria-label="Move later" disabled={sel >= items.length - 1} onClick={() => move(1)}><Icon name="right" /></button>
          <button aria-pressed={adding} onClick={() => setAdding(!adding)}>Add after</button>
          <button disabled={items.length === 1} onClick={() => change(items.filter((_, n) => n !== sel), Math.max(0, sel - 1))}>Remove</button></div>
        {!playing && <Chooser key={cur.id + adding} {...{ video, attempt, choose, adding }} at={adding ? start + cur.seconds - overlap : start} current={adding ? null : cur.path} />}
      </section>
      <section className="timeline" aria-label="Timeline">
        {video.match_note && <p className="note warn">{video.match_note}</p>}
        <div className="row middle">
          <b>{items.length} clips for {time(voice)} of voice</b>
          <span className="muted space">{gap > 0.05 ? `KimFlow fills the last ${gap.toFixed(1)} s when you save.` : ''}</span>
          <label className="every">Every clip <input type="number" min={shortest} max="60" step="0.5" value={every} onChange={e => setEvery(e.target.value)} /> s</label>
          <button onClick={() => change(items.map(x => ({ ...x, seconds: Math.min(x.kind === 'clip' ? x.clip_seconds : 60, Math.max(shortest, Number(every) || 5)) })))}>Apply to all</button>
          <details className="menu"><summary className="button">Folders</summary><div>{setup}<p className="muted">Then press “{matching ? 'Match the script again' : 'Pick new random clips'}”.</p></div></details>
          <button disabled={!past.length} onClick={undo}>Undo</button></div>
        <div className="track" ref={track}><div style={{ width: length * scale }}>
          <ol>{items.map((x, i) => (
            <li key={x.id} style={{ width: (i === items.length - 1 ? x.seconds : x.seconds - overlap) * scale }}>
              <button aria-pressed={i === sel} aria-label={`Clip ${i + 1}, ${fileName(x.path)}`} onClick={() => select(i)}><img loading="lazy" alt="" src={thumb(x.path)} /><span>{x.seconds} s</span>{weak(x, i) && <em title="No good match in these folders">!</em>}</button>
              <p>{says[i]}</p></li>))}</ol>
          <div className="sound" style={{ width: voice * scale }}><Wave url={fileUrl(video, '3_voice.wav', video.voice_version)} count={Math.min(1500, Math.max(150, Math.round(voice * 5)))} height={30} /></div>
          <i className="playhead" ref={head} />
        </div></div>
      </section>
    </div>
  )
}

/** Files for one moment of the video, the best matches first. */
function Chooser({ video, at, current, attempt, choose, adding }) {
  const [search, setSearch] = useState('')
  const [found, setFound] = useState(null)
  useEffect(() => {
    let old = false
    const wait = setTimeout(() => attempt(async () => {
      const r = await api(`/videos/${video.id}/suggest?at=${at}&search=${encodeURIComponent(search)}`)
      old || setFound(r)
    }), 300)
    return () => { old = true; clearTimeout(wait) }
  }, [video.id, at, search, attempt])
  const files = found?.files.filter(f => f.path !== current) || []
  return (
    <div className="chooser">
      <div className="head"><h3>{adding ? 'Add after this clip' : 'Swap it for'}</h3><button className="plain" onClick={() => choose(null)}>Random</button></div>
      <input type="search" placeholder="Search names and what is in the clips" aria-label="Search clips" value={search} onChange={e => setSearch(e.target.value)} />
      {found && !files.length && <p className="muted">{search ? 'Nothing found.' : 'There are no other files in the chosen folders.'}</p>}
      <div className="files">{files.map(f => (
        <button key={f.path} title={f.about || f.path} onClick={() => choose(f.path)}>
          <img loading="lazy" alt="" src={thumb(f.path)} /><span>{fileName(f.path).replace(/\.\w+$/, '')}</span>{f.fits && <b>Good match</b>}</button>))}</div>
      {found?.total > found?.files.length && <small>Showing {found.files.length} of {found.total}. Search to find others.</small>}
    </div>
  )
}
