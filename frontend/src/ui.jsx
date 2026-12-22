import { useEffect, useState } from 'react'

export const Field = ({ label, hint, children }) => (
  <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>
)

export const Check = ({ label, checked, onChange, disabled }) => (
  <label className="check"><input type="checkbox" checked={!!checked} disabled={disabled} onChange={e => onChange(e.target.checked)} />{label}</label>
)

/** A text box that keeps what you type and saves it when you leave it. */
export function Saved({ value, onSave, area, ...rest }) {
  const [text, setText] = useState(value ?? '')
  useEffect(() => setText(value ?? ''), [value])
  const Tag = area ? 'textarea' : 'input'
  return <Tag {...rest} value={text} onChange={e => setText(e.target.value)} onBlur={() => text !== (value ?? '') && onSave(text)} />
}

export const Upload = ({ label, accept, onFile, disabled }) => (
  <label className={'button' + (disabled ? ' off' : '')}>{label}
    <input type="file" hidden accept={accept} disabled={disabled} onChange={e => { const f = e.target.files[0]; e.target.value = ''; f && onFile(f) }} />
  </label>
)

export const time = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
export const countWords = t => (t || '').split(/\s+/).filter(Boolean).length
