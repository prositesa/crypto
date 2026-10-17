export const meta = {
  name: 'key-model-single-futures',
  description: 'Small change: support the single-key (Futures only) model in the exchange preflight, with tests and an independent review',
  whenToUse: 'After the user chose one Binance key with Futures only on 2026-10-10',
  phases: [
    { title: 'Implement', detail: 'config key, preflight rule, tests' },
    { title: 'Check', detail: 'full toolchain and independent review in parallel' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const D = ROOT + '/docs/'
const PYX = ROOT + '/.venv/Scripts/python.exe'

const COMMON = `
PROJECT: autonomous multi-AI crypto trading desktop application for Windows 11 (entry ${D}README.md). Phase 2 (exchange connectivity, READ SIDE ONLY) is built and committed (HEAD dd489ad); this is a SMALL follow-up change requested by the user on 2026-10-10. Project root ${ROOT}; interpreter ${PYX} (CPython 3.14.6).
DECISION (docs/spec/readme-answers.md, section "Binance key model"): the user chose ONE Binance API key that carries FUTURES only, instead of the two-key design (separate read key and trade key, SECURITY SC-D03). Enable Reading and Enable Futures stay ON; Spot and Margin trading, Margin, Portfolio Margin, internal transfer, universal transfer and withdrawals must be OFF. This is a recorded user departure from SC-D03.
CONTEXT: the preflight of "exchange status" (src/trader/sys/preflight and src/trader/admin/ctl; the checks BX-DC-14.no_withdrawal_or_transfer, BX-DC-14.trading_scope, BX-DC-14.futures_permission) currently FAILS when enableFutures is on ("a read key reads only", SC-D03 (2)). The user's real run of 2026-10-10 showed exactly that outcome for his key.
SCOPE LAW unchanged: Phase 2 read side only. No order, cancel or setting code, no listenKey, no network use beyond localhost tests, no secrets anywhere, no agent ever uses a real key. Code rules: mypy --strict and ruff clean, Decimal for money, explicit utf-8, no magic numbers (named constants or configuration keys), fail closed, tests that can fail, pass with PYTHONUTF8 unset and =1. No git commits. Edit only the files your task needs. Be honest about anything not done.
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
ROLE: Engineer. Read the preflight and ctl code and their tests first, SECURITY SC-D03 and the config registry of Step 1b (find where sec.* keys live and how keys are declared and loaded fail-closed).
Do: (1) add ONE configuration key for the key model, in the namespace the documents use for exchange-key policy (declare it exactly like the existing keys: class, type, default, LIVE-frozen flag if the registry has that concept, owner, introduced-in phase): allowed values SEPARATE_READ_TRADE (the original design) and SINGLE_KEY_FUTURES (the user's choice); the DEFAULT is SINGLE_KEY_FUTURES because that is the user's recorded decision; an unknown value refuses to load (fail closed). (2) In the preflight, make the three permission checks depend on the key model: under SINGLE_KEY_FUTURES: enableFutures ON is expected (the check passes with an explicit note that this key CAN place futures orders at the exchange once an order path exists), enableFutures OFF is also accepted but reported as a WARN ("reads may still work; the later order path will need Futures"), and spot/margin/portfolio-margin trading, withdrawals, internal transfer and universal transfer ON remain FAIL; under SEPARATE_READ_TRADE keep the current behaviour exactly. (3) Add one NEW check BX-DC-14.key_model that is ALWAYS a WARN under SINGLE_KEY_FUTURES with the plain consequence ("one key carries Futures: any process that can read the Vault can place futures orders at the exchange once an order path exists; the software live lock still refuses all orders"), never a PASS, and absent under SEPARATE_READ_TRADE; WARN must not change the exit code semantics already defined (0 only when every mandatory check passed; UNKNOWN gives 3; any FAIL gives 1). (4) Update the status report wording, the ctl docstring and the key-generation instructions text so they no longer tell the user to create a READ-ONLY key when the key model is SINGLE_KEY_FUTURES (tell him: Enable Reading and Enable Futures only; everything else off). (5) Tests: a matrix over key model x each permission flag proving the verdicts above, config load tests (default, valid, invalid value), exit code tests, a test that the new WARN cannot be silenced, regression tests proving SEPARATE_READ_TRADE behaviour is unchanged; run 10 targeted mutations on the new logic and kill every survivor with a stronger assertion. (6) Append one short row to the Amendments section of docs/SECURITY.md (SC-D03 departure, answer id 'Key model 2026-10-10'); no other document edits. Run ruff, mypy --strict, the full pytest suite with PYTHONUTF8 unset and =1, and import-linter; fix failures at the root. Return honest counts.`)
if (!impl) throw new Error('Implement failed')
log('Implement: ' + impl.summary)

phase('Check')
const checks = await parallel([
  () => run('verify', 'Check', COMMON + `
ROLE: Verifier. Do NOT change product code. Run from the project root: ruff check, ruff format --check, mypy --strict (src tests scripts tools), import-linter, scripts/lock.py verify, pytest with PYTHONUTF8 unset and with PYTHONUTF8=1 (full suite). Scan that no write-capable exchange code or secret was introduced (git diff against HEAD for the changed files). Report exact counts, anything failing, and whether the diff touches only what the implementer reports: ${JSON.stringify({ files: impl.files_changed, summary: impl.summary })}.`),
  () => run('review', 'Check', COMMON + `
ROLE: Adversarial reviewer. Do NOT change the tree except scratch under .cache/. Review the diff of the change (git diff HEAD) reported as: ${JSON.stringify({ files: impl.files_changed, summary: impl.summary, deviations: impl.deviations })}. Attack: any way the new key model can turn a FAIL into a PASS for spot/margin/portfolio trading, withdrawals or transfers; fail-open handling of missing or unknown restriction fields (None must be UNKNOWN, never PASS); a config value that silently falls back to the weaker model; the WARN being suppressible; exit-code semantics changed by accident; wording that still calls the key read-only; behaviour of SEPARATE_READ_TRADE changed. Run the tests yourself and try 10 targeted mutations on a COPY of the changed files under .cache/ and report survivors. Report findings with severity critical/major/minor in 'findings' and put nothing else in the tree.`),
])
return { implement: impl, verify: checks[0], review: checks[1] }
