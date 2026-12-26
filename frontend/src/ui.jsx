import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api.js'

const ICONS = {
  back: 'M15 5l-7 7 7 7', left: 'M19 12H5M11 6l-6 6 6 6', right: 'M5 12h14M13 6l6 6-6 6',
  tick: 'M5 13l4 4L19 7', turn: 'M7 4v14M3 8l4-4 4 4M17 20V6M13 16l4 4 4-4',
}
export const Icon = ({ name, size = 18 }) => name === 'play' || name === 'pause'
  ? <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="currentColor"><path d={name === 'play' ? 'M7 4l13 8-13 8z' : 'M6 4h4v16H6zM14 4h4v16h-4z'} /></svg>
  : <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={name === 'tick' ? 3 : 2} strokeLinecap="round" strokeLinejoin="round"><path d={ICONS[name]} /></svg>

export const Field = ({ label, hint, children, className = '' }) => (
  <label className={'field ' + className}><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>
)

export const Check = ({ label, checked, onChange, disabled }) => (
  <label className="check"><input type="checkbox" checked={!!checked} disabled={disabled} onChange={e => onChange(e.target.checked)} /><span>{label}</span></label>
)

export const Switch = ({ label, hint, checked, onChange }) => (
  <label className="switch"><span>{label}{hint && <small>{hint}</small>}</span>
    <input type="checkbox" role="switch" checked={!!checked} onChange={e => onChange(e.target.checked)} /></label>
)

/** A row of buttons where one is chosen. options: [value, label] pairs. */
export const Choice = ({ label, options, value, onChange }) => (
  <div className="choice" role="group" aria-label={label}>{options.map(([id, name]) => (
    <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)}>{name}</button>))}</div>
)

/** Pickers the size of a small card, with a picture. */
export const Tile = ({ on, onClick, children, className = '' }) => (
  <button type="button" className={'tile ' + className} aria-pressed={on} onClick={onClick}>{children}</button>
)

/** A text box that keeps what you type and saves it when you leave it. */
export function Saved({ value, onSave, area, ...rest }) {
  const [text, setText] = useState(value ?? '')
  useEffect(() => setText(value ?? ''), [value])
  const Tag = area ? 'textarea' : 'input'
  return <Tag {...rest} value={text} onChange={e => setText(e.target.value)} onBlur={() => text !== (value ?? '') && onSave(text)} />
}

/** Holds a value while it is being changed, and saves it once the changes stop. */
function useSoon(value, onSave) {
  const [now, setNow] = useState(value)
  const waiting = useRef(null)
  const save = useRef(onSave)
  save.current = onSave
  useEffect(() => { waiting.current || setNow(value) }, [value])
  const flush = useCallback(() => {
    if (!waiting.current) return
    clearTimeout(waiting.current.timer)
    const { next } = waiting.current
    waiting.current = null
    save.current(next)
  }, [])
  useEffect(() => flush, [flush]) // leaving the page saves too
  const change = (shown, next = shown) => {
    setNow(shown)
    clearTimeout(waiting.current?.timer)
    waiting.current = next === null ? null : { next, timer: setTimeout(flush, 500) }
  }
  return [now, change, flush]
}

/** A number with a minus and a plus button. `instant` saves every press, for values that only live on the page. */
export function Stepper({ label, value, onSave, min = 0, max = 9999, step = 1, unit = '', hint, instant }) {
  const [now, change] = useSoon(value, onSave)
  const fit = v => Math.min(max, Math.max(min, Math.round(v * 100) / 100))
  const by = d => { const v = fit((Number(now) || 0) + d); if (instant) onSave(v); else change(v) }
  const leave = () => {
    const v = now === '' ? value : fit(Number(now))
    change(v, null)
    if (v !== value) onSave(v)
  }
  return (
    <div className="field"><span>{label}</span>
      <div className="stepper" role="group" aria-label={label}>
        <button type="button" aria-label={label + ', less'} disabled={Number(now) <= min} onClick={() => by(-step)}>−</button>
        <span><input type="number" aria-label={label} min={min} max={max} step="any" value={now ?? ''} onChange={e => change(e.target.value, null)}
          onBlur={leave} onKeyDown={e => e.key === 'Enter' && e.target.blur()} />{unit}</span>
        <button type="button" aria-label={label + ', more'} disabled={Number(now) >= max} onClick={() => by(step)}>+</button>
      </div>{hint && <small>{hint}</small>}</div>
  )
}

export function Range({ value, onSave, ...rest }) {
  const [v, setV] = useState(value)
  useEffect(() => setV(value), [value])
  const done = () => Number(v) !== value && onSave(Number(v))
  return <Field label={'Speed: ' + (Number(v) ? `${Math.abs(v)}% ${v > 0 ? 'faster' : 'slower'}` : 'normal')}>
    <input type="range" {...rest} value={v} onChange={e => setV(e.target.value)} onPointerUp={done} onKeyUp={done} onBlur={done} /></Field>
}

