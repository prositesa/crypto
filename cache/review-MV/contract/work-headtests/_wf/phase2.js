export const meta = {
  name: 'phase-2-exchange-read',
  description: 'Phase 2 only: exchange connectivity, READ SIDE ONLY. HttpTransport, Vault, local Ed25519 key generation, Binance read adapter, clock offset, preflight and ctl commands, with tests and a short report',
  whenToUse: 'Implement exactly Phase 2 after the user approved it on 2026-10-09',
  phases: [
    { title: 'Foundations', detail: 'transport, vault and key generation, adapter types and clock offset' },
    { title: 'Adapter', detail: 'Binance read adapter and ctl preflight commands' },
    { title: 'Verify', detail: 'toolchain, integration and public-endpoint shape check' },
    { title: 'Review', detail: '2 independent lenses' },
    { title: 'Fix', detail: 'apply confirmed findings' },
    { title: 'Report', detail: 'short report and the commands the user runs' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const D = ROOT + '/docs/'
const PYX = ROOT + '/.venv/Scripts/python.exe'

const COMMON = `
PROJECT: autonomous multi-AI crypto trading desktop application for Windows 11 (entry ${D}README.md). The user approved PHASE 2 ONLY on 2026-10-09 and chose CODE ONLY with a short report (no new large documents). Project root ${ROOT}; interpreter ${PYX} (CPython 3.14.6, project venv). Step 1b (skeleton, configuration schema, Store opener, locks, tooling) is done and committed; build on it, do not redesign it.

READ FIRST (Grep by id, read the relevant sections completely): ${D}spec/readme-answers.md (the user's answers; they win), ${D}README.md (Phase 2 row), ${D}ARCHITECTURE.md (AR-P-02, AR-D-06 HttpTransport seam, process and import boundaries, repository layout), ${D}EXECUTION.md (adapter interface, rate-limit budget, error taxonomy), ${D}SECURITY.md (secrets, Vault, supply chain, redaction), ${D}RECONCILIATION.md only where preflight is described, ${D}research/binance.md (Binance facts with VERIFIED / REQUIRES_VERIFICATION tags), ${D}GLOSSARY.md (names). The tree: src/trader/** (config and store exist), tests/**, import-linter contracts, locks under deps/.

SCOPE LAW (Phase 2): exchange connectivity, READ SIDE ONLY: HttpTransport, signing of read requests, Vault, local key generation, Binance read adapter (server time, exchange info, account, balances, positions, open orders in BOTH stores normal and algo, account configuration, API-key restrictions, rate-limit weights from headers), clock-offset estimation, preflight report, ctl commands, tests. FORBIDDEN: any code or constant that places, cancels or modifies an order or changes any account setting (no POST, PUT or DELETE to any trading, order, leverage, margin or position endpoint), listenKey or user-stream code (not in this phase), AI-provider code, strategy or learning code, anything that reads, prints or logs a secret, any attempt by an agent to obtain or use a real API key (agents have none and must never ask for one; authenticated calls against the real exchange are made only by the USER with their own key). The live lock stays: nothing here may be able to send an order.
NETWORK: tests talk only to localhost fake servers. Permitted outside localhost: (1) at most 20 UNAUTHENTICATED GET requests to Binance public futures endpoints (for example /fapi/v1/time and /fapi/v1/exchangeInfo on the host the documents name) to verify the real response SHAPE, each recorded in docs/evidence/phase-2/public-probes.md with time, URL and status (if the exchange is unreachable from this PC, that is a finding to report, not something to work around); (2) installing a new Python dependency ONLY if unavoidable: wheels only, hash-pinned, subject to the 3-day release-age policy in deps/release-policy.json (use scripts/lock.py), and listed in the report. Never download anything else.
NEVER fabricate an exchange response: test fixtures are derived from the response structures in the official documentation or from the permitted public probes, and are labelled SYNTHETIC unless captured from a real response.

CODE RULES: Python 3.13+ compatible, full type hints, mypy --strict and ruff clean, Pydantic v2 for validation; money and quantities are Decimal never float; UTC time only through the project's clock module; every open() has encoding="utf-8"; no import-time side effects; no magic numbers (named constants citing a document id, or configuration keys); no secrets anywhere (secret references only); never log or print secret values (use the project's scrubber); fail closed. Tests under tests/ must be able to FAIL; use the names/ids the documents give where they give them; tests must pass with PYTHONUTF8 unset and =1.
COLLABORATION: agents edit different parts of the tree concurrently. Edit ONLY the files in your scope; do not edit pyproject.toml or lock files except as the dependency rule above allows and then only the verify agent does it (request in needs_dependencies). Isolated caches: ${PYX} -m pytest <paths> -p no:cacheprovider -q ; ${PYX} -m mypy --strict --cache-dir .cache/mypy-<area> <paths> ; ${PYX} -m ruff check <paths> then ruff format <paths>. No git commits. Throwaway files go under .cache/. Be honest: list what is NOT done, what could not run and every deviation; never report as passed what was not executed.
`

const strArr = { type: 'array', items: { type: 'string' } }
const OUT = {
  type: 'object',
  properties: {
    area: { type: 'string' }, summary: { type: 'string' }, files_created: strArr,
    tests: { type: 'object', properties: { written: { type: 'number' }, passed: { type: 'number' }, failed: { type: 'number' }, skipped: { type: 'number' }, command: { type: 'string' } } },
    public_api: strArr, facts: strArr, deviations: strArr, needs_dependencies: strArr, not_done: strArr,
  },
  required: ['area', 'summary', 'files_created', 'not_done'],
}
const REVIEW_OUT = {
  type: 'object',
  properties: {
    lens: { type: 'string' }, overall_assessment: { type: 'string' },
    findings: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, severity: { type: 'string', enum: ['critical', 'major', 'minor'] }, area: { type: 'string', enum: ['transport', 'vault', 'adapter', 'ctl', 'clock', 'tests'] }, files: strArr, problem: { type: 'string' }, failure_scenario: { type: 'string' }, proposed_fix: { type: 'string' } }, required: ['id', 'severity', 'area', 'problem', 'proposed_fix'] } },
  },
  required: ['lens', 'findings', 'overall_assessment'],
}
const REPORT_OUT = {
  type: 'object',
  properties: {
    report_file: { type: 'string' }, test_totals: { type: 'string' },
    gates: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, status: { type: 'string', enum: ['PASSED', 'PARTIAL', 'NOT_RUN', 'FAILED'] }, note: { type: 'string' } }, required: ['id', 'status'] } },
    user_commands: strArr, summary: { type: 'string' },
  },
  required: ['summary'],
}
async function run(label, phaseName, prompt, schema) {
  const sch = schema || OUT
  let r = await agent(prompt, { label, phase: phaseName, schema: sch })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase: phaseName, schema: sch }) }
  return r
}
const P = (role, scope) => COMMON + '\nROLE: ' + role + '\n\n' + scope + '\n\nReturn the structured result (honest counts).'

