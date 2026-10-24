"""Cache-only independent source/oracle review seal. No project imports/tests."""
import ast
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=ROOT/'.cache/continuation-20261024/phase5-continuation/E1-ports-proposal/final'
ready_path=HERE/'source-ready.json'
ready_bytes=ready_path.read_bytes()
assert hashlib.sha256(ready_bytes).hexdigest()=='58f288a4c67c1bbe7d4ba74b43f109c8db864990a6f6a8a8d5f6e80d5c2c6d85'
ready=json.loads(ready_bytes)
WT=Path(ready['worktree'])

def sha(data):
    return hashlib.sha256(data).hexdigest()

pins={}
trees={}
for name,expected in ready['owned_pins'].items():
    frozen=(HERE/'source'/name).read_bytes()
    assert sha(frozen)==expected['sha256']
    assert (WT/name).read_bytes()==frozen
    trees[name]=ast.parse(frozen.decode('utf-8'))
    pins[name]=sha(frozen)

ports=trees['src/trader_domain/venue_ports.py']
classes={node.name:node for node in ports.body if isinstance(node,ast.ClassDef)}
reads={node.name:node for node in classes['VenueReads'].body if isinstance(node,ast.AsyncFunctionDef)}
writes={node.name:node for node in classes['VenueWrites'].body if isinstance(node,ast.AsyncFunctionDef)}
assert set(reads)=={'order_by_client_id','algo_by_client_id','working_orders','working_algos','positions','balances','fills_since','orders_since','algos_since','liquidations_since','income_window','symbol_config','account_config','position_mode','asset_mode','trading_status','brackets','commission'}
assert set(writes)=={'submit_order','submit_algo','cancel_order','cancel_algo','amend_order','set_leverage','set_margin_type'}
for name,node in {**reads,**writes}.items():
    assert node.args.vararg is None and node.args.kwarg is None
    kw={a.arg:(a,d) for a,d in zip(node.args.kwonlyargs,node.args.kw_defaults)}
    assert 'deadline_ns' in kw and kw['deadline_ns'][1] is None
    assert ast.unparse(kw['deadline_ns'][0].annotation)=='int'
    assert len(node.body)==1 and isinstance(node.body[0],ast.Expr) and node.body[0].value.value is Ellipsis
for name,node in writes.items():
    assert [arg.arg for arg in node.args.args]==['self','token','request']
    assert ast.unparse(node.args.args[1].annotation)=='DispatchToken'

for name in ('src/trader_domain/venue_models.py','src/trader_domain/venue_ports.py'):
    forbidden={'trader','trader_safebox','socket','subprocess','httpx','aiohttp','os','time','datetime','secrets','random','cryptography','sqlite3'}
    imported=set()
    for node in ast.walk(trees[name]):
        if isinstance(node,ast.Import): imported.update(alias.name.split('.')[0] for alias in node.names)
        if isinstance(node,ast.ImportFrom) and node.module: imported.add(node.module.split('.')[0])
    assert not imported & forbidden
    assert not any(isinstance(node,ast.Name) and node.id in {'Any','exec','eval','__import__'} for node in ast.walk(trees[name]))

dependency_bindings={}
for name,expected in ready['dependency_pins'].items():
    file=WT/name
    if file.exists():
        actual=sha(file.read_bytes())
        assert actual==expected
        dependency_bindings[name]={'sha256':actual,'present_in_current_worktree':True}
    else:
        assert name=='tests/architecture/rules/exec_static.py'
        dependency_bindings[name]={'sha256':expected,'present_in_current_worktree':False,
            'qualification':'Existing reviewed E0 dependency. ROOT ordinary integration must provide this exact scanner before native selection; no fake or duplicated policy.'}

