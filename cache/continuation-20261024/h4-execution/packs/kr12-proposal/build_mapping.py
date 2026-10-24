"""Source-only KR12 inventory, preserving plan rows without inventing runnable faults."""
from pathlib import Path
import ast
import hashlib
import json

ROOT = Path(__file__).resolve().parents[5]
H4 = ROOT / '.cache/continuation-20261024/h4-execution'
ARCHIVE = H4.parent / 'linux-archives/P4-H4-041-BOUNDARY'
SOURCE = ARCHIVE / 'source'
OUT = Path(__file__).parent
PLAN = ROOT / '.cache/kr-design/PLAN.md'

def sha(data): return hashlib.sha256(data).hexdigest()
def save(name, value):
    p = OUT / name
    p.write_bytes((json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))
    return sha(p.read_bytes())

manifest = json.loads((ARCHIVE / 'manifest.json').read_bytes())
files = manifest['files']
plan_lines = PLAN.read_text(encoding='utf-8').splitlines()
trees = {name: ast.parse((SOURCE / name).read_bytes()) for name in files if name.endswith('.py')}
references = {}

def ref(path, qualified):
    def visit(body, names):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                chain = names + [n.name]
                if '.'.join(chain) == qualified:
                    return n
                found = visit(n.body, chain)
                if found is not None: return found
        return None
    node = visit(trees[path].body, [])
    assert node is not None, (path, qualified)
    key = path + '::' + qualified
    references[key] = {'path': path, 'qualified_name': qualified, 'line': node.lineno, 'end_line': node.end_lineno,
                       'source_sha256': files[path], 'AST_sha256': sha(ast.dump(node, include_attributes=False).encode('utf-8'))}
    return key

SET = 'src/trader_domain/settlement.py'
AGG = 'src/trader_domain/risk_aggregate.py'
STATE = 'src/trader_domain/risk_state.py'
ST = 'tests/unit/risk/test_settlement.py'
AT = 'tests/unit/risk/test_risk_aggregate.py'
book = ref('src/trader_domain/risk_book.py', 'equity_for_sizing')
standings = ref(AGG, 'venue_standings')
sum_eq = ref(AGG, 'aggregate_equity')
flow = ref(AGG, 'venue_flow')
activation = ref(AGG, 'activate_venue')
converter = ref(SET, 'to_aggregate_unit')
factor = ref(SET, 'fx_factor')
basis = ref(SET, 'basis_state')
entry = ref(SET, 'entry_code')
pair = ref(SET, 'two_leg_code')
ledger_flow = ref(STATE, 'NavLedger.flow')
trips = ref(STATE, 'evaluate_trips')
ref('src/trader_domain/risk_evaluate.py', '_Sizing._aggregate_context') if any(isinstance(n,ast.ClassDef) and n.name=='_Sizing' for n in trees['src/trader_domain/risk_evaluate.py'].body) else None
test_names = ['test_factors_match_fraction_oracle_across_the_full_basis_range', 'test_quote_age_boundaries_and_worse_last_price',
 'test_without_usd_every_legacy_amount_is_returned_byte_identically', 'test_flow_and_reference_have_the_equity_factor_not_the_loss_factor',
 'test_manual_clock_hysteresis_clears_one_level_and_restarts_at_each_boundary', 'test_only_the_documented_entry_scopes_are_refused']
for n in test_names: ref(ST, n)
for n in ['test_a_kraken_usd_pool_fails_closed_until_kr12_converts_it', 'test_a_risk_reducing_intent_is_never_refused',
 'test_a_deposit_or_withdrawal_on_one_venue_is_neutral_in_both_ledgers', 'test_golden_nav_activation_keeps_nav_and_drawdown',
 'test_the_layer_never_sizes_on_the_aggregate_equity']: ref(AT, n)