/** Mirrors ratio() in backend/settings.py. */
export function readRatio(text) {
  const [a, b] = String(text).split(':').map(x => /^\d{1,4}(\.\d{1,3})?$/.test(x) ? Number(x) : 0)
  if (!a || !b) return { problem: 'Type a number in both boxes.' }
  if (a / b > 4 || a / b < 0.25) return { problem: 'That shape is too long. Stay between 4:1 and 1:4.' }
  return { a, b, shape: a / b }
}

/** The size in pixels. Mirrors size() in backend/steps/export.py. */
export function pixels(text, quality) {
  const { a, b, problem } = readRatio(text)
  if (problem) return null
  const scale = Math.min(quality / Math.min(a, b), 3840 / Math.max(a, b))
  const even = x => Math.round(x * scale / 2) * 2
  return `${even(a)} × ${even(b)}`
}

const QUICK = ['4:5', '4:3', '3:2', '2:1', '21:9']
export function Ratio({ value, quality, onSave }) {
  const [now, change, flush] = useSoon(value, onSave)
  const [a = '', b = ''] = now.split(':')
  const set = next => change(next, readRatio(next).problem ? null : next)
  const clean = e => e.target.value.replace(',', '.').replace(/[^\d.]/g, '')
  const { problem } = readRatio(now)
  return (
    <div className="ratio" role="group" aria-label="Your aspect ratio">
      <span className="label">Your aspect ratio</span>
      <div><input inputMode="decimal" aria-label="Ratio, width" value={a} onChange={e => set(`${clean(e)}:${b}`)} onBlur={flush} /><b>:</b>
        <input inputMode="decimal" aria-label="Ratio, height" value={b} onChange={e => set(`${a}:${clean(e)}`)} onBlur={flush} />
        <button type="button" className="icon" aria-label="Turn the shape on its side" title="Turn the shape on its side" onClick={() => set(`${b}:${a}`)}><Icon name="turn" /></button></div>
      <Choice label="Common shapes" options={QUICK.map(q => [q, q])} value={now} onChange={set} />
      <p className={problem ? 'problem' : 'muted'} role="status">{problem || `Exports at ${pixels(now, quality)} pixels.`}</p>
    </div>
  )
}

export const Upload = ({ label, accept, onFile, disabled }) => (
  <label className={'button' + (disabled ? ' off' : '')}>{label}
    <input type="file" className="hide" accept={accept} disabled={disabled} onChange={e => { const f = e.target.files[0]; e.target.value = ''; f && onFile(f) }} />
  </label>
)

/** Plays a short example of a voice. Returns the voice that is loading and the function to start one. */
export function useListen(attempt) {
  const [loading, setLoading] = useState('')
  const player = useRef(null)
  useEffect(() => () => player.current?.pause(), [])
  const listen = (voice, lang) => attempt(async () => {
    setLoading(voice)
    try {
      const sound = await api('/voices/preview', { method: 'POST', body: { voice, lang }, raw: true })
      player.current?.pause()
      player.current = new Audio(URL.createObjectURL(sound))
      await player.current.play()
    } finally { setLoading('') }
  })
  return [loading, listen]
}

export const time = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
export const countWords = t => (t || '').split(/\s+/).filter(Boolean).length
export const toggle = (list, x) => list.includes(x) ? list.filter(y => y !== x) : [...list, x]
export const thumb = (path, more = '') => '/api/library/thumb?path=' + encodeURIComponent(path) + more

export const SUBTITLES = [['off', 'Off'], ['burn', 'In the picture'], ['file', 'Separate file (CC button)'], ['both', 'Both']]
export const FORMATS = [['16:9', 'Horizontal'], ['9:16', 'Short'], ['1:1', 'Square'], ['custom', 'Custom']]
export const shapeOf = (format, ratio) => readRatio(format === 'custom' ? ratio : format).shape || 1
/** "Short 9:16", or "Custom 4:5" for the shape the user typed. */
export const formatName = (format, ratio) => `${FORMATS.find(f => f[0] === format)?.[1] || ''} ${format === 'custom' ? ratio || '' : format}`.trim()

export function Shape({ shape, on, size = 38 }) {
  return <span className="shape" style={{ height: size + 4 }}><i className={on ? 'on' : ''} style={{ width: size * Math.min(1, shape) , height: size / Math.max(1, shape) }} /></span>
}
export const FormatTiles = ({ chosen, ratio, onToggle }) => (
  <div className="formats">{FORMATS.map(([id, name]) => (
    <Tile key={id} on={chosen.includes(id)} onClick={() => onToggle(id)}><Shape shape={shapeOf(id, ratio)} on={chosen.includes(id)} /><b>{name}</b><small>{id === 'custom' ? ratio : id}</small></Tile>))}</div>
)
