export const STEPS = [
  { id: 'transcript', name: 'Transcript' }, { id: 'script', name: 'Script' }, { id: 'voice', name: 'Voice' },
  { id: 'assemble', name: 'Clips' }, { id: 'export', name: 'Export' }, { id: 'publish', name: 'Publish' },
]
export const BUSY = ['queued', 'running']
export const isBusy = v => Object.values(v.steps).some(s => BUSY.includes(s.status))
export const currentStep = v => STEPS.find(s => v.steps[s.id].status !== 'approved')?.id || 'publish'