// ================================================================ FOUNDATIONS
phase('Foundations')
const found = await parallel([
  () => run('transport', 'Foundations', P('Transport engineer (HttpTransport seam and request signing).', `
Your files: the transport package under src/trader (as the documents place it) and tests/unit/transport/** (or the documented path).
Implement the HttpTransport seam of AR-D-06: a typed protocol, an implementation on the HTTP client the documents choose (httpx2 as locked) and the stdlib fallback the documents describe, ONE shared contract test suite that both implementations must pass against a localhost fake server (headers, query encoding, timeouts, connection errors, non-2xx bodies, response size cap, redirect refusal, TLS verification on, no proxy surprises, HTTP/1.1 behaviour as the documents require); request signing for READ calls exactly as Binance documents it for Ed25519 (and the HMAC variant only if the documents require it; verify the signing payload rules in the official docs via the permitted public reading of documentation, not by guessing), the signed timestamp taken from the clock-offset-corrected clock interface (define a Protocol; another agent implements the estimator), recvWindow from configuration; response header extraction of weight and order-count headers; a rule that the transport NEVER retries any request by itself and never follows redirects; a scrubber hook so URLs and headers are redacted in every log and exception. No Binance-specific endpoint logic here. Export the public API in public_api.`)),
  () => run('vault-keygen', 'Foundations', P('Secrets engineer (Vault and local key generation).', `
Your files: the vault and key-generation modules under src/trader (as the documents place them), the ctl subcommands for keys and secrets ONLY in a module of their own (another agent wires the ctl entry point; expose plain functions plus a small command registry), tests/unit/vault/**.
Implement the Vault interface per SECURITY: store and fetch named secrets, never return a secret in repr/str/logs, zeroise buffers where Python allows and say plainly where it does not; an in-memory fake for tests; the Windows implementation chosen by the documents (Credential Manager and/or DPAPI via the locked pywin32 package) with a unique, namespaced target name; tests that touch the real Windows store use a random test namespace and ALWAYS clean up (marker windows_credman). Local key generation: generate an Ed25519 key pair with the locked cryptography package; store the PRIVATE key only in the Vault (encrypted at rest as the documents describe), never write it to a file, never print it; print/export ONLY the public key in the exact PEM (SPKI) form Binance asks for when creating a self-generated API key (verify the required format in Binance official documentation); a command to set the API key id (not secret but stored with the key) through a hidden prompt (getpass), and a command to list key labels and fingerprints (SHA-256 of the public key) without any secret. Include a test that no secret value ever appears in captured stdout, stderr, logs or exception text across all command paths.`)),
  () => run('adapter-core', 'Foundations', P('Exchange-interface engineer (read-side types, errors, clock offset).', `
Your files: the exchange adapter interface and normalised read models under src/trader (as the documents place them), the clock-offset estimator inside the clock module the project already has (extend it, do not create a second clock), tests/unit/exchange_core/** and tests/unit/clock/** additions.
Implement: the ExchangeAdapter read-side Protocol of EXECUTION (server time, exchange info, account snapshot, balances, positions, open orders from both order stores, account configuration, API-key restrictions) with frozen Decimal-based Pydantic models (Order, AlgoOrder, Position, Balance, InstrumentSpec, AccountConfig, ApiRestrictions) that REJECT floats; the read-call outcome taxonomy of binance.md (ACCEPTED, REJECTED, RETRYABLE_FAILURE, RATE_LIMITED, AUTH_OR_CLOCK, STATE_CONFLICT, INDETERMINATE) with a mapping function that classifies unknown input as INDETERMINATE (fail closed); the clock-offset estimator (minimum-RTT sample of N, uncertainty from RTT, sample age, states OK / DEGRADED / NO_TRADE from configuration thresholds; the Windows Time service on this PC is NOT synchronised, so the estimator matters) over an injected TimeSource protocol and a fake time source for tests; the read-only guard: a typed capability object proving the adapter has NO write methods (a test that enumerates the public surface and fails if any name matches place/cancel/modify/set/transfer/withdraw/listen). Export the public API in public_api.`)),
])
const [tr, vk, ac] = found
log('Foundations: transport ' + (tr ? 'ok' : 'FAILED') + ', vault ' + (vk ? 'ok' : 'FAILED') + ', adapter-core ' + (ac ? 'ok' : 'FAILED'))
const fbrief = JSON.stringify(found.map(r => r && { area: r.area, summary: r.summary, files: r.files_created, api: r.public_api, facts: r.facts, not_done: r.not_done, deviations: r.deviations, needs_dependencies: r.needs_dependencies }))

