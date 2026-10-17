export const meta = {
  name: 'phase3-harden',
  description: 'Phase 3 final hardening: T15-T19 are built and green (T19 only lacked the report file, written by the lead); run the seven independent auditors H1-H7, fix confirmed critical and major findings, final verify with the keyless live market commands',
  whenToUse: 'After chunk C (wf_92ce348c-746) stopped at T19 only because its engineers may not write the report file',
  phases: [
    { title: 'Review', detail: 'independent adversaries in parallel' },
    { title: 'Fix', detail: 'confirmed critical and major findings, then a final verify' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const PLAN = ROOT + '/.cache/design/PHASE3-PLAN.md'
const PYX = ROOT + '/.venv/Scripts/python.exe'

const TASKS = {
  T1: { from: 88, to: 101, title: 'Guardrails first: SCOPE-STREAM rule, two import contracts, Phase 3 package/grant plumbing' },
  T2: { from: 102, to: 112, title: 'L0 stream seam: value types, ports, control-frame encoder and rate limiter, fake transport, shared contract suite' },
  T3: { from: 113, to: 124, title: 'WebSocket transport (websockets 17.2) with allow-list, loopback server, tripwire updates' },
  T4: { from: 125, to: 141, title: 'L0 local order book: the Futures synchronisation state machine, views, property tests' },
  T5: { from: 142, to: 152, title: 'L0 contract family, market models and ports' },
  T6: { from: 153, to: 162, title: 'L0 candles and the history planner' },
  T7: { from: 163, to: 172, title: 'Binance stream names, route table and decoders (pure)' },
  T8: { from: 173, to: 183, title: 'Binance REST market reads: endpoints, weights, parsers, client, shared budget, listing' },
  T9: { from: 184, to: 212, title: 'L0 data-quality model: states, policy, evaluators, latency tracker, aggregation, hysteresis, data.* keys' },
  T10: { from: 213, to: 227, title: 'Hub I: settings, state store, universe tracker, bounded feeds, lag and loop monitors' },
  T11: { from: 228, to: 242, title: 'Hub II: subscription plans and the connection supervisor' },
  T12: { from: 243, to: 259, title: 'Hub III: book synchroniser, snapshot scheduler, resync policy, top cross-check' },
  T13: { from: 260, to: 272, title: 'Hub IV: MarketSession, reconcile, clock offset, verdict publisher, public API' },
  T14: { from: 273, to: 283, title: 'Candle keeping and history bootstrap' },
  T15: { from: 284, to: 291, title: 'sys.marketcheck: facts, checks, report' },
  T16: { from: 292, to: 327, title: 'ctl composition root and the first user-run commands: market universe and market check' },
  T17: { from: 328, to: 338, title: 'ctl market watch, market book, market candles, market bootstrap' },
  T18: { from: 339, to: 345, title: 'Recorded-diff replay and fault-injection acceptance suite' },
  T19: { from: 346, to: 351, title: 'Configuration and document audit and the short Phase 3 report' },
}
const CHUNKS = { A: ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'], B: ['T8', 'T9', 'T10', 'T11', 'T12', 'T13', 'T14'], C: ['T15', 'T16', 'T17', 'T18', 'T19'] }

const chunk = 'C'

const AMEND = chunk === 'A' ? '' : `
AMENDMENT OF THE USER (2026-10-10), lines 435-441 of the plan, binding for every task that touches the hub or the ctl, and the CHUNK A HANDOFFS at lines 443-485 (facts about the tree built so far and unfixed minor findings: read them in full, they bind T8 onward): the finished product runs by itself and the user only presses GO LIVE and STOP LIVE; the market-data hub is a long-lived component with an idempotent async start/stop owned by a future application supervisor, GO LIVE and STOP LIVE never start or stop it, and the ctl market commands are thin diagnostic clients. Read lines 435-485 before your task.
`

const COMMON = `
PROJECT: autonomous multi-AI crypto trading desktop application for Windows 11, project root ${ROOT}, interpreter ${PYX} (CPython 3.14.6; run ctl as ${PYX} -m trader.admin.ctl ...). Sole product spec: ${ROOT}/docs/spec/master-prompt.md (the 20 phases are in M§84); ${ROOT}/docs/spec/RULES-PRECEDENCE.md says what is void; other documents under docs/ are non-binding reference notes. Phases 1 and 2 are built (HEAD 40994ec). The user approved PHASE 3 = market data for ALL FOUR Binance futures families (USDT/USDC perpetuals, quarterly delivery, TradFi perpetuals, COIN-M): public data only, REST and public WebSocket streams, local order books, data-quality verdicts feeding the NO_TRADE rules of M§55, and a runnable "market" command group of the ctl.
THE PLAN: ${PLAN} (433 lines, written on 2026-10-10 by a design workflow from seven investigator reports with LIVE evidence; captured public frames and scripts are under ${ROOT}/.cache/design/). It is authoritative: read lines 1-83 (summary, shape, conflicts D1-D24, rules for every engineer G1-G14) and the appendices (lines 399-433) in full, then your own part. Where the repository differs from the plan, verify the repository, follow the repository for facts about existing code and the plan for decisions, and report the deviation. Earlier tasks of this phase may already have changed the tree: build on it as it is.
STANDING LAWS: NEVER revert, stash, reset, checkout or clean anything; NO git commits (the lead commits at checkpoints). Phase 3 is READ-ONLY: no order, cancel, leverage, margin-type or other write code, no listenKey, no user-data stream, no private path, no key, nothing signed. NEVER run "exchange status", any "vault" command or anything that opens the Windows Credential Manager (some vault tests do: run only the test directories you need; the FULL suite only when your role says so). Tests use fakes and loopback only; live Binance access only where the role says so, public GET and read-only WebSocket (control frames SUBSCRIBE, UNSUBSCRIBE, LIST_SUBSCRIPTIONS only, at most 4 per second, never /private), at most 60 REST requests and 600 weight in any minute per agent, one WebSocket connection at a time of at most 90 seconds each when you use your own scripts (the project's own market commands open 2 to 4 connections by design: you may run market universe, and market check --seconds 30 --symbols BTCUSDT,BTCUSD_PERP, and market book SYMBOL --seconds 20, at most three live runs of the market commands per agent), stop on 418/429 and report. Code rules: mypy --strict and ruff clean, Decimal for money, explicit utf-8, no magic numbers, fail closed, UNKNOWN is never PASS, tests that can fail, pass with PYTHONUTF8 unset and =1, match the surrounding style. Scratch files only under .cache/. Machine load: several agents may run at the same time; never leave background processes running; a hung pytest must be killed by its PID before you finish.
${AMEND}`
const strArr = { type: 'array', items: { type: 'string' } }
const OUT = {
  type: 'object',
  properties: {
    area: { type: 'string' },
    complete: { type: 'boolean' },
    summary: { type: 'string' },
    files_changed: strArr,
    public_names: strArr,
    tests: { type: 'object', properties: { passed: { type: 'number' }, failed: { type: 'number' }, skipped: { type: 'number' }, command: { type: 'string' } } },
    mutations: strArr,
    deviations: strArr,
    not_done: strArr,
    findings: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, severity: { type: 'string' }, problem: { type: 'string' }, proposed_fix: { type: 'string' } }, required: ['id', 'severity', 'problem'] } },
  },
  required: ['area', 'complete', 'summary', 'not_done'],
}
async function run(label, phaseName, prompt) {
  let r = await agent(prompt, { label, phase: phaseName, schema: OUT })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase: phaseName, schema: OUT }) }
  return r
}
const GATE = 'Finish by running, from the project root, ruff check ., ruff format --check ., mypy --strict (src tests scripts tools), lint-imports with --cache-dir .cache/import-linter-<your label> (never without it), scripts/lock.py verify, and the FULL pytest suite with PYTHONUTF8 unset and again with PYTHONUTF8=1 (it takes about 4 minutes; the 52 windows_credman tests are part of the suite and use a random namespace: leave them in). The tree MUST be green before you return. Fix failures at the root, never by weakening a test or a tripwire. Return honest counts, one line per mutation (the edit and the failing test id), and set complete=true ONLY if every item of your task is done and the gate is green; otherwise complete=false and not_done says exactly what is left (a continuation engineer will take it from there).'

