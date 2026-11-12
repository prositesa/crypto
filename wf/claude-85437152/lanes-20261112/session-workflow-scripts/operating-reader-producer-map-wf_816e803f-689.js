export const meta = {
  name: 'operating-reader-producer-map',
  description: 'Map the native OperatingReader (operating/global_quality) producer and caller gap for the risk global gates',
  phases: [
    { title: 'Read', detail: 'ABI+spec reader and fact-sources reader, read-only' },
    { title: 'Synthesize', detail: 'exact existing ABI/owner or a specific new source lease, plus a skeptic check' },
  ],
}

const RULES = `
STRICT RULES: read-only. Work ONLY from the canonical repo C:/Users/NSDAA/CRYPTO with git object reads; never inside
.claude/worktrees/* (one is frozen under a running gate). Read with:
GIT_OPTIONAL_LOCKS=0 git -C C:/Users/NSDAA/CRYPTO show 2ea3da335:<path>  and
GIT_OPTIONAL_LOCKS=0 git -C C:/Users/NSDAA/CRYPTO grep -n <pattern> 2ea3da335 -- <paths>.
Docs: git show origin/main:docs/spec/master-prompt.md, docs/spec/readme-answers.md, docs/spec/RULES-PRECEDENCE.md,
docs/HANDOFF.md. gh (read-only) is "/c/Program Files/GitHub CLI/gh.exe", repo prositesa/crypto. No Docker, ssh, router,
linux_gate.py, sync_state.py, edits, commits or pushes; never open credential/.env files or .claude/settings.local.json.
Context from the coordinator (Root): RiskCollector._read calls OperatingReader.operating()/global_quality()
(src/trader/risk/inputs.py ~1040), but RuntimeInputs' default _UnobservedOperating returns UNKNOWN; the only producer,
HubRiskInputs in src/trader/admin/ctl/risk_wiring.py ~182, is a diagnostic that hardcodes db/audit True and cannot
qualify a native ENTRY. The product's global system gates require TRUTHFUL AI / db / audit / malformed facts.
BrainRuntime.available (~line 1297 somewhere) is process health only; forecast routes, authenticated status, account and
charter are separate, so a healthy process must NOT be equated with an approved AI. No fake True, no default guard
exemption, no new user decision, no paid call. Be concrete: paths, symbols, short quotes, shas. Say UNKNOWN when unsure.
`
const READ = {
  type: 'object',
  properties: {
    findings: { type: 'string' },
    abi: { type: 'string' },
    fact_sources: { type: 'array', items: { type: 'string' } },
    production_composition_points: { type: 'array', items: { type: 'string' } },
    open_branches_touching: { type: 'array', items: { type: 'string' } },
  },
  required: ['findings', 'abi', 'fact_sources', 'production_composition_points', 'open_branches_touching'],
}

phase('Read')
const [abi, facts] = await parallel([
  () => agent(`${RULES}
Reader A, ABI + SPEC: define exactly what OperatingFacts, VenueOperatingFacts and GlobalQuality contain (fields, types,
UNKNOWN semantics), who consumes them (RiskCollector._read and every other consumer), what the default
_UnobservedOperating/RuntimeInputs returns, what HubRiskInputs hardcodes, and what the specification requires for each
field (search master-prompt and plans for the global system gates: AI health, db health, audit health, malformed input,
etc.). Report the exact ABI the producer must satisfy and any freshness/authentication rule.`,
    { label: 'read:abi-spec', phase: 'Read', schema: READ }),
  () => agent(`${RULES}
Reader B, FACT SOURCES + COMPOSITION: for each fact the ABI needs (AI/brain availability and approval, db health, audit
health/chain verification, malformed-input counters, any venue operating facts), find the existing TRUTHFUL source in
the code at 2ea3da335 (class/method, who updates it) or state that none exists. Then find where the production service
is composed (src/trader/sys/service/app.py, run_service, production_ports, ServicePorts, RuntimeInputs construction) and
whether any production path passes a real OperatingReader. Also list open PRs/branches that change these files
(gh pr list --state open --json number,headRefName, then gh pr view N --json files for the relevant ones) and any HANDOFF
lease on them.`,
    { label: 'read:fact-sources', phase: 'Read', schema: READ }),
])

phase('Synthesize')
const SYN = {
  type: 'object',
  properties: {
    existing_abi_and_owner: { type: 'string' },
    truthful_sources_per_fact: { type: 'array', items: { type: 'string' } },
    missing_sources: { type: 'array', items: { type: 'string' } },
    smallest_producer_design: { type: 'string' },
    production_caller: { type: 'string' },
    proposed_new_source_lease: { type: 'array', items: { type: 'string' } },
    conflicts_with_open_work: { type: 'array', items: { type: 'string' } },
    causal_tests_and_native_selectors: { type: 'string' },
    skeptic_notes: { type: 'string' },
  },
  required: ['existing_abi_and_owner', 'truthful_sources_per_fact', 'missing_sources', 'smallest_producer_design',
    'production_caller', 'proposed_new_source_lease', 'conflicts_with_open_work', 'causal_tests_and_native_selectors',
    'skeptic_notes'],
}
const syn = await agent(`${RULES}
Synthesize the two reports into the answer Root asked for: the exact existing ABI and its owner, the truthful source for
each operating fact (or that none exists), the smallest producer that reports only truthful facts (UNKNOWN where no
truthful source exists, never fake True), the production caller that should construct and pass it, and a SPECIFIC new
source lease (new files preferred; list any existing file that must change and who else touches it). Then act as your
own skeptic: verify each "exists"/"missing" claim with git grep at 2ea3da335 and note anything doubtful.
ABI/SPEC: ${JSON.stringify(abi)}
FACT SOURCES: ${JSON.stringify(facts)}`, { label: 'synthesize', phase: 'Synthesize', schema: SYN })
return { abi, facts, syn }