rows_data = [
 (1, 'USD pool conversion consumer absent; current valid USD Kraken pool fails CALC_FAILURE safely.', [standings,sum_eq,converter], [AT+'::test_a_kraken_usd_pool_fails_closed_until_kr12_converts_it'], 'New component-equity/aggregate positive oracle required; current fail-closed test is not a kill for a nonexistent summation implementation.'),
 (2, 'Aggregate-unit booked reference/flow consumer absent; native NavLedger retains R but no Kraken unit projection exists.', [ledger_flow,flow,converter], [ST+'::test_flow_and_reference_have_the_equity_factor_not_the_loss_factor'], 'Need integrated USD flow conversion and fixed booked-R oracle; existing helper role equality is foundation only.'),
 (3, 'EXTREME helper affects only its caller; no actual Kraken-vs-USDT entry scope consumer exists.', [entry], [ST+'::test_only_the_documented_entry_scopes_are_refused'], 'Need entry composition controls on each USDT venue under EXTREME, plus Kraken refusal.'),
 (4, 'UNKNOWN->refusal helper exists; engine does not consume settlement basis or quote in entry/aggregate gates.', [entry,factor], [ST+'::test_only_the_documented_entry_scopes_are_refused',ST+'::test_quote_age_boundaries_and_worse_last_price'], 'Need actual Kraken entry UNKNOWN and conservative aggregate headroom controls.'),
 (5, 'General INV-20 reduction bypass exists, but no basis consumer is attached, so EXTREME-specific integrated control is absent.', [entry], [AT+'::test_a_risk_reducing_intent_is_never_refused'], 'Need reductions under actual EXTREME/UNKNOWN settlement inputs, preserving native early bypass.'),
 (6, 'KR1 basis_state already implements held-state hysteresis/one-level clear. KR12 caller/retained projection is absent.', [basis], [ST+'::test_manual_clock_hysteresis_clears_one_level_and_restarts_at_each_boundary'], 'Existing KR1 K1-4 shares this helper but is not automatically a KR12 integration kill. Preserve accepted evidence; decide full-payload alias only after exact mapping.'),
 (7, 'KR1 FLOW factor equals EQUITY; no Kraken USD venue/aggregate flow booking composition exists.', [factor,converter,flow], [ST+'::test_flow_and_reference_have_the_equity_factor_not_the_loss_factor'], 'Need USD flow delta oracle at p below and above par; original plan has no exact replacement or named selector.'),
 (8, 'Existing venue_flow sends identical amount to both ledgers. No quantity/value/collateral component facts or native Kraken differential-flow port exists.', [flow,activation,ledger_flow], [AT+'::test_a_deposit_or_withdrawal_on_one_venue_is_neutral_in_both_ledgers'], 'Need explicit haircut collateral delta198.73USD vs199USDT activation/flow oracle; cannot manufacture an original source anchor.'),
 (9, 'NavLedger retains booked reference, but R_kr_agg consumption with changing p is absent.', [ledger_flow], [AT+'::test_golden_nav_activation_keeps_nav_and_drawdown'], 'Need fixed aggregate reference across p changes and no flow on quote-only updates.'),
 (10, 'Native evaluate_trips supports estimated account equity, but no KR12 dual valuation (worst approvals vs p_last trips) projection exists.', [trips,factor], [ST+'::test_quote_age_boundaries_and_worse_last_price'], 'Need fresh Kraken equity/stale quote golden: headroom -1.73, trip equity yields T+2, no FLATTEN;192USD worst T+.24 no block.'),
 (11, 'KR1 abs-distance, strict half threshold and mirrored rank logic exist. Current named hysteresis test uses prices at/below par; full KR12 mirrored goldens absent.', [basis], [ST+'::test_manual_clock_hysteresis_clears_one_level_and_restarts_at_each_boundary'], 'Existing one-sided named witness alone does not establish kill of every inverted/one-sided proposed clear condition.'),
 (12, 'KR1 clear timer resets at half-or-above and on stale quote; KR12 retained caller is absent.', [basis], [ST+'::test_manual_clock_hysteresis_clears_one_level_and_restarts_at_each_boundary'], 'Existing helper test positively asserts since=None at exact half; KR12 end-to-end state/clock golden remains pending.'),
 (13, 'pool_equity_agg and component currency rows are absent. Whole-account USD conversion must not be introduced as substitute.', [converter,standings], [AT+'::test_a_kraken_usd_pool_fails_closed_until_kr12_converts_it'], 'Need A=sum(quantity*collateral/value) unaffected by p, plus positive/negative residual adverse factor oracle; current raw pool cannot preserve component facts.'),
 (14, 'No KR12 distinction between quote freshness and account-equity freshness enters trip observation.', [trips], [], 'Need stale p/fresh Ekr actual p_last total-loss/FLATTEN positive, plus stale Ekr negative; do not set generic GV0 estimated solely due quote age.')
]
rows=[]
for i, present, source_refs, named, next_step in rows_data:
    marker='- K12-'+str(i)+' '
    hits=[(j+1,line) for j,line in enumerate(plan_lines) if line.startswith(marker)]
    assert len(hits)==1
    line,description=hits[0]
    rows.append({'id':'K12-'+str(i),'origin':{'task':'KR12','catalogue':'.cache/kr-design/PLAN.md','sha256':sha(PLAN.read_bytes()),'line':line,'exact_text':description},
                 'current_status':'SHARED_KR1_CORE_PRESENT_KR12_ADOPTION_ABSENT' if i in [6,11,12] else 'PARTIAL_FOUNDATIONS_KR12_BEHAVIOR_OR_CONSUMER_ABSENT',
                 'H4_execution_status':'BLOCKED_IMPLEMENTATION_AND_ORIGINAL_NATIVE_WITNESS', 'implemented_vs_absent':present,'current_source_refs':source_refs,
                 'existing_related_named_tests':named,'original_KR12_named_selector':None,'original_exact_old_new':None,
                 'next_required_oracle':next_step,'new_kill_credit':0})