review={
 'status':'INDEPENDENT_SOURCE4_REVIEW_CLOSED_NATIVE_PENDING',
 'reviewer':'/root/mv14c_review','source_ready':{'path':str(ready_path),'sha256':sha(ready_bytes)},
 'owned_pins':pins,'frozen_and_current_four_byteexact':True,'issues':[],
 'review_scope':'Four new pure L0 source/tests only; no approval/adoption/durability/runtime acceptance inferred.',
 'semantic_review':{
    'financial_values':'strict native Decimal, finite, no coercion from bool/float/string; no arithmetic/ambient context conversion; signed observed PnL/commission/wallet retained. None is not zero.',
    'identity_scope':'Existing ContractVenue/VenueId/RiskBook reused. VenueScope validates owning account; InstrumentKey listing must match scope; native quantity units checked; client ids preserve leading zeros and book, core requests cannot mint guard role prefixes.',
    'requests':'All non-capability request fields required keyword input. No default price/TIF/working-type/quantity or STP. LIMIT/MARKET, whole/quantity cover, conditional/trailing, exactly-one target/setting enforced without adding endpoint maps or send authority.',
    'detachment':'InstrumentKey and DispatchKey reconstructed; valid GateEnvelope scalar record copied. Record revalidation/cloning detaches native snapshots, BracketTable and ApiTradingStatus including original read time. Mixed-kind/book/segment tuple snapshots rejected.',
    'read_types':'Existing UNKNOWN enums retained; observed native leverage is not request leverage cap. ApiTradingStatus and BracketTable retained rather than substituted summary/listing types.',
    'outcome_ownership':'VenueResult.outcome remains ClassifiedOutcome. No outcome class/rule/reason is recomputed. Read-only exch_code copies owner reason including NTC key-missing. Raw integer remains outcome.exchange_code; native_code strictly int|string|None and agrees with supplied native integer.',
    'capabilities':'False/UNVERIFIED/UNPROVEN/None defaults; dead_man rejects bool impostor 0 and true; no source creates evidence, grants, readiness or account authority.',
    'ports':'Exact18 reads and7 token-first writes, mandatory keyword deadline; protocols have no body/IO/backend implementation. DispatchToken copies existing DispatchKey; real tx2/private constructor ownership remains reviewed E0/E2/E7 boundary.',
    'event_dependency':'VenueEvents is honestly absent until complete UserEvent union; source does not invent Any/empty protocol or a future import. Parent separately authorized a pure eight-variant pull-forward proposal.',
 },
 'independent_test_oracle_review':{
    'scope_cross_products':'All existing books and listing segments, wrong-account/segment/type negatives.',
    'money':'Independent literal Decimal values survive prec3; bool/float/string/nonfinite and zero/negative request quantity rejected.',
    'shapes':'Literal market/limit/GTD, whole/quantity protection, trailing/priced conditionals, explicit setting/target and denied credential/native-map fields.',
    'copies':'Mutates original identity/dispatch/native snapshot/config inputs after construction and checks copies; raw string IDs/UNKNOWN/None/signed facts preserved.',
    'outcomes':'All OutcomeClass values independently enumerated; only ACCEPTED snapshot allowed; raw native-code contradictions and non-EXCH gate catalogue reason checked.',
    'surface':'Literal18/7 method lists, exact token-first/request annotations/deadlines, forbidden-import/no-Any source negatives and actual E0 token-home scanner cases.',
    'expected_cases':132,'runtime_executions_by_reviewer':0,'expected_is_not_actual_PASS':True,
 },
 'dependency_bindings':dependency_bindings,
 'conditional_requirements':['ROOT coherent existing-E0 integration and immutable checkpoint','Actual native selection on frozen integrated source','E1 final gate and explicit remaining UserEvent/cross-book duties'],
 'new_imports_tests_mutants_gates_Git_source_or_docs_writes':0,
}
out=HERE/'mv14-source-review.json'
assert not out.exists()
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out.read_bytes()),'issues':[],
 'E0_scanner_present':dependency_bindings['tests/architecture/rules/exec_static.py']['present_in_current_worktree']},indent=2))
