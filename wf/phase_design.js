export const meta = {
  name: 'phase-design',
  description: 'Read-only design of a group of master-prompt phases: parallel investigators (args.researchers), then one planner who writes .cache/<args.key>/PLAN.md with ordered tasks, a hardening round and open questions with recommended defaults. No product code is written',
  whenToUse: 'The user asked on 2026-10-15 what can run in parallel to save time; designs of later phases are read-only and do not touch the tree',
  phases: [
    { title: 'Research', detail: 'read-only investigators in parallel' },
    { title: 'Plan', detail: 'one planner writes the plan file' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
if (!args || !args.key || !args.title || !args.scope || !Array.isArray(args.researchers)) throw new Error('args needs key, title, scope, researchers[], prefix')
const OUTDIR = ROOT + '/.cache/' + args.key
const PREFIX = args.prefix || 'T'

const COMMON = `
PROJECT ROOT ${ROOT} (git; HEAD 6ef8fe1 holds Phases 1-3 hardened, the router image 0.1.2 and the Linux port chunk A). AT THE SAME TIME other engineers build Phase 4 (risk engine) uncommitted in this tree and the brain stage A in the worktree C:/Users/NSDAA/CRYPTO-brain: do not touch either. THIS RUN WRITES NO PRODUCT CODE: edit nothing under src, tests, config, docs, scripts, tools, deploy or pyproject; scratch only under ${OUTDIR}/<your label>/; no git command that changes anything; no downloads of files or packages; web reading of official documentation is allowed (WebSearch, WebFetch); public Binance GET requests are allowed within at most 30 requests and 300 weight per minute (another research job shares the IP), no key, no signed request; no SSH and no access to the user's router.
THE PRODUCT: an autonomous multi-AI crypto trading program. Sole product spec docs/spec/master-prompt.md (M-sections; the 20 phases are in M§84: 1 skeleton, 2 exchange, 3 market data, 4 risk engine, 5 orders and reconciliation, 6-8 providers, 9 multi-AI routing and ensemble, 10 AI opportunity detection, 11 position management, 12 backtesting, 13 paper trading, 14 learning engine, 15 Strategy Lab, 16 Champion/Challenger, 17 dashboard, 18 security hardening, 19 crash recovery, 20 installer, now the router deployment). docs/spec/RULES-PRECEDENCE.md lists what is void and the user's amendments; docs/spec/readme-answers.md records EVERY decision (read all rows dated 2026-10-15: every pair (823) is tradable with per-pair liquidity hard limits, pumps happen in fractions of a second, two speeds (the brains write conditional plans, a deterministic code layer executes), the brains talk to each other, a brain that is down must not cost the opportunity, non-stop 24/7 with many trades net of Binance costs, daily 10,000 USD benchmark for display only, self-adjustment is the most important point, the knowledge library, record the market tape, external tools and Strategy Lab candidates SL-C1..SL-C6, the portal shows only his real Binance account) AND every row dated 2026-10-16, which supersede older rows where they differ: the bot trades Binance (USD-M and COIN-M), Bybit and OKX futures together from one GO LIVE press (.cache/mv-design/PLAN.md), live from day one, nothing trades without the brains, his ceilings with working limits that climb by proof, full freedom for the bot inside the safe box, the self-improvement pipeline and the SAFE BOX).
EXISTING DESIGNS (also .cache/mv-design, p10-design, p12-design, p17-design; authoritative for their phases; read the parts that touch yours, including every AMENDMENT at their end): .cache/p4-design/PLAN.md (risk engine, interfaces RiskGate, intents, reason codes, liquidity limits), .cache/p5-design/PLAN.md (orders, reconciliation, VenueCore, SimExchange, PaperVenue E15, protective orders, execution tools, hand-offs), .cache/brain-design/PLAN.md (brains, evidence pack, conditional plans, trigger engine hand-off in AMENDMENT 1, knowledge library in AMENDMENT 2, section 10 hand-offs), .cache/learning-design/PLAN.md (LE0-LE13: LE8 Phase 10-11 hooks, LE9 shadow engine Phase 13, LE12 lab bridge with DSR, PBO, CPCV), .cache/linux-design/PLAN.md (router deployment, early portal), .cache/techniques/TRIAGE.md (161 techniques triaged), .cache/knowledge/BATCH-*.md and cards-batch-*.json (knowledge cards from his books; STRATEGY-LAB CANDIDATE cards carry exact test rules), .cache/research/hour_close_momentum.py and its outputs (the first Strategy Lab test, of his idea SL-C1).
MEASURED FACTS (2026-10-15): router CCR2116 (ARM64 Cortex-A72, 16 cores, 16 GiB, RouterOS container, Debian 13, kernel 5.6.3); router to fapi about 288 ms per request round trip on a kept-alive connection (CloudFront edge 105 ms), clock offset to Binance about 75 ms, NVMe fsync p99 0.56 ms; Binance round-trip cost about 12 bps on BTC and about 35 bps on the median perpetual (fees plus spread), so tiny intraday moves do not survive costs; a temporary tape recorder on the router stores !forceOrder@arr (USD-M and COIN-M) as JSONL per day and openInterestHist, takerlongshortRatio and basis at 5m for every USD-M perpetual (about 30 days backfilled) under /data/tape.
HONESTY: every fact has its evidence (DOC with section or URL, REPO with path:line, LIVE with the measurement, or UNVERIFIED with the reason); concrete names, formulas and numbers; say plainly what cannot work from a home router.
THIS DESIGN: ${args.title}. SCOPE: ${args.scope}
`
const strArr = { type: 'array', items: { type: 'string' } }
const OUT = {
  type: 'object',
  properties: { area: { type: 'string' }, report: { type: 'string' }, key_facts: strArr, proposals: strArr, risks: strArr, open_questions: strArr },
  required: ['area', 'report'],
}
async function run(label, phaseName, prompt) {
  let r = await agent(prompt, { label, phase: phaseName, schema: OUT })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase: phaseName, schema: OUT }) }
  return r
}

