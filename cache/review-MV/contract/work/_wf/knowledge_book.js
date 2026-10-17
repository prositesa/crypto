export const meta = {
  name: 'knowledge-book',
  description: 'Knowledge library: read a document the user gave (one or several PDF parts) in full, extract every method, signal, rule and lesson, formalise the signals into exact code-evaluable rules for Binance futures candles, judge applicability and evidence, and write knowledge cards with page citations plus a batch report. Read-only for product code. args: {batch, title, about, focus, parts:[{label, file, note}]}',
  whenToUse: 'Each time the user sends a book or paper for the bot to learn (2026-10-15 onward)',
  phases: [
    { title: 'Read', detail: 'one reader per part, every page' },
    { title: 'Formalise', detail: 'exact testable rules' },
    { title: 'Judge', detail: 'applicability judge and evidence skeptic' },
    { title: 'Write', detail: 'batch report and knowledge cards' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const A = args || {}
const BATCH = String(A.batch)
const COMMON = `
PROJECT ROOT ${ROOT}. READ-ONLY for product code: edit nothing under src, tests, config, docs, scripts, deploy or pyproject; you may write only under ${ROOT}/.cache/knowledge/; no git command that changes anything; no downloads; no SSH. Read PDFs with the Read tool and its pages parameter (at most 20 pages per call; read EVERY page, including chart figures and captions).
THE DOCUMENT (knowledge batch ${BATCH}): ${A.title}. ${A.about}
COPYRIGHT: a third-party work for the user's private use. Never copy passages: summarise in your own words, quote at most one short phrase per item, always cite the page (use the document's own page numbers when printed, otherwise the part file and PDF page).
OUR BOT (judge against it): an autonomous multi-AI trading program for BINANCE FUTURES ONLY (USDⓈ-M perpetual, TradFi perpetual, quarterly delivery, COIN-M), every tradable pair, candles and trades from Binance streams (volume is Binance's own; crypto volume is spread over many venues; the market trades 24/7, so daily "gaps" and sessions differ from stocks); runs on the home router (about 0.29 s round trip); AI brains discuss and write CONDITIONAL PLANS with code-evaluable triggers; a deterministic fast layer executes; a Risk Engine with user-owned hard limits has the final veto; Strategy Lab with leakage, walk-forward, out-of-sample, crash-replay and paper tests; no martingale; NO_TRADE on bad data; the bot never manipulates markets (ideas about manipulation are used only to detect and avoid traps). Stay consistent with ${ROOT}/.cache/techniques/TRIAGE.md and any existing ${ROOT}/.cache/knowledge/BATCH-*.md.
FOCUS FOR THIS DOCUMENT: ${A.focus}
`
const strArr = { type: 'array', items: { type: 'string' } }
const READ = {
  type: 'object',
  properties: {
    part: { type: 'string' }, pages_read: { type: 'string' },
    items: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, kind: { type: 'string', description: 'pattern-reversal | pattern-continuation | signal | indicator | principle | trading-rule | risk-lesson | psychology | claim | method-lesson' },
      title: { type: 'string' }, summary: { type: 'string' },
      exact_conditions: { type: 'string', description: 'the conditions exactly as the document states them: candle bodies, shadows, sizes, positions, volume, trend context, confirmation' },
      evidence: { type: 'string' }, pages: { type: 'string' },
    }, required: ['id', 'kind', 'title', 'summary', 'pages'] } },
  },
  required: ['part', 'pages_read', 'items'],
}
const FORM = {
  type: 'object',
  properties: { rules: { type: 'array', items: { type: 'object', properties: {
    id: { type: 'string' }, name: { type: 'string' }, side: { type: 'string' },
    definition: { type: 'string', description: 'exact formula on OHLCV candles with named parameters, proposed defaults and search ranges; trend-context definition; confirmation window; no look-ahead' },
    timeframes: { type: 'string' }, invalidation: { type: 'string' }, test_plan: { type: 'string' }, source_items: strArr, pages: { type: 'string' },
  }, required: ['id', 'name', 'definition', 'test_plan', 'pages'] } }, notes: strArr },
  required: ['rules'],
}
const JUDGE = {
  type: 'object',
  properties: { verdicts: { type: 'array', items: { type: 'object', properties: {
    id: { type: 'string' }, verdict: { type: 'string', description: 'ADOPT | ALREADY PLANNED | STRATEGY-LAB CANDIDATE | KNOWLEDGE ONLY | REJECT' },
    where: { type: 'string' }, how_to_use: { type: 'string' }, reason: { type: 'string' }, warning: { type: 'string' },
  }, required: ['id', 'verdict', 'reason'] } }, notes: strArr },
  required: ['verdicts'],
}
const OUT = { type: 'object', properties: { report_path: { type: 'string' }, cards_path: { type: 'string' }, summary: { type: 'string' }, counts: { type: 'string' } }, required: ['report_path', 'cards_path', 'summary'] }