function taskPrompt(id, extra) {
  const t = TASKS[id]
  return COMMON + `
ROLE: Engineer for task ${id}: ${t.title}. Your task text is lines ${t.from}-${t.to} of ${PLAN}; read it completely, and every line of the plan it points to, and the source files it names, before you write code. Follow the engineer rules G1-G14 of the plan. Report in the G14 format.${extra || ''}
${GATE}`
}

const touched = 'Tasks T1-T19 are all built, green (15602 tests) and committed locally as 8ee887c (Phase 3 is the diff 7868234..8ee887c: use git diff 7868234 HEAD and git show --stat HEAD). An earlier run of this hardening round was cut off when the session of the lead ended; no auditor had finished, nothing was changed. T15 sys.marketcheck, T16 ctl market universe/check, T17 ctl market watch/book/candles/bootstrap, T18 tests/integration/marketdata replay and fault injection, T19 configuration audit; the report docs/evidence/phase-3/report.md was written by the lead. The lead ran two keyless live commands on 2026-10-11 14:18 UTC from the user PC: market universe (exit 0; 954 listed, 819 TRADING: USDT/USDC perpetual 568, quarterly 4, TradFi 217, COIN-M 30) and market check --seconds 30 --symbols BTCUSDT,BTCUSD_PERP (exit 0; four feeds LIVE, 263 msg/s on fstream public, books synced, 0 pu breaks, 475 top comparisons matched, lag p95 585 ms, one WARN: REST round trip dapi 1637 ms against fapi 346 ms).'
const done = []
const REVIEW_RULES = `
REVIEW RULES: you do NOT change the tree. Anything that needs a modified file (mutations, planted violations) is done on a COPY under .cache/review/<your label>/work (copy src, tests, config, docs, scripts, tools, pyproject.toml; point PYTHONPATH and the pytest rootdir at the copy; the interpreter is the shared venv). Run only the test directories your area needs, never the full suite (the verifier does that), never more than two pytest workers. Report findings with severity critical, major or minor in findings, each with the evidence (file and line, the failing input, or the mutant that survived) and a proposed fix. A claim without a reproduction is not a finding.
`
const REVIEWS = {
  A: [
    ['A-scope', 'Scope and tripwire auditor for tasks T1 and T3 (and the allow-list policy of T2). PROVE THE TEETH: on the copy, plant each violation and run the architecture and boundary tests, which must fail each time: a websockets import outside ws_transport.py; a string constant with listenKey, userDataStream, /private, /ws-fapi; a function named like send_order or cancel_all; a POST/PUT/DELETE/PATCH token in the transport package; a wss literal outside the grant; trader.marketdata importing trader.adapters or trader.config; a SCOPE-STREAM grant added; an open( call; a new network module. Report every violation that is NOT caught as major. Then attack the allow-list policy and the control-frame encoder with hostile inputs: non-wss schemes, userinfo, port tricks, upper-case and unicode hosts, trailing dots, path traversal like /public/../private, query strings, redirects (the library process_redirect override), a third route, control methods other than SUBSCRIBE/UNSUBSCRIBE/LIST_SUBSCRIPTIONS, params that are not strings, more than 50 params, non-ASCII, ids reuse, the rate limiter at its boundaries; and that nothing on the receive path can send. Run tests/architecture, tests/unit/boundary, tests/unit/transport, tests/contract.'],
    ['A-book', 'Order-book adversary for task T4 (and its use of the types of T5). Write an independent, obviously correct reference book (plain dicts, no cleverness) and compare it with the real LocalOrderBook over at least 2000 randomised sequences: snapshot and events interleaved in every order, events before the snapshot, snapshot before any event, duplicates, replays, gaps of one id, pu equal to the snapshot id (the quiet-symbol branch), ids at int64 edges, quantity zero removing a level that does not exist, huge level counts, a side that empties, a crossed book created by a bad event, price strings with trailing zeros, thin snapshots shorter than the requested limit. Also replay the captured real streams under .cache/design/live-shapes and .cache/design/ws-streams through it and check that the invariants hold and that the top of book equals the captured REST depth. Check the performance claims of the plan (best prices not O(n) per event). Attempt at least 25 mutations on the copy and report survivors.'],
    ['A-transport', 'Windows and asyncio adversary for tasks T2 and T3. On loopback with the ScriptedWsServer of the repository: leaks under -W error (ResourceWarning, unclosed transports, never-awaited coroutines), cancellation at every await of connect, receive and close (cancel at each await point in turn), hostile server behaviour (frames larger than max_size, fragments that never end, a close without handshake, close codes 1008 1011 1006, a ping flood, invalid UTF-8, binary frames, oversized control frames, a server that accepts then stays silent, a slow reader/slow writer), reconnect storms, task and socket counts before and after (gc and psutil-free counting through asyncio.all_tasks and tracemalloc), behaviour with the Proactor loop and the quantised 15.6 ms timers (no test may depend on a sub-100 ms deadline), flakiness (run every transport test file five times), the DEBUG logging hazard (the websockets DEBUG log prints the request line). Check that the shared behavioural contract suite is really run against BOTH the fake and the real transport.'],
    ['A-wire', 'Wire-truth auditor for tasks T5, T6 and T7. Replay EVERY capture under .cache/design/* through the stream decoders, the L0 market models and the candle code, and list every field or behaviour that is dropped silently, mis-parsed (string versus number, int64, Decimal exactness), mapped to the wrong route, or counted wrongly; unknown event types must be counted, not ignored. Check the stream-name builder against the plan (no @250ms, no @3s, no kline_1s, lower case only, Chinese symbols kept) and the route table against Appendix D. Do ONE live public GET of exchangeInfo per host (fapi and dapi) and check that the contract-family classification gives exactly the counts of the plan (USD-M: PERPETUAL 703 listed of which 568 TRADING, TRADIFI_PERPETUAL 217, CURRENT_QUARTER 2, NEXT_QUARTER 2; COIN-M perpetual and delivery counts as in the plan) and that COIN-M inverse notional arithmetic is exact in Decimal. Check the kline weight table and the limit-499 planning arithmetic of T6 against Appendix B.'],
    ['A-mutation', 'Mutation tester for tasks T1 to T7. On copies under .cache/review/A-mutation/work apply at least 40 distinct targeted mutations to the NEW code (flip comparisons and boundaries, swap states, drop a guard, change a constant, drop a bound on a buffer, change a route or host string, invert an allow-list test, change the pu/U/u conditions, change a rate-limit boundary) and run the tests of the area against each mutant. Report survivors with file, line and the stronger assertion that would kill them; survivors that protect a verdict, a bound, a sequence rule or a tripwire are major.'],
  ],
  B: [
    ['B-rest', 'REST and budget auditor for task T8. Recompute every weight of Appendix B against the code; run the client against the loopback fake exchange with 429, 418, a Retry-After, a ban and a 5xx and check that nothing is retried inside a call, that the shared budget (fapi plus dapi, also with BinanceAdapter) is charged exactly once per request including failed ones, that bookTicker and ticker/price weights are charged from the documented table because the used-weight header is unreliable there, that no code path can call historicalTrades, that every bulk read is filtered through the listing status TRADING and counted, that dapi shape differences (arrays versus objects, pair, ps, contractStatus, contractSize) are handled, and that body caps are enforced. Make at most 40 live public requests to compare parser output with real responses for exchangeInfo (both hosts), bookTicker, premiumIndex, klines limit 499, depth, tradingSchedule.'],
    ['B-quality', 'Data-quality adversary for task T9. Boundary-flip every threshold of the policy (value, value plus or minus one, value as float noise); try to obtain PASS from UNKNOWN or from missing inputs; try to make QUIET without a REST proof; try flapping (alternate inputs around each threshold and count verdict changes against the hysteresis); check that exits and reason ids are stable; check the aggregation to the four M§55 NO_TRADE codes (D16: no new codes); check the latency tracker with an unusable clock estimate (UNKNOWN, never PASS and never ABNORMAL_LATENCY), the excess-over-minimum test, session annotation (SESSION_CLOSED) never turning STALE into QUIET, expired and ghost rows, the five Chinese-named symbols, that no float carries money, and that the registry defaults equal the policy defaults. Replay the recorded diffs of .cache/design through the evaluators and count verdict changes per symbol (no-flap). At least 30 mutations on a copy.'],
    ['B-hub', 'Concurrency adversary for tasks T10 to T14. With the ScriptedWsServer and ManualClock: cancellation of the session at every await; queue overflow (counters, drop policy never silent); the supervisor under reconnect storms, backoff and the per-hour caps, make-before-break rotation, the resume guard; the subscription canaries and first-frame deadlines (a silent acknowledged stream must be detected); the snapshot scheduler (two in flight, shared budget), resync caps and cool-off, generations after rotation (late frames of an old generation must not touch a new book), the clock-offset refresher, shutdown ordering, task leaks (asyncio.all_tasks after close), memory bounds under a stalled consumer. Then ONE LIVE run of at most 90 seconds of the real hub on BTCUSDT, XAUUSDT and BTCUSD_PERP through the code (not a scratch client) and report health, rates, latency, verdict changes and every WARN. At least 25 mutations on a copy.'],
    ['B-mutation', 'Mutation tester for tasks T8 to T14. On copies under .cache/review/B-mutation/work apply at least 50 distinct targeted mutations to the NEW code (weights, tiers, filters, status filters, thresholds, hysteresis counters, state transitions, caps per hour, grace periods, generation checks, queue bounds, reconcile grace D12, kline page arithmetic, history planner windows) and run the tests of the area against each. Report survivors with file, line and the stronger assertion; survivors that protect a verdict, a bound, a budget or a sequence rule are major.'],
  ],
  C: [
    ['H1', 'Hardening auditor H1 of section 5 of the plan (wire-truth auditor): read lines 352-363 and perform it exactly, on the finished phase.'],
    ['H2', 'Hardening auditor H2 of section 5 of the plan (order-book adversary): read lines 352-363 and perform it exactly, on the finished phase.'],
    ['H3', 'Hardening auditor H3 of section 5 of the plan (Windows, asyncio and transport adversary): read lines 352-363 and perform it exactly, on the finished phase.'],
    ['H4', 'Hardening auditor H4 of section 5 of the plan (data-quality adversary): read lines 352-363 and perform it exactly, on the finished phase.'],
    ['H5', 'Hardening auditor H5 of section 5 of the plan (scope and security auditor, tripwire teeth): read lines 352-363 and perform it exactly, on the finished phase; planted violations only on a COPY.'],
    ['H6', 'Hardening auditor H6 of section 5 of the plan (budget and REST auditor): read lines 352-363 and perform it exactly, on the finished phase.'],
    ['H7', 'Hardening auditor H7 of section 5 of the plan (spec and user-experience auditor): read lines 352-363 and perform it exactly, on the finished phase. You may run the user commands of section 6 of the plan live, one at a time, within the standing limits (market watch with --seconds 60 at most).'],
  ],
}

