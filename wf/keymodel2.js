export const meta = {
  name: 'key-model-full-trading',
  description: 'Small change: support the single-key model with all trading permissions in the exchange preflight, with tests and an independent review',
  whenToUse: 'After the user decided on 2026-10-10 that his one Binance key keeps all its trading permissions',
  phases: [
    { title: 'Implement', detail: 'config key, preflight rules, tests' },
    { title: 'Check', detail: 'full toolchain and independent review in parallel' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const D = ROOT + '/docs/'
const PYX = ROOT + '/.venv/Scripts/python.exe'

const COMMON = `
PROJECT: autonomous multi-AI crypto trading desktop application for Windows 11 (entry ${D}README.md). Phase 2 (exchange connectivity, READ SIDE ONLY) is built and committed (HEAD dd489ad); this is a SMALL follow-up change requested by the user on 2026-10-10. Project root ${ROOT}; interpreter ${PYX} (CPython 3.14.6).
DECISION (docs/spec/readme-answers.md, section "Binance key model", the LAST row supersedes the earlier ones): the user wants ONE Binance API key that keeps ALL its trading permissions: Enable Reading, Enable Futures, Spot and Margin trading, Margin, Universal Transfer. This is a recorded user departure from SECURITY SC-D03 (two keys, read-only first). Not changed by the user and therefore still enforced (M§56): withdrawals OFF, internal transfer OFF, portfolio margin OFF. The assistant itself never holds or uses the key: the permissions belong to the PROGRAM, whose private key lives in the Vault.
CONTEXT: the preflight of "exchange status" (src/trader/sys/preflight and src/trader/admin/ctl; checks BX-DC-14.no_withdrawal_or_transfer, BX-DC-14.trading_scope, BX-DC-14.futures_permission) currently FAILS when enableFutures, enableSpotAndMarginTrading, enableMargin or permitsUniversalTransfer is on. The user's real run of 2026-10-10 showed exactly that for his key (Reading, Futures, Spot and Margin trading, Margin, Universal Transfer on; withdrawals, internal transfer, portfolio margin off; no IP restriction).
SCOPE LAW unchanged: Phase 2 read side only. No order, cancel or setting code, no listenKey, no network beyond localhost tests, no secrets anywhere, no agent ever uses a real key. The software live lock still refuses every order. Code rules: mypy --strict and ruff clean, Decimal for money, explicit utf-8, no magic numbers (named constants or configuration keys), fail closed, tests that can fail, pass with PYTHONUTF8 unset and =1. No git commits. Edit only the files the task needs. Be honest about anything not done. A previous attempt at this task was stopped before editing any code: verify with git diff HEAD and start from the committed state.
`
const strArr = { type: 'array', items: { type: 'string' } }
const OUT = {
  type: 'object',
  properties: { area: { type: 'string' }, summary: { type: 'string' }, files_changed: strArr, tests: { type: 'object', properties: { passed: { type: 'number' }, failed: { type: 'number' }, skipped: { type: 'number' }, command: { type: 'string' } } }, deviations: strArr, not_done: strArr, findings: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, severity: { type: 'string' }, problem: { type: 'string' }, proposed_fix: { type: 'string' } }, required: ['id', 'severity', 'problem'] } } },
  required: ['area', 'summary', 'not_done'],
}
async function run(label, phaseName, prompt) {
  let r = await agent(prompt, { label, phase: phaseName, schema: OUT })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase: phaseName, schema: OUT }) }
  return r
}