async function run(label, phase, prompt, schema) {
  let r = await agent(prompt, { label, phase, schema })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase, schema }) }
  return r
}

phase('Read')
const parts = A.parts || []
const reads = (await parallel(parts.map(p => () => run('read-' + p.label, 'Read', COMMON + `
ROLE: Reader of ${p.file} (${p.note}). Read EVERY page in batches of at most 20. Extract every method, pattern, signal, indicator, principle, trading rule, risk or money-management lesson, psychology point and performance claim, with the exact conditions as stated, the evidence the document gives, and the page. Miss nothing a trading bot could learn from.`, READ)))).filter(Boolean)
log('parts read: ' + reads.length + ' of ' + parts.length)

phase('Formalise')
const form = await run('formaliser', 'Formalise', COMMON + `
ROLE: Quant formaliser. Merge the readers' items (deduplicate repeats and pages that appear in two part files) and turn every pattern, signal and chart principle into an EXACT, code-evaluable rule on OHLCV candles (named parameters with proposed defaults and search ranges, trend context, confirmation window, invalidation, no look-ahead), usable as a feature for the brains and as a Strategy Lab test on Binance futures data (timeframes, the cost model: taker fee as configured plus slippage and funding). Note where the document is too vague and how you resolved it. Items: ` + JSON.stringify(reads), FORM)

phase('Judge')
const both = await parallel([
  () => run('judge', 'Judge', COMMON + `
ROLE: Applicability judge. For EVERY reader item and formal rule give a verdict (ADOPT into a named phase or component, ALREADY PLANNED, STRATEGY-LAB CANDIDATE with its exact rule, KNOWLEDGE ONLY for the brains' discussions, or REJECT) and how to use it. Items: ` + JSON.stringify(reads) + ` Rules: ` + JSON.stringify(form), JUDGE),
  () => run('skeptic', 'Judge', COMMON + `
ROLE: Evidence skeptic. Judge the evidence behind the document's methods and claims (anecdotes and hand-picked charts versus systematic tests; the markets and years it used versus 24/7 crypto futures; look-ahead in confirmation; survivorship; costs) and what published rigorous tests of these methods found (search and cite them, or mark UNVERIFIED). Say which items the bot must not trust as stated and what each test must correct. Items: ` + JSON.stringify(reads) + ` Rules: ` + JSON.stringify(form), JUDGE),
])

phase('Write')
const out = await run('writer', 'Write', COMMON + `
ROLE: Writer. Write (1) ${ROOT}/.cache/knowledge/BATCH-${BATCH}.md: a short honest summary in English and a short Arabic summary for the user; what the document is and its evidence quality; a table of every item and formal rule with verdict, where it fits, how to use it and the skeptic's warning; the exact rule set for the Strategy Lab; the features the brains get; what must not be trusted. (2) ${ROOT}/.cache/knowledge/cards-batch-${BATCH}.json: knowledge cards ({"id","source":{"document","pages"},"kind","title","summary_en" (own words, at most 80 words),"use":"feature|risk|execution|lab-candidate|knowledge","verdict","evidence_quality":"strong|moderate|weak","warnings":[...],"test_rule":"..." for lab candidates}); valid JSON. Return the paths, a summary and counts per verdict. Reads: ` + JSON.stringify(reads) + ` Rules: ` + JSON.stringify(form) + ` Judge: ` + JSON.stringify(both[0]) + ` Skeptic: ` + JSON.stringify(both[1]), OUT)
return { parts: reads.map(r => ({ part: r.part, pages_read: r.pages_read, items: r.items.length })), rules: form ? form.rules.length : 0, out }
