export const meta = {
  name: 'train6c-integrated-review',
  description: 'Integrated batch review of train 6c (PR98+PR141+read surface+MV23+MV21/seed on train 5), with adversarial verification of findings',
  phases: [
    { title: 'Review', detail: 'three reviewers, one per area of the train delta' },
    { title: 'Verify', detail: 'a skeptic re-checks every MEDIUM-or-worse finding' },
  ],
}
const REPO = 'C:/Users/NSDAA/CRYPTO'
const BASE = 'origin/claude/train-20261106g'
const HEAD = 'origin/claude/train-20261107b'
const COMMON = `You review integration train 6c in ${REPO} (read-only: git, gh "/c/Program Files/GitHub CLI/gh.exe" --repo prositesa/crypto, file reads; at most one focused Docker leg via C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A --label <L> -- <paths> from a worktree you create with "git worktree add" under ${REPO}/.claude/worktrees/rv6c-<area> at ${HEAD}, started only when "docker ps --format {{.Names}} | grep -c trader-linux-slot" shows 3 or fewer; remove your worktree when done; never commit or push).
Train 6c = ${HEAD} (ffcb3e0c8) on top of the train-5 carrier ${BASE} (4fcbadb36). It adds: PR98 gate timeout keys (resolved with PR95's controls on claude/p5-pr98-resolve b4e0f3217: both key sets kept in keys.py, registry.py NAMESPACE_RULES, defaults export, GLOSSARY, config tests); PR141 3b4e2213b (contains PR104 audit abort, PR105 reader snapshots, PR107 read worker, PR108 admin read isolation, PR141 verified audit snapshot budget); the read surface claude/p5-read-surface d237cb335 (ports of PR83/85/87/89/97: control_fallback_codec, one bounded admin read surface for live.status/risk.status/integrity, native_risk_reads off the loop, functional waits in train-6 tests); MV23 two_leg.py (PR144 eee9ab24a); MV21 registry/start (PR145 a55bbaed7) and its seed store account_seed.py (PR147 2cb6df9c7); scope_mv.py keeps both MV grants. Each part had one independent review already (do not redo them); YOUR job is the INTEGRATED view: interactions between the parts, merge resolutions, things that only break in combination, contracts/architecture rules, test interference, and anything a per-part review could not see. Report only real defects with file:line, a concrete failure scenario and a fix; no style nits.`
const FIND = { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: {
  severity: { type: 'string', enum: ['BLOCKER', 'MAJOR', 'MEDIUM', 'MINOR'] }, area: { type: 'string' }, file: { type: 'string' },
  problem: { type: 'string' }, scenario: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'area', 'file', 'problem', 'scenario', 'fix'] } },
  checked: { type: 'string' } }, required: ['findings', 'checked'] }
const VERD = { type: 'object', properties: { real: { type: 'boolean' }, severity: { type: 'string' }, reason: { type: 'string' } }, required: ['real', 'severity', 'reason'] }
const AREAS = [
  { key: 'config', focus: 'the PR98+PR95 config union (keys.py, registry.py NAMESPACE_RULES order and matching, defaults.export.toml vs src/trader/config/export.py generation, GLOSSARY GL 2.14 rows vs test_documented_names, HUMAN-only rules), gate_timeouts.py consumers, and whether any train-5 code reads keys that the union changed' },
  { key: 'store-read', focus: 'PR141 (reader thread, read worker, audit abort, admin read isolation, verified audit snapshot budget) combined with the read surface (admin_reads.py, admin_composition.py, store/repos/admin.py financial_head, native_risk_reads.py, control_fallback_codec.py) and the train-5 store/journal code; bounded reads, cancellation, writer queueing, functional vs subject test budgets, and the add/add copies of these files in Root stack 129..142 (do they conflict semantically)' },
  { key: 'multivenue', focus: 'MV21 registry/start + seed store (account_seed.py, base.py GENERIC_WRITE_TABLES, exchange_cursor reuse) and MV23 two_leg.py in combination with train-5 execution code (ExecEngine, dispatch, recon N13 candidates, exec_ids client ids, retained jobs), pyproject import contracts and tests/architecture rules (scope_mv.py both grants, contracts.py), and whether the seed audit rows or two-leg journal rows interfere with existing audit readers' },
]
const results = await pipeline(
  AREAS,
  a => agent(`${COMMON}\nAREA: ${a.key}. Focus: ${a.focus}.`, { label: `review:${a.key}`, phase: 'Review', schema: FIND }),
  (rev, a) => {
    if (!rev) return null
    const serious = rev.findings.filter(f => f.severity !== 'MINOR')
    return parallel(serious.map(f => () => agent(`${COMMON}\nYou are a SKEPTIC. Try to REFUTE this finding of the ${a.key} reviewer by checking the code at ${HEAD} yourself (and the base where relevant). Default to real=false when the scenario cannot actually happen. Give the corrected severity if it is real.\nFINDING: ${JSON.stringify(f)}`, { label: `verify:${a.key}`, phase: 'Verify', schema: VERD }).then(v => ({ ...f, verdict: v }))))
      .then(vs => ({ area: a.key, checked: rev.checked, minors: rev.findings.filter(f => f.severity === 'MINOR'), verified: vs.filter(Boolean) }))
  },
)
return results.filter(Boolean)
