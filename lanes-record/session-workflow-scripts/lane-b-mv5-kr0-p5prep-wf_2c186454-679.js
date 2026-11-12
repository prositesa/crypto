export const meta = {
  name: 'lane-b-mv5-kr0-p5prep',
  description: 'Parallel lane B: MV5 transport/stream seam then MV6 WS book sync; KR0 Kraken vocabulary; P5-P1 official fact checks; P5-P2 FakeBinance and outcome tables',
  phases: [
    { title: 'Implement', detail: 'four parallel tracks' },
    { title: 'Review', detail: 'independent reviewers' },
    { title: 'Fix', detail: 'apply confirmed findings' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const WTW = 'C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const MV = `${MAIN}/.cache/mv-design/PLAN.md`
const KR = `${MAIN}/.cache/kr-design/PLAN.md`
const P5 = `${MAIN}/.cache/p5-design/PLAN.md`
const P4 = `${MAIN}/.cache/p4-design/PLAN.md`
const FV = `${MAIN}/.cache/fv-design/PLAN.md`

const RULES = `
WORKSPACE (strict): code and tests go ONLY in the git worktree ${WT} (branch of PR #4); design/scratch outputs go ONLY under ${WT}/.cache/ (git-ignored). Never edit tracked files under ${MAIN} outside the worktree. NEVER run git commit/stash/checkout/reset/restore/merge/rebase/push, sync_state.py, or "linux_gate.py gate"; never edit scripts/linux_ledger.json or scripts/linux_gate.py; never touch ${WT}/.cache/claude-85437152/mutroot-a or mutroot-b. Other engineers are editing OTHER files right now (MV14/R12: src/trader_domain/risk_aggregate.py, risk_limits.py, risk_evaluate.py, risk_verify.py, src/trader/config/keys.py, docs/GLOSSARY.md, src/trader/risk/inputs.py, engine.py, src/trader/admin/ctl/risk*.py, app.py, entry.py, exit_codes.py, the property test files, tests/unit/ctl/test_risk_command.py; and the other lane-B tracks). Edit only the files your track owns; if you need another file, stop and report the exact change. No router, account, model, e-mail or LIVE action.
STATE: Phase 4 R11 is complete on this branch; MV14 and R12 are being written; MV0-MV1 are in main since 7422441c; the user's 2026-10-23 amendment (all four exchanges built completely with every product, futures-only by default, he switches products; FV plan ${FV}) binds every venue task: read the "AMENDMENT FV" text at the end of ${MV}, ${KR}, ${P5} and the FV hand-offs; the Kraken P4 amendment is now AMENDMENT 10 at the end of ${P4}.
LAWS: the plan's own laws for your task (MV laws section 5.1, KR laws 5.1), ${MAIN}/.cache/p4-impl/R11/claude-completion-20261022/PLAN.md sections 2-3 for house style; L0 trader_domain imports no other project package; exact types; every behaviour has a test that fails without it; match neighbouring code.
COMMANDS (from ${WT}): Windows: PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=${WT}/.cache/claude-85437152/pt/<track> <paths>; ruff: ${MAIN}/.venv/Scripts/ruff.exe check/format; mypy: PYTHONPATH as above ${MAIN}/.venv/Scripts/mypy.exe --strict <files>; Linux (authoritative; slots are busy, it queues): C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> -q -p no:cacheprovider. Code tracks finish with focused Windows+Linux green plus ONE broader Linux run of tests/architecture and the test packages you touched; ruff + mypy --strict clean. Known ledger failures (ignore): test_process_boundaries pywin32 IMP-3; ctl collect errors test_entry.py/test_key_model_wiring.py/test_market_entry.py; test_real_wiring.py skip. Mutations: draft the plan-listed ones {id, edit, path, old, new, tests} (old EXACT, unique), verify only on a scratch COPY of src (${WT}/.cache/claude-85437152/mut/<track>/src). Report exact observed numbers.`

const REPORT = { type: 'object', properties: { status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] }, files_changed: { type: 'array', items: { type: 'string' } }, tests_added: { type: 'array', items: { type: 'string' } }, windows_result: { type: 'string' }, linux_result: { type: 'string' }, lint_types: { type: 'string' }, deviations_from_plan: { type: 'string' }, needs_other_files: { type: 'string' }, mutations: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, edit: { type: 'string' }, path: { type: 'string' }, old: { type: 'string' }, new: { type: 'string' }, tests: { type: 'array', items: { type: 'string' } }, verified: { type: 'string' } }, required: ['id', 'edit', 'path', 'old', 'new', 'tests'] } }, open_issues: { type: 'string' } }, required: ['status', 'files_changed', 'windows_result', 'linux_result', 'lint_types', 'deviations_from_plan', 'open_issues'] }
const FINDINGS = { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } }, verdict: { type: 'string' } }, required: ['findings', 'verdict'] }

