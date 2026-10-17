export const meta = {
  name: 'design-harden',
  description: 'Adversarial hardening of one read-only design plan: independent lenses attack it, every critical or major finding is verified by a refuter, then one reviser applies the confirmed ones to the plan. args: {plan, context, lenses:[[label, brief]], scratch}',
  whenToUse: 'After a phase_design run, before its amendments are folded into the other plans (first used for si-design and kr-design on 2026-10-16)',
  phases: [
    { title: 'Attack', detail: 'independent adversarial lenses' },
    { title: 'Verify', detail: 'a refuter per critical or major finding' },
    { title: 'Revise', detail: 'one reviser edits the plan with the confirmed findings' },
  ],
}

const ROOT = (args && args.root) || 'C:/Users/NSDAA/CRYPTO'  // args.root: a cloud clone (/home/user/crypto)
if (!args || !args.plan || !Array.isArray(args.lenses) || !args.lenses.length) throw new Error('args needs plan, lenses[[label, brief]]')
const PLAN = args.plan
const SCRATCH = args.scratch || PLAN.replace(/\/PLAN\.md$/, '') + '/harden'
const COMMON = `
PROJECT ${ROOT}: an autonomous multi-AI crypto futures trading program that runs in containers on the user's MikroTik CCR2116 router (RouterOS 7.24, arm64 Cortex-A72 16 cores, 16 GiB, container kernel 5.6.3) and trades Binance (USD-M, COIN-M), Bybit, OKX and Kraken futures from about 200 USD per exchange, live from day one. Every decision is in docs/spec/readme-answers.md (read every row dated 2026-10-15 and 2026-10-16) and docs/spec/RULES-PRECEDENCE.md. THE DESIGN UNDER ATTACK: ${PLAN} (read it in full). ${args.context || ''}
Other designs, read where your lens needs them: .cache/p4-design, p5-design, mv-design, si-design, kr-design, brain-design, learning-design, linux-design, p10-design, p12-design, p17-design (each PLAN.md with its AMENDMENTS at the end), .cache/static-ip/RECOMMENDATION.md.
READ ONLY: change no file except scratch under ${SCRATCH}/<your label>/; no git command that changes anything; no downloads; network only for official documentation pages (WebSearch, WebFetch) and, where your lens says so, a few keyless public GETs; no SSH, router or exchange account access.
FINDINGS: each with id, severity (critical: money can be lost beyond his ceilings, a key or secret can leak, the bot can widen its own permissions, or the design cannot work on this router or exchange; major: a real defect that would cost trading, block a needed action, contradict a recorded decision, rest on a wrong exchange fact, or make a task unbuildable as written; minor: everything else), the exact plan location (section and line), evidence (plan lines, other plan lines, DOC URLs, LIVE measurements, or a worked numeric example), and a concrete fix written so a reviser can apply it to the plan text. A claim without evidence is not a finding.`
const FIND = { type: 'object', properties: { lens: { type: 'string' }, summary: { type: 'string' }, findings: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, severity: { type: 'string', enum: ['critical', 'major', 'minor'] }, where: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['id', 'severity', 'where', 'problem', 'evidence', 'fix'] } } }, required: ['lens', 'summary', 'findings'] }
const VERDICT = { type: 'object', properties: { id: { type: 'string' }, real: { type: 'boolean' }, severity: { type: 'string', enum: ['critical', 'major', 'minor'] }, reason: { type: 'string' }, better_fix: { type: 'string' } }, required: ['id', 'real', 'severity', 'reason'] }

phase('Attack')
const verified = await pipeline(args.lenses,
  ([label, brief]) => agent(COMMON + `\nLENS: ${brief}`, { label: 'attack:' + label, phase: 'Attack', schema: FIND }),
  (rep, [label]) => parallel(((rep && rep.findings) || []).filter(f => f.severity !== 'minor').map(f => () =>
    agent(COMMON + `\nROLE: independent refuter. Try hard to REFUTE this finding from the ${label} lens by reading the plan and the sources yourself; set real=false if the plan already handles it, the evidence is wrong, or the fix would break a recorded decision; keep or change the severity; give a better fix if the proposed one is weak. Finding: ${JSON.stringify(f)}`, { label: 'verify:' + f.id, phase: 'Verify', schema: VERDICT })
      .then(v => ({ lens: label, ...f, verdict: v })))).then(vs => ({ lens: label, summary: rep && rep.summary, minor: ((rep && rep.findings) || []).filter(f => f.severity === 'minor'), checked: vs.filter(Boolean) }))
)
const ok = verified.filter(Boolean)
const confirmed = ok.flatMap(r => r.checked.filter(c => c.verdict && c.verdict.real))
const refuted = ok.flatMap(r => r.checked.filter(c => !(c.verdict && c.verdict.real)))
const minors = ok.flatMap(r => r.minor.map(m => ({ lens: r.lens, ...m })))
log('confirmed critical or major: ' + confirmed.length + '; refuted: ' + refuted.length + '; minor: ' + minors.length)

phase('Revise')
const REV = { type: 'object', properties: { applied: { type: 'array', items: { type: 'string' } }, rejected: { type: 'array', items: { type: 'string' } }, summary_ar: { type: 'string' }, questions_changed: { type: 'array', items: { type: 'string' } } }, required: ['applied', 'rejected', 'summary_ar'] }
const rev = await agent(COMMON.replace('READ ONLY: change no file except scratch', 'You may edit ONLY ' + PLAN + ' (and scratch') + `\nROLE: reviser. Apply to ${PLAN} every CONFIRMED finding below (critical and major, verified by an independent refuter; use the refuter's better_fix where given), editing the affected sections in place, including any amendment texts meant for other plans so they stay exact and ready to append, the task list, the hardening round, the Arabic summary and the open questions. Apply the minor findings that are clearly right and cheap. Then append at the end a section "## DESIGN HARDENING LOG" listing every finding id with applied or rejected and why. Keep every recorded user decision; where a finding would need a new user decision, add it to the open questions with a recommended default instead of deciding it. summary_ar: 6-10 plain Arabic lines for the user on what changed. Confirmed: ${JSON.stringify(confirmed)} Minor: ${JSON.stringify(minors)}`, { label: 'revise', phase: 'Revise', schema: REV })
return { confirmed: confirmed.map(c => ({ id: c.id, lens: c.lens, severity: c.verdict.severity, problem: c.problem })), refuted: refuted.map(c => ({ id: c.id, reason: c.verdict && c.verdict.reason })), minors: minors.length, revise: rev }