// ================================================================ ADAPTER
phase('Adapter')
const adapt = await parallel([
  () => run('binance-read', 'Adapter', P('Binance read-side adapter engineer.', '\nFOUNDATIONS RESULT: ' + fbrief + `
Your files: the Binance adapter package under src/trader (as the documents place it) and tests/unit/binance_read/**, docs/evidence/phase-2/public-probes.md.
Implement BinanceAdapter on top of the HttpTransport and the adapter-core types: only these READ endpoints and only as binance.md documents them (verify each path, weight and field in the official docs; where binance.md says NOT DOCUMENTED or REQUIRES_VERIFICATION, implement defensively and say so): server time, exchange info (filters, symbol status, contract type), account and balances (current version), position risk, open orders, open ALGO orders (both stores must be queried and merged), account configuration reads that need no write (position mode, multi-assets mode, margin type per position), commission rate, and the API-key restrictions endpoint with the withdrawal-permission interpretation exactly as binance.md describes (never trust a field the documents mark unreliable). Responses are parsed into the Decimal models; unknown fields are tolerated but unknown ENUM values are surfaced, never coerced; every error is classified by the taxonomy; rate-limit weights from headers feed a budget tracker that refuses to exceed the budget in EXECUTION and reserves capacity for later emergency calls; the clock offset is measured from the server-time endpoint with the min-RTT method. No method may write. Tests use a localhost fake server whose fixtures are labelled SYNTHETIC and derived from documented shapes; add contract tests for every error class. Then perform the permitted unauthenticated public probes (at most 20 requests) to compare the REAL shapes of /time and /exchangeInfo with your parsers, record them, and fix mismatches.`)),
  () => run('ctl-preflight', 'Adapter', P('CLI and preflight engineer.', '\nFOUNDATIONS RESULT: ' + fbrief + `
Your files: the ctl entry point and command modules under src/trader_ctl (or where the documents place ctl), the preflight module, tests/unit/ctl/**.
Implement the console entry point of the project's ctl tool (check pyproject for the declared script name; do not change pyproject: if a script entry is missing request it in needs_dependencies/deviations) with: key commands wired from the vault agent (generate key, show public key, set key id via hidden prompt, list fingerprints); an exchange command group: ping (public time and exchange info, no key), status (uses the stored READ key to call the adapter and prints a compact, human-readable report: clock offset and its state, balances, open positions, open orders from both stores, account modes and the checks of the Binance preflight in the documents: one-way mode, single-asset mode, isolated margin, no foreign orders or positions on traded symbols, API restrictions with withdrawal permission, plus the SQLite grade of the Store); the report must say plainly what it could NOT verify (UNPROVEN items) and never print a secret or a full account identifier. Write against the adapter Protocol and the Vault interface with fakes in tests; a final integration test wires the real BinanceAdapter against a localhost fake server. Exit codes: 0 only when every mandatory check passed; any failure or UNKNOWN is non-zero. The real authenticated run is done by the USER: document the exact commands in a short docstring of the command group.`)),
])
const abrief = JSON.stringify(adapt.map(r => r && { area: r.area, summary: r.summary, files: r.files_created, api: r.public_api, not_done: r.not_done, deviations: r.deviations, needs_dependencies: r.needs_dependencies }))

