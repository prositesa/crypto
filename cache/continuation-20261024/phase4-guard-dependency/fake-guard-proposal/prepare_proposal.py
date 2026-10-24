"""Cache-only FakeGuard design receipt: read AST/data, never import project code."""
import ast
import hashlib
import json
from fractions import Fraction
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path.read_bytes())}


def save(name, value):
    with (OUT/name).open('xb') as stream:
        stream.write((json.dumps(value,indent=2,sort_keys=True,ensure_ascii=True)+'\n').encode('ascii'))


def node(path, name):
    text = (WT/path).read_text(encoding='utf-8')
    def visit(body, prefix=''):
        for item in body:
            if isinstance(item,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                qualified = prefix+item.name
                yield qualified, item
                yield from visit(item.body,qualified+'.')
    item, = [item for qualified,item in visit(ast.parse(text).body) if qualified == name]
    return {'path':path,'file_sha256':sha((WT/path).read_bytes()),'name':name,
            'line':item.lineno,'end_line':item.end_lineno,
            'ast_sha256':sha(ast.dump(item,include_attributes=False).encode()),
            'source':ast.get_source_segment(text,item)}


paths = [
    'tests/invariants/__init__.py','tests/invariants/pytest.ini',
    'tests/safebox/guard_support.py','tests/safebox/samples.py',
    'tests/safebox/frozen/test_guard_properties.py','tests/safebox/frozen/test_boundary.py',
    'tests/safebox/test_guard_rules.py','src/trader_safebox/guard/rules.py',
    'src/trader_safebox/guard/accounting.py','src/trader_safebox/guard/steps.py',
    'src/trader_safebox/wire.py','src/trader_safebox/data/ceilings.default.json',
    'src/trader_safebox/data/ladders.json','src/trader_safebox/data/MANIFEST.toml',
    'tests/unit/risk/fakes.py','tests/unit/risk/family_support.py',
    'tests/unit/risk/engine_support.py','tests/unit/risk/input_support.py',
    'tests/unit/risk/test_engine_boundaries.py','tests/unit/risk/test_engine_limit_properties.py',
    'tests/unit/risk/test_guard_selection.py','src/trader_domain/guard_wire.py',
    'src/trader_domain/risk_ceilings.py','src/trader_domain/risk_verdict.py',
    'src/trader_domain/risk_evaluate.py','src/trader_domain/risk_verify.py',
]
pins = {path:sha((WT/path).read_bytes()) for path in paths}
existing = sorted(path.relative_to(WT).as_posix() for path in (WT/'tests/invariants').rglob('*') if path.is_file() and '__pycache__' not in path.parts)
assert existing == ['tests/invariants/__init__.py','tests/invariants/pytest.ini'], existing
evidence_nodes = [
    ('tests/unit/risk/fakes.py','StaticGuard'),
    ('tests/unit/risk/engine_support.py','on_book'),
    ('tests/unit/risk/family_support.py','family_case'),
    ('tests/unit/risk/family_support.py','family_spec'),
    ('tests/unit/risk/family_support.py','flat_table'),
    ('tests/unit/risk/test_engine_boundaries.py','test_zero_measured_impact_does_not_divide_by_zero_or_restrict_the_order'),
    ('tests/unit/risk/test_engine_limit_properties.py','_assert_inside_the_guard_fence'),
    ('tests/unit/risk/test_engine_limit_properties.py','test_p9_every_approval_lies_inside_the_guard_fence'),
    ('tests/safebox/test_guard_rules.py','test_w_exactly_at_r_e_v_passes_and_one_step_more_is_refused'),
    ('tests/safebox/test_guard_rules.py','test_g5_manual_book_needs_its_session_and_its_hourly_cap'),
    ('tests/safebox/guard_support.py','venue'),('tests/safebox/guard_support.py','view'),
    ('tests/safebox/guard_support.py','cited_from'),('tests/safebox/guard_support.py','run'),
    ('src/trader_safebox/guard/rules.py','GuardRequest'),
    ('src/trader_safebox/guard/rules.py','CitedFacts'),
    ('src/trader_safebox/guard/rules.py','ManualSession'),
    ('src/trader_safebox/guard/rules.py','_g6_per_trade'),
    ('src/trader_safebox/guard/rules.py','_g7_line'),
    ('src/trader_safebox/guard/rules.py','_envelope_mismatch'),
    ('src/trader_safebox/guard/rules.py','_envelope_stale'),
    ('src/trader_safebox/guard/rules.py','check'),
    ('src/trader_domain/risk_verdict.py','ApprovalProvenance'),
    ('src/trader_domain/risk_verdict.py','ApprovedOrderIntent'),
]
nodes = [node(*item) for item in evidence_nodes]
plans = []
for rel,ranges in [('.cache/p4-design/PLAN.md',[(1630,1654),(1744,1751),(1772,1780)]),
                   ('.cache/si-design/PLAN.md',[(1938,1945),(970,981)])]:
    path = ROOT/rel
    lines = path.read_text(encoding='utf-8').splitlines()
    plans.append({**pin(path),'excerpts':[{'first':start,'last':end,'lines':lines[start-1:end]} for start,end in ranges]})

baseline = {
    'book':'LIVE fixture only, no signed/network/runtime activation',
    'construction':'on_book(family_case(family_spec("BTC", CRYPTO_PERPETUAL), price=Decimal("100"), notional=Decimal("100")), RiskBook.LIVE)',
    'reuse':'Existing typed fixture builders and ordinary tests; no transplant of a producer or frozen property AST. Native evaluate(*case) must itself return APPROVED, then approval!=None; no donated GateAnswer.',
    'raw_world':{'venue':'BINANCE','segment':'USD_M','symbol':'BTCUSDT','coin':'BTC','price':'100','declared_stop':'99','quantity_requested':'1',
        'quantity_step':'0.001','price_tick':'0.01','wallet_usd':'10000','margin_balance_usd':'10000',
        'day_start_usd':'10000','reference_usd':'10000','nav_units':'10000','hwm_nav':'1',
        'holdings':[],'pending':[],'funding_predicted':'0','funding_last':'0','fees_native_core':'0',
        'guard_fee_f_v':'0.0006','guard_slippage_allowance':'0.002','tier_maintenance':'0.005','guard_m_min':'0.005',
        'risk_step':'0.005','daily_step':'0.1','drawdown_step':'0.15','fast_step':'0.02',
        'headroom_daily_usd':'1000','headroom_drawdown_usd':'1500','headroom_total_usd':'4000','headroom_gap_usd':'4000',
        'headroom_fast_usd':'200','open_count':0,'open_count_max':10,'canary_active':False,
        'live_on':True,'halt':False,'venue_switch':'STARTED','permission':'OFF','latches':'clear'},
    'identity_and_time':[
        'Use the shared existing NOW_UTC_NS=1_791_619_201_000_000_000 for core inputs, SI1 CorrectedClock, published facts as_of_ns and CitedFacts.as_of_ns.',
        'Set the SI1 Market.mark_event_ms and actual MarkHistory tick to NOW_UTC_NS//1_000_000, exactly the core MarkSample.as_of_utc_ns projection. Never use guard_support default -100ms tick or default -1s cited time accidentally.',
        'Reuse S1 samples.ceiling_view() human class-H values and fixture identity; ordinary adapter must assert complete consumed values/constants agree with the native core mirror. Family metadata additions remain explicit, never extracted from an approval.',
        'Tier data come from the same stated flat .005 raw fixture. Its shared input bracket identity may be passed by the ordinary adapter before evaluate; assert actual table fields and guarded bound m_eff=.005 agree. Never adopt approval.bracket_sha256 as the expected tier identity.',
        'Register the citation key from hashlib.sha256(sbox_wire.encode(owned_published_facts)) and its explicit facts_seq. Ordinary adapter must assert its bytes equal the native fixture guard input bytes before calling evaluate. Never enroll whatever hash an approval claims.',
    ],
    'manual_origin':[
        'Preserve the original MANUAL origin and null authority fields; do not relabel it as the S1 default AI/PLAN authority.',
        'Use the S1-owned valid ManualSession (BINANCE,BTCUSDT,0 last-hour entries), as in the existing S1 manual test. Include that same session in the cited snapshot; do not fabricate a registered brain authority.',
    ],
    'leverage_boundary':[
        'Use a stated SI1 LeverageInForce(1,SBOX_WRITE) and ISOLATED state before the entry, then require native approval.target_leverage==1. Do not derive the guard live leverage from the approval.',
        'A flat LIVE venue may legitimately retain a known symbol leverage. If needed, set the same explicit {BTCUSDT:1} in the ordinary typed LIVE fixture GuardFacts before evaluate, and include it in the independently constructed publication. This is fixture data, not object.__setattr__, forged RiskState or fabricated approval.',
        'If the native current case fails to approve this coherent baseline, keep RED and report its actual contract; no gate/code/limit suppression or assumed approval.',
    ],
}
fields = [
    ['approval.venue','request.venue','USD_M -> Venue.BINANCE explicit mapping; never cast segment text into account venue'],
    ['approval.symbol','request.symbol','same BTCUSDT'],
    ['approval.family','request.product','same CRYPTO_PERPETUAL.value'],
    ['original raw instrument.base_asset','request.coin','BTC, not reference-symbol slicing'],
    ['approval.side','request.side','BUY -> SI1 Side.LONG; SELL -> Side.SHORT'],
    ['approval.quantity','request.size','BASE units on USD_M, multiplier1; this first adapter refuses unsupported inverse/multiplier rows instead of guessing'],
    ['approval.order_kind / entry_price','request.order_type / price','LIMIT /100; no use of a verdict estimate'],
    ['approved entry effect','request.action / reduce_only','ENTRY /False; wrapper lets SI1 classify effect independently'],
    ['approval.provenance.origin / authority_ref / authority_kind','envelope origin / authority fields','MANUAL/None/None unchanged'],
    ['approval.provenance.reference_symbol','envelope.reference_symbol','same raw field'],
    ['approval.provenance.declared_stop / worst_entry_price','envelope same fields','99/100, actual emitted sealed fields'],
    ['approval.target_leverage / target_margin_type','envelope.target_leverage / margin_type','1 /ISOLATED; compare against independently fixed SI1 state'],
    ['approval.provenance.ceiling_set_sha256','envelope.ceiling_set_sha256','must equal the owned ceiling identity'],
    ['approval.provenance.guard_snapshot_sha256 / guard_facts_seq','envelope.guard_facts_sha256 / facts_seq','lookup only independently published owned bytes/key, not an arbitrary callback or caller claim'],
    ['approval.provenance.mark_event_ms / bracket_sha256','envelope.mark_event_ms / bracket_sha256','same ids, must already match independent SI1 mark history and raw tier identity'],
]
unit = Fraction('1') + Fraction('0.0006')*(100+99) + Fraction('0.002')*99
assert unit == Fraction('1.3174')
step = Fraction('0.001')
budget = Fraction('0.005')*10000
max_steps = budget//(unit*step)
last_qty = max_steps*step
bad_qty = (max_steps+1)*step
assert last_qty*unit <= budget < bad_qty*unit
def fract(value):
    return {'numerator':value.numerator,'denominator':value.denominator}
counterfactual = {
    'type':'RAW_OUTPUT_COUNTERFACTUAL_NOT_A_REAL_MUTATED_DECIDE_RUN',
    'baseline':'First require the unmodified native P4 evaluate APPROVED output and mapped FakeGuard PASS in the same test world.',
    'change':'Clone only the mapped SI1 GuardRequest with size=37.954 (one .001 step above the independently derived outer G6 limit); retain exactly the same envelope, publication key, guard-owned world, steps, ceilings, marks, state and kernel.',
    'expected':'GuardDecision REFUSED, GuardCode.RISK_PER_TRADE, RefusalKind.CATEGORICAL; live and cited own data fail the same G6 predicate. Never accept ENVELOPE_MISMATCH, NO_BRAIN_AUTHORITY, LIVE_OFF or VIEW_STALE as the claimed financial kill.',
    'independent_fraction_oracle':{'unit_loss':fract(unit),'budget_usd':fract(budget),'last_inside_qty':fract(last_qty),'first_outside_qty':fract(bad_qty),
        'last_inside_loss':fract(last_qty*unit),'first_outside_loss':fract(bad_qty*unit)},
    'extra_boundary_control':'Submit 37.953 on the very same owned world/envelope and assert PASS; other headrooms/margin/gap/liquidity are well above this size at L=1, so the next-step refusal isolates G6.',
    'truthfulness':'This simulates a bad core omitting the guard-effective per-trade cap (min human ceiling, ladder step, canary), by changing only its emitted raw size. It does not forge/reseal ApprovedOrderIntent, mutate RiskState, remove the native verifier or claim an actual skipped native function executed.',
    'strict_human_ceiling_variant':{
        'purpose':'If INDEP-02 is interpreted to require the class-H ceiling itself as the unique lowest operand, rather than the effective fence, add one legitimate test-only world with risk ladder at its documented top0.10 and a tighter stated human ceiling0.005, mirrored into core inputs before evaluate. Keep all other world fields/limits unchanged.',
        'requirement':'Use typed S1 steps_at(risk="0.10") and a new explicit ceiling fixture identity/publication, not mutation of a hash-labelled existing snapshot. Native baseline must still approve and owned citation bytes must match. Then the same37.953/37.954 boundary isolates the human ceiling.',
        'status':'OPTIONAL_SCOPED_VARIANT_REQUIRES_ROOT_CHOICE; no default/product limit edits or forged ladder authority.',
    },
    'actual_decide_omission_debt':'A single native evaluator omission may be stopped by native verify_approval before an approval exists. Do not label that CALC_FAILURE a FakeGuard catch. A genuine mutated-decide INDEP demonstration requires a separately claimed exact counterfactual producer seam or complete paired evaluator/verifier mutation, without new tests/guard relaxation; not proposed as already done.',
}
api = {
    'path':'tests/invariants/fakes/fake_guard.py',
    'proposed_names':['FakeGuard','PublishedFacts'],
    'frozen_kind':'New INVARIANT helper with # FROZEN: invariant and explicit MANIFEST row; no existing frozen nodes changed.',
    'imports_allowed':['standard library dataclasses/hashlib/typing/types','trader_safebox.wire','trader_safebox.guard.rules','trader_safebox.guard.steps'],
    'imports_forbidden':['trader','trader_domain','tests.unit.risk','P4 evaluate/verify/fence/cap/cost helpers'],
    'constructor':'FakeGuard(*, view: SI1 GuardView, state: SI1 GuardState, ceilings: SI1 CeilingView, steps: SI1 LadderState, canary: SI1 CanaryState, publications: tuple[PublishedFacts,...], marks: SI1 MarkHistory)',
    'PublishedFacts':'Frozen record containing owned SI1 GuardFacts + its independently constructed SI1 CitedFacts. Hash derives only from SI1 wire.encode(facts); key is (hash,facts.facts_seq). The fixture owner supplies real raw snapshot fields and asserts parity with the core input before evaluation.',
    'method':'FakeGuard.check(request: SI1 GuardRequest, *, envelope: SI1 GateEnvelope | None) -> SI1 GuardDecision',
    'method_behavior':'Resolve citation only in the owned publication map and only when ceiling_set_sha256 equals the owned view. Unpublished/mismatched identity passes cited_facts=None to SI1 rules.check, letting the actual kernel apply its independent effect-sensitive envelope contract. Call rules.check with owned state/view/ceilings/steps/canary/marks; return its actual decision unchanged.',
    'no_expected_financial_result':'No own financial formula, no donation from verify_approval, no P4 GateAnswer/LimitUse/RiskState argument, no user-provided judgement callback. SI1 kernel is independent of P4 and reads its own world.',
    'protocol_scope':'This minimal frozen decision fixture is the INDEP-02 judge. It is not yet a generic SI6 publisher or a production GuardFactsSource. An ordinary core-facing adapter can decode its owned SI1 wire bytes into mirror types outside INVARIANT when a future R11 fixture needs read ports.',
    'reusability':'Any supported SI1 GuardRequest can be judged by the same owned kernel; initial ordinary P4 output adapter is explicitly narrow linear USD_M and fails unsupported mappings instead of inventing units.',
}
tests = {
    'ordinary_path':'tests/unit/risk/test_fake_guard_integration.py',
    'new_property_files':0,
    'proposed_nodes':[
        {'name':'test_native_approved_entry_passes_frozen_fake_guard','contract':'Real unmodified evaluate APPROVED+nonempty approval; exact raw-field/citation/world match assertions before SI1 check; actual PASS.'},
        {'name':'test_ceiling_omission_raw_output_counterfactual_is_refused','contract':'Same native approved baseline first; independently stated G6 last-step PASS and next-step categorical RISK_PER_TRADE REFUSED, with exactly raw request size changed.'},
        {'name':'test_fake_guard_never_adopts_an_unpublished_core_citation','contract':'Same baseline; unknown hash/seq or wrong ceiling identity is not enrolled from output and yields actual kernel envelope refusal, separately from financial counterfactual.'},
    ],
    'integration_import_boundary':'Only this ordinary module imports both P4 fixture constructors/evaluate and SI1 fake/world constructors. FakeGuard itself cannot import the engine or its arithmetic. Reuse S1 guard_support as typed inputs, not its result as an expected oracle.',
    'future_validation_after_claim':['Only new ordinary integration nodes on native Linux plus scoped Ruff/format/mypy for claimed files.',
        'Existing protected MANIFEST/kind/closure tests for new rows; no full property rerun or new property file.',
        'Keep actual native failures if the positive bridge exposes a real missing source contract. Do not weaken mode/snapshot/authority/limit checks to make it green.'],
    'nothing_executed_now':True,
}
scope = [
    {'path':'tests/invariants/fakes/__init__.py','change':'New ordinary package marker FILE row only; omit if root confirms namespace package is sufficient under pinned tooling.'},
    {'path':'tests/invariants/fakes/fake_guard.py','change':'New reusable frozen SI1 decision fixture; no existing INVARIANT byte rewrite.'},
    {'path':'tests/unit/risk/test_fake_guard_integration.py','change':'New ordinary integration tests and local raw boundary adapter; no existing property module/helper changes.'},
    {'path':'src/trader_safebox/data/MANIFEST.toml','change':'Append exact new owned-file hashes/kinds only under root claim; preserve existing rows/approvals. Root currently owns this shared file; implementation must coordinate.'},
]
non_equivalents = [
    {'candidate':'tests/unit/risk/fakes.py::StaticGuard','finding':'Explicit decision-D2 fixed read-port stand-in; ceilings()/facts() return supplied data and never judge an emitted order. No equivalent INDEP-02 catch.'},
    {'candidate':'test_engine_limit_properties.py P9','finding':'Strong existing independent Fraction inequalities, reused unchanged; it is not a frozen tests/invariants FakeGuard calling the independent SI1 kernel.'},
    {'candidate':'tests/safebox/frozen/test_guard_properties.py','finding':'Original frozen SI1 pure-kernel oracles, reused byte-exact; no P4 native approval boundary integration or named FakeGuard implementation.'},
]
save('source-and-authority.json', {'worktree':str(WT),'read_time_pins':pins,'plans':plans,'nodes':nodes,
    'existing_invariants_inventory':existing,'no_imports_tests_or_source_edits':True,
    'active_owner_notice':'Root/mv14c_review own live SI1 repair; rules.check/amend handling may advance. These are read-time draft evidence pins, never a source freeze or approval. Rebind final implementation proposal after their stable acknowledgement.'})
save('proposal.json', {'status':'CACHE_ONLY_NARROW_FAKEGUARD_DESIGN_PENDING_ROOT_CLAIM_AND_FINAL_SI1_BINDING',
    'named_contract_missing':True,'existing_equivalence':non_equivalents,'api':api,'baseline':baseline,
    'raw_field_mapping':fields,'counterfactual':counterfactual,'ordinary_tests':tests,'proposed_scope':scope,
    'limitations':['Full SI6 own-read publisher, production gate/signing/adoption and SAFE_BOX release approvals remain outside this fixture slice.',
       'Counterfactual raw output proof must not be reported as a genuinely mutated native decide execution.',
       'Initial ordinary adapter does not invent inverse/multiplier/cross-venue conversions or bypass PAPER/LIVE guard modes.',
       'Current SI1 draft actively changing; no source accepted/frozen by this proposal and no concurrent tracked edit allowed.'],
    'new_test_functions_proposed':3,'runtime_executions':0,'H4_credit':0,'phase4_acceptance_complete':False})
after = {path:sha((WT/path).read_bytes()) for path in paths}
changed_while_reading = [path for path in pins if after[path] != pins[path]]
save('review.json', {'status':'PROPOSAL_FROZEN_NO_IMPLEMENTATION_OR_EXECUTION',
    'proposal_sha256':sha((OUT/'proposal.json').read_bytes()),'evidence_sha256':sha((OUT/'source-and-authority.json').read_bytes()),
    'original_invariant_modified':False,'property_file_added':False,'tracked_source_or_test_edits':0,'project_imports':0,'native_runs':0,
    'read_time_active_owner_changes':changed_while_reading,
    'mapping_requires_unsupported_forged_state':False,
    'required_preconditions':'Use existing legitimate LIVE typed fixture + explicit own SI1 raw world and independent publication identity; fail closed if native baseline or field/byte parity assertions disagree. No borrowing financial expected numbers from core output.',
    'root_decision':'Claim exact new helper/ordinary test/manifest append scope before implementation. Choose whether effective G6 cap suffices or human-ceiling-only legitimate top-ladder variant is required. Rebind final SI1 producer pins after active repair before source work.',
    'manual_qualification':'No source review/runtime acceptance/phase completion is inferred from this cache-only design.',
    'generator_sha256':sha(Path(__file__).read_bytes())})
print(json.dumps({'status':'FROZEN_PROPOSAL','proposal_sha256':sha((OUT/'proposal.json').read_bytes()),'review_sha256':sha((OUT/'review.json').read_bytes()),'active_owner_changed_during_read':changed_while_reading}))