phase('Research')
const rs = await parallel(args.researchers.map(r => () => run(r.label, 'Research', COMMON + `
ROLE: ${r.brief}`)))
const ok = rs.filter(Boolean)
log('research reports: ' + ok.length + ' of ' + args.researchers.length)

phase('Plan')
const plan = await run('planner', 'Plan', COMMON + `
ROLE: Planner. Merge the investigators' reports below into ONE implementation plan and WRITE it to ${OUTDIR}/PLAN.md (the only file you write outside your scratch). Structure, in this order:
1. "ملخص للمستخدم" in plain Arabic (about 25 lines, no code names): what these phases give him, what runs where, what is honest about speed and profit, and the questions with the recommended defaults.
2. What you checked yourself (with evidence).
3. Conflicts between reports and with the existing designs, each resolved explicitly (existing designs win unless the user's later decisions say otherwise; say which).
4. Architecture summary: packages and files, L0 pure types versus application layer, interfaces consumed from Phases 3, 4, 5, the brain and learning plans, and interfaces handed to later phases.
5. Standing laws for every task, and THE GATE: C:/Python314/python.exe -I scripts/linux_gate.py gate --label ${PREFIX}<n> (ledger-exact while scripts/linux_ledger.json exists; arm64 leg where CPU or timing matters), mutation discipline, no downloads, read-only towards the exchange unless the phase needs order flow through the Phase 5 order manager.
6. Tasks ${PREFIX}0..${PREFIX}n in dependency order for engineer agents that work ONE AFTER ANOTHER on the same tree, each leaving the gate green: goal, files, public names, behaviour, configuration keys (hard limits user-owned, AI reach NEVER), tests and mutations, acceptance, Must NOT. Say for each task which earlier phase it needs (for example after P5 E10) so the lead can slot it.
7. A hardening round (independent adversaries) after the last task.
8. Runtime and resource cost on the router (CPU, memory, disk, Binance request weight).
9. Open questions for the user, each with the recommended default (under his standing instruction the defaults are taken unless he says otherwise).
10. UNVERIFIED items and the step that settles each.
Return area="plan", report = a 15-line English summary of the plan with its task list, open_questions = the questions with their defaults.
Reports: ` + JSON.stringify(ok))
return { research: ok, plan }