// ================================================================ VERIFY
phase('Verify')
const verify = await run('verify-all', 'Verify', P('Integration and verification engineer. You may edit any file to make the whole fit (including pyproject and lock files for a justified dependency), record every change, and never weaken a test, lint or rule to make it pass.', '\nBRIEFS: ' + fbrief + ' ' + abrief + `
Do: (1) vet needs_dependencies (necessary? wheel only? 3-day release-age policy via scripts/lock.py; reject with reasons otherwise); (2) run the whole toolchain from the project root: ruff check and format check, mypy --strict on src and tests, pytest with PYTHONUTF8 unset and =1, import-linter (the new packages must fit the contracts; add or adjust contracts only to express the documented boundaries, never to hide a violation), the hash-pinned clean-venv install check if locks changed; fix every failure at its root cause; (3) scan: no write-capable exchange method or constant anywhere (grep for order, cancel, leverage, margin-type, position-side-dual set, listenKey, withdraw, transfer, and POST/PUT/DELETE usage in the exchange code), no secret in tracked files, no network client use outside the transport package, the one-way import boundaries hold; (4) one end-to-end run of the real ctl entry point in this shell: 'exchange ping' against the real public endpoints (unauthenticated, within the 20-request allowance already used by the adapter agent: count them) and 'exchange status' with the fake-server fixture, and record outputs; (5) write docs/evidence/phase-2/gates.md listing each Phase 2 gate of the amended README/AR-P-02 as PASSED, PARTIAL, NOT_RUN (with the reason: for example the authenticated check needs the user's key, the 48-hour soak needs a key and time) or FAILED with evidence. Return honest counts.`))
log('Verify: ' + (verify ? verify.summary : 'FAILED'))