function track(s) {
  return agent(`You are the engineer for ${s.id}.\n${RULES}\n\nTASK: ${s.spec}\nFILES YOU OWN: ${s.owns}\nImplement it completely, then report.`, { label: `impl:${s.id}`, phase: 'Implement', schema: REPORT })
    .then(impl => impl ? parallel(s.lenses.map(l => () => agent(`Independent REVIEWER (${l}) for ${s.id} in ${WT}. Do not edit the shared tree (experiments only on scratch copies under ${WT}/.cache/claude-85437152/mut/rv-${s.id}/). Task: ${s.spec}\nOwned files: ${s.owns}\nEngineer's report: ${JSON.stringify(impl)}\nInspect the change (git -C ${WT} diff / status; read new files; for .cache outputs read them in full) against the plan text. Report real defects with evidence; no style nits.`, { label: `review-${l.split(' ')[0]}:${s.id}`, phase: 'Review', schema: FINDINGS }))).then(rv => ({ impl, reviews: rv.filter(Boolean) })) : null)
    .then(r => {
      if (!r) return { id: s.id, impl: null }
      const all = r.reviews.flatMap(x => x.findings || [])
      if (!all.length) return { id: s.id, impl: r.impl, reviews: r.reviews, fix: null }
      return agent(`You are the engineer for ${s.id} again.\n${RULES}\n\nTASK: ${s.spec}\nFILES YOU OWN: ${s.owns}\nVerify each reviewer finding; fix real ones (with tests where code), rebut wrong ones with evidence; re-run checks; report.\nFINDINGS: ${JSON.stringify(all)}`, { label: `fix:${s.id}`, phase: 'Fix', schema: { ...REPORT, properties: { ...REPORT.properties, findings_resolution: { type: 'string' } } } }).then(fix => ({ id: s.id, impl: r.impl, reviews: r.reviews, fix }))
    })
}

const MV5 = { id: 'MV5', lenses: ['plan conformance and correctness', 'test strength'], owns: 'the files ${MV} section "MV5 Transport and stream seam for three venues" lists (new request_signer.py, hmac_key.py, scrub.py, stream_seam.py and the transport hot files it names) and their tests; NOT src/trader_domain/venues.py (KR0 owns it now; report needed rows)',
  spec: `MV5 (${MV} "### MV5 Transport and stream seam for three venues", slot after MV0 which is done): implement exactly as written, including its tests, mutations and must-NOTs, plus whatever the AMENDMENT FV at the end of ${MV} says about MV5 (seams that later carry every product; Kraken rows are KR4 later, keep the seam venue-generic). Existing Binance behaviour byte-unchanged.` }
const MV6 = { id: 'MV6', lenses: ['plan conformance and correctness', 'test strength'], owns: 'NEW src/trader_domain/ws_book.py and its tests (and the LA-MV1 frames it uses; if LA-MV1 frames are missing, use .cache/fv-fixtures and the saved docs, and say so)',
  spec: `MV6 (${MV} "### MV6 L0 WebSocket book sync for Bybit and OKX", slot after MV5): implement exactly as written (pure L0 book sync, sequence/checksum rules of each venue from the saved official docs, gap and resync behaviour), with tests and mutations.` }
const KR0 = { id: 'KR0', lenses: ['plan conformance and correctness', 'test strength'], owns: 'the files ${KR} section "### KR0 Kraken vocabulary, tables, tripwires and contracts" lists: src/trader_domain/venues.py, contract_family.py, risk_money.py, risk_inputs.py (the Kraken rows only), NEW src/trader/adapters/kraken/__init__.py, and the tripwire/contract tests it names',
  spec: `KR0 (${KR} "### KR0 ..."; its slot is NOW, overdue): implement exactly as written: VenueId.KRAKEN, segments, MarginModel.KRAKEN_PF, CredentialKind.HMAC_SHA512, descriptors, ContractVenue.KRAKEN_PF rows, the placeholder liquidation/segment rules that answer CALC_FAILURE / UNKNOWN until KR1 (entries refused), tripwires and contracts, plus the FV hand-off H-FV9 (Kraken MAIN never portfolio-margined) and any AMENDMENT FV text at the end of ${KR} that binds KR0. Every existing Binance/Bybit/OKX behaviour and golden unchanged; an enumeration over venues in existing tests that breaks because a fourth venue exists is fixed by the plan's rule, not by weakening the test (report each).` }
const P5P1 = { id: 'P5-P1', lenses: ['facts (re-check the most important answers against the official pages yourself)'], owns: `${WT}/.cache/p5-design-work/verify/ (new)`,
  spec: `P5-P1 (${MAIN}/.cache/ROADMAP.md item P5-P1): re-read the OFFICIAL Binance pages for every fact ${P5} marks UNVERIFIED (COIN-M algo parameters, the -4120 date, the settlement prefix, delivery cancels, countdownCancelAll scope, the TradFi agreement error, listenKey per account or per key, and any other UNVERIFIED row; grep the plan for UNVERIFIED) and write one file per fact under ${WT}/.cache/p5-design-work/verify/ with the question, the answer, the exact official URL, the quoted line (at most 25 words), the access date, and VERIFIED / CONTRADICTED / STILL UNVERIFIED. Use ToolSearch "select:WebSearch,WebFetch"; official binance.com / developers.binance.com pages only; no login. Also write verify/INDEX.md listing every fact with its verdict and the plan line it settles.` }
const P5P2 = { id: 'P5-P2', lenses: ['fidelity (every row traceable to the P5 plan and the official docs; nothing invented)'], owns: `${WT}/.cache/p5-design-work/tables/ (new)`,
  spec: `P5-P2 (${MAIN}/.cache/ROADMAP.md item P5-P2): draft the FakeBinance wire_facts rows and the RC-FT / EX-T outcome tables of ${P5} into ${WT}/.cache/p5-design-work/tables/ (machine-readable JSON plus a README), exactly in the shape the P5 plan specifies for its E6 task to copy; every row cites the plan line and the official doc source; mark rows whose fact is still UNVERIFIED.` }

phase('Implement')
const mvP = track(MV5).then(r => track(MV6).then(r6 => [r, r6]))
const others = parallel([() => track(KR0), () => track(P5P1), () => track(P5P2)])
const [mv, rest] = await Promise.all([mvP, others])
return [...mv, ...rest]