phase('Implement')
const impl = await run('implement', 'Implement', COMMON + `
ROLE: Engineer. Read the preflight and ctl code and their tests first, SECURITY SC-D03 and the Step 1b configuration registry (find where sec.* keys live and how keys are declared and loaded fail-closed).
Do: (1) add ONE configuration key for the exchange key model, in the namespace the documents use for exchange-key policy, declared exactly like the existing keys (class, type, default, LIVE-frozen flag if the registry has that concept, owner, introduced-in phase). Allowed values: SEPARATE_READ_TRADE (the original design), SINGLE_KEY_FUTURES (one key, Futures only) and SINGLE_KEY_FULL_TRADING (one key with all trading permissions: the user's decision). The DEFAULT is SINGLE_KEY_FULL_TRADING; an unknown value refuses to load (fail closed). (2) Make the preflight permission checks depend on the key model with this verdict matrix. Under ALL models: enableWithdrawals ON, enableInternalTransfer ON and enablePortfolioMarginTrading ON are FAIL; a missing or null restriction field is UNKNOWN, never PASS. Under SEPARATE_READ_TRADE: current behaviour EXACTLY (enableFutures, spot/margin trading, margin and universal transfer ON are FAIL). Under SINGLE_KEY_FUTURES: enableFutures ON is expected (PASS with a note that the key CAN place futures orders at the exchange once an order path exists); enableFutures OFF is a WARN (reads may still work, the later order path will need Futures); spot/margin trading, margin and universal transfer ON are FAIL. Under SINGLE_KEY_FULL_TRADING: enableFutures, enableSpotAndMarginTrading, enableMargin and permitsUniversalTransfer ON are each a WARN (never a silent PASS) stating that the software has no code for that capability and the permission is held by the user's decision; if one of them is OFF it is reported as an INFO/PASS line without judgement. (3) Add one NEW check BX-DC-14.key_model that is ALWAYS a WARN under both single-key models and absent under SEPARATE_READ_TRADE, saying plainly: one key carries trading permissions, any process that can read the Vault can place orders at the exchange once an order path exists, spot/margin/transfer capabilities exist that this software never uses, and the software live lock still refuses every order; it can never be a PASS and no option may silence it. WARN must not change the exit-code semantics already defined (0 only when every mandatory check passed; UNKNOWN gives 3; any FAIL gives 1). (4) Update the status report wording, the ctl docstring and the key-generation instructions so they no longer tell the user to create a READ-ONLY key when the model is a single-key model (tell him: for SINGLE_KEY_FULL_TRADING he may keep the permissions he chose; withdrawals and internal transfer must stay off). (5) Tests: a matrix over key model x every restriction flag proving the verdicts above (including null and missing fields), config load tests (default, each valid value, invalid value), exit-code tests, a test that the new WARN cannot be silenced, regression tests proving SEPARATE_READ_TRADE behaviour is unchanged; run 12 targeted mutations on the new logic and kill every survivor with a stronger assertion. (6) Append one short row to the Amendments section of docs/SECURITY.md (SC-D03 departure, answer id 'Key model 2026-10-10'); no other document edits. Run ruff, mypy --strict, the full pytest suite with PYTHONUTF8 unset and =1, and import-linter; fix failures at the root. Return honest counts.`)
if (!impl) throw new Error('Implement failed')
log('Implement: ' + impl.summary)

phase('Check')
const checks = await parallel([
  () => run('verify', 'Check', COMMON + `
ROLE: Verifier. Do NOT change product code. Run from the project root: ruff check, ruff format --check, mypy --strict (src tests scripts tools), import-linter, scripts/lock.py verify, pytest with PYTHONUTF8 unset and with PYTHONUTF8=1 (full suite). Scan that no write-capable exchange code or secret was introduced (git diff HEAD for the changed files). Report exact counts, anything failing, and whether the diff touches only what the implementer reports: ${JSON.stringify({ files: impl.files_changed, summary: impl.summary })}.`),
  () => run('review', 'Check', COMMON + `
ROLE: Adversarial reviewer. Do NOT change the tree except scratch under .cache/. Review the diff of the change (git diff HEAD) reported as: ${JSON.stringify({ files: impl.files_changed, summary: impl.summary, deviations: impl.deviations })}. Attack: any way a key model turns a FAIL into a PASS or WARN for withdrawals, internal transfer or portfolio margin; fail-open handling of missing or unknown restriction fields (None must be UNKNOWN); a config value that silently falls back to a weaker model; the key_model WARN being suppressible or absent under a single-key model; exit-code semantics changed by accident; wording that still calls the key read-only under a single-key model; SEPARATE_READ_TRADE behaviour changed. Run the tests yourself and try 12 targeted mutations on a COPY of the changed files under .cache/ and report survivors. Put findings with severity critical/major/minor in 'findings'; change nothing else.`),
])
return { implement: impl, verify: checks[0], review: checks[1] }
