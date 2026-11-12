export const meta = {
  name: 'resume-cache-probe',
  description: 'Tiny probe: which agent calls replay from cache on resume (per key or prefix; is model part of the key)',
  phases: [{ title: 'Probe' }],
}
const v = (args && args.variant) || 1
const S = { type: 'object', properties: { word: { type: 'string' } }, required: ['word'] }
const out = await parallel([
  () => agent('Reply with the single word ALPHA in the word field. Do nothing else.', { label: 'a', phase: 'Probe', schema: S, model: 'haiku' }),
  () => agent(v === 1 ? 'Reply with the single word BRAVO in the word field. Do nothing else.' : 'Reply with the single word BRAVO2 in the word field. Do nothing else.', { label: 'b', phase: 'Probe', schema: S, model: 'haiku' }),
  () => agent('Reply with the single word CHARLIE in the word field. Do nothing else.', { label: 'c', phase: 'Probe', schema: S, model: 'haiku' }),
  () => agent('Reply with the single word DELTA in the word field. Do nothing else.', { label: 'd', phase: 'Probe', schema: S, model: v === 1 ? 'haiku' : 'sonnet' }),
  () => agent('Reply with the single word ECHO in the word field. Do nothing else.', { label: 'e', phase: 'Probe', schema: S, model: 'haiku' }),
])
return out
