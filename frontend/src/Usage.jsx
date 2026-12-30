import { useEffect } from 'react'

export const SHARED = 'How often you open KimFlow, which steps finish or fail, your version, system and country. Never your links, titles, scripts, files or keys.'

/** Tells the user before anything is sent, and stays until they answer. */
export default function UsageNote({ settings, saveSettings }) {
  const { usage_ready: ready, share_usage: share } = settings
  useEffect(() => { if (ready && !share) saveSettings({ share_usage: 'shown' }) }, [ready, share, saveSettings])
  if (!ready || !['', 'shown'].includes(share)) return null
  return (
    <section className="update" aria-label="Usage">
      <h3>KimFlow shares anonymous usage with its maker</h3>
      <p className="muted">{SHARED} You can change this at any time in <a href="#settings/app">Settings</a>.</p>
      <div className="actions"><button onClick={() => saveSettings({ share_usage: 'yes' })}>OK</button>
        <button onClick={() => saveSettings({ share_usage: 'no' })}>Turn it off</button></div>
    </section>
  )
}