assert len(rows)==14
symbols={'to_aggregate_unit','pool_equity_agg','basis_state','entry_code','two_leg_code','settlement_basis'}
calls=[]
definitions=[]
for path,tree in trees.items():
    if not path.startswith('src/'):continue
    for n in ast.walk(tree):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in symbols:definitions.append({'path':path,'name':n.name,'line':n.lineno})
        if isinstance(n,ast.Call):
            key=n.func.id if isinstance(n.func,ast.Name) else n.func.attr if isinstance(n.func,ast.Attribute) else None
            if key in symbols:calls.append({'path':path,'name':key,'line':n.lineno,'call':ast.unparse(n.func)})
assert not [r for r in definitions if r['name']=='pool_equity_agg']
assert not calls, calls
known_paths=['.cache/kr-impl/KR12','.cache/claude-85437152/kr12','.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/kr12','.claude/worktrees/project-status-remaining-dd262f/.cache/kr-impl/KR12']
searched=[{'path':p,'exists':(ROOT/p).exists()} for p in known_paths]
mapping={'schema':'kr12-plan-current-source-map-v1','status':'FROZEN_SOURCE_FACTS_KR12_IMPLEMENTATION_REQUIRED_NO_EXECUTION',
 'source_head':manifest['head'],'source_manifest_sha256':sha((ARCHIVE/'manifest.json').read_bytes()),'source_archive_sha256':manifest['archive_sha256'],
 'scope_authority':{'KR12_plan_lines':[1547,1605],'P4_AMENDMENT_10':'.cache/p4-design/PLAN.md:1851 names KR0/KR1/KR12 and binds H1-H4'},
 'mutations':rows,'source_references':references,'production_symbol_scan':{'method':'AST only, all304 current src Python modules, direct Name/Attribute calls and definitions; no imports/runtime execution','definitions':definitions,'calls':calls},
 'bounded_retained_runner_search':searched,'retained_original_authority':'Plan14 exact descriptions only. No verified retained KR12 runner or original executable selectors found in these bounded locations; this is not a global absence proof.',
 'limits':['Existing KR1 primitive tests and prior accepted mutation proofs are reused as foundations, not rerun or donated as integrated KR12 acceptance.','All14 obligations retained open; no obsolete/scope waiver or fabricated current replacement.','No current code, tests, producer, runtime, Git, HANDOFF or docs changed.','Request superseded exhaustive mutation mapping: preserve facts now and propose real implementation ownership.']}
print(json.dumps({'catalogue_sha256':save('catalogue.json',mapping),'rows':len(rows),'no_production_calls_to_helpers':not calls}))