phase('Review')
const reviews = await parallel(REVIEWS[chunk].map(([label, brief]) => () => run(label, 'Review', COMMON + REVIEW_RULES + `
ROLE: ${brief}
The engineers of this chunk reported: ${touched}
Plan: ${PLAN}.`)))

phase('Fix')
const findings = []
for (const c of reviews) {
  if (c && c.findings) for (const f of c.findings) findings.push({ from: c.area, ...f })
}
const blocking = findings.filter(f => f.severity === 'critical' || f.severity === 'major')
log('findings total ' + findings.length + ', critical or major ' + blocking.length)
let fix = null
if (blocking.length > 0) {
  fix = await run('fix', 'Fix', COMMON + `
ROLE: Engineer. Fix at the root every finding below (each came from an independent adversarial reviewer): for a surviving mutant add the stronger assertion; for a real defect fix the code and add a regression test; for a planted violation that was not caught, strengthen the tripwire. If you judge a finding wrong, say why in deviations and change nothing for it. Do not widen scope. Findings: ${JSON.stringify(blocking)}.
${GATE}`)
}
const last = await run('final-verify', 'Fix', COMMON + `
ROLE: Final verifier. Do NOT change product code, tests, config or docs. Run ruff check ., ruff format --check ., mypy --strict (src tests scripts tools), lint-imports with --cache-dir .cache/import-linter-final, scripts/lock.py verify, and the FULL pytest suite with PYTHONUTF8 unset and again with PYTHONUTF8=1; report exact counts and every failure (a failure that does not reproduce on a second run must be reported as flaky with the evidence). Scan git status and git diff HEAD for anything outside the plan (write-capable exchange code, secrets, stray files in the project root, caches that are not git-ignored). ${chunk === 'C' ? 'Then run the keyless live commands "market universe" and "market check --seconds 30 --symbols BTCUSDT,BTCUSD_PERP" once each and quote their output verbatim with the exit codes. ' : ''}The minor findings that were NOT fixed: ${JSON.stringify(findings.filter(f => !(f.severity === 'critical' || f.severity === 'major')))}`)
return { chunk, build: done, review: reviews, fix, final: last, findings }