// ================================================================ REVIEW
phase('Review')
const RC = COMMON + '\nROLE: Adversarial reviewer. Do NOT modify the tree except scratch files under .cache/. Verify by running things. Report only findings you would defend (area, files, problem, failure scenario, concrete fix), most severe first, at most about 15. Severity critical = anything that can send an order or change an account, a secret that can leak (stdout, stderr, logs, exceptions, repr, files), a fail-open path, a result reported as passed that was not executed; major = significant defect or gap; minor = polish.\nBRIEFS: ' + fbrief + ' ' + abrief + ' ' + JSON.stringify(verify && { summary: verify.summary, not_done: verify.not_done }) + '\n'
const reviews = await parallel([
  () => run('review:safety-secrets', 'Review', RC + 'LENS: safety-and-secrets. Attack: can any code path place, cancel, modify an order or change any setting (including through generic request helpers or a user-controlled path/method)? Can the private key or an API secret reach stdout, stderr, a log, a traceback, a repr, a test artifact or a file? Is the Vault interface misusable (returning bytes that get logged, keeping secrets in globals)? Can a hostile or malformed exchange response (huge body, unexpected enum, redirect, header injection) cause fail-open behaviour or a secret-bearing URL to be logged? Does the signed-request code leak the signature inputs? Is the withdrawal-permission check interpreted conservatively (UNKNOWN means not safe)? Windows realism: Credential Manager size limits, encoding of the PEM, cp1256 console printing of non-ASCII.', REVIEW_OUT),
  () => run('review:conformance-correctness', 'Review', RC + 'LENS: conformance-and-correctness. Check each Phase 2 deliverable against AR-P-02 (amended README row) and the Binance facts of research/binance.md: endpoint paths, signing rules, both order stores merged, clock offset logic (min-RTT, uncertainty), rate-limit budget logic, Decimal handling, error taxonomy (unknown becomes INDETERMINATE), ctl exit codes (0 only when every mandatory check passed), ctl output honesty (UNPROVEN items listed), import-linter boundaries, test quality (do tests fail when the code is broken? try 15 targeted mutations on a COPY of the tree under .cache/ and report survivors), and whether anything labelled SYNTHETIC is presented as real.', REVIEW_OUT),
])
const goodReviews = reviews.filter(Boolean)
const findings = goodReviews.flatMap(r => (r.findings || []).map(f => ({ ...f, lens: r.lens })))
const sev = { critical: 0, major: 0, minor: 0 }
findings.forEach(f => { sev[f.severity] = (sev[f.severity] || 0) + 1 })
log('Review findings: ' + JSON.stringify(sev))

// ================================================================ FIX
phase('Fix')
const byArea = {}
findings.forEach(f => { (byArea[f.area] = byArea[f.area] || []).push(f) })
const fixes = await parallel(Object.entries(byArea).map(([area, fs]) => () => run('fix:' + area, 'Fix', COMMON + '\nROLE: Owner of area "' + area + '" applying review findings. Edit only the files named in the findings and their tests. FINDINGS: ' + JSON.stringify(fs, null, 1) + '\nFor each finding verify it (reproduce with a test or by reading), then ACCEPT and fix at the root cause with a regression test, or REJECT with a specific reason. Never relax a test, lint or rule. Run the area checks afterwards. Report "ACCEPTED id: ..." / "REJECTED id: reason" in facts and anything unfixed in not_done.', OUT)))
log('Fixes: ' + fixes.filter(Boolean).length + '/' + Object.keys(byArea).length)

// ================================================================ REPORT
phase('Report')
const report = await run('phase-report', 'Report', COMMON + '\nROLE: Phase reporter. Run the COMPLETE verification fresh (ruff, mypy --strict, pytest with PYTHONUTF8 unset and =1, import-linter, scan for write-capable code and secrets) and write ' + D + 'evidence/phase-2/report.md : MAX TWO PAGES. Contents: what was built (one line per component), test counts, static analysis, each Phase 2 gate PASSED / PARTIAL / NOT_RUN / FAILED with the reason, review summary (' + JSON.stringify(sev) + '; fixes: ' + JSON.stringify(fixes.filter(Boolean).map(f => ({ area: f.area, facts: f.facts }))) + '), deviations and what was NOT done, and a section "What you run now" with the EXACT Windows commands (PowerShell) for the user: generate the key and show the public key, create the READ-ONLY key in Binance with Enable Reading only (no Futures trading, no withdrawals, no IP list needed for a self-generated key if the documents say so), set the key id through the hidden prompt, run the public ping, run the authenticated status and what a good result looks like. If the Write tool refuses to create the file, do NOT use another route: return the full text in summary. NEVER report PASSED for something not executed; if any critical item is open say Phase 2 is NOT complete.', REPORT_OUT)

return {
  foundations: found.map(r => r && { area: r.area, summary: r.summary, tests: r.tests, not_done: r.not_done }),
  adapter: adapt.map(r => r && { area: r.area, summary: r.summary, tests: r.tests, not_done: r.not_done }),
  verify: verify && { summary: verify.summary, tests: verify.tests, not_done: verify.not_done },
  review: { severity: sev, perLens: goodReviews.map(r => ({ lens: r.lens, n: (r.findings || []).length, assessment: r.overall_assessment })) },
  fixes: fixes.filter(Boolean).map(f => ({ area: f.area, summary: f.summary })),
  report,
}
