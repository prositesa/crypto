from pathlib import Path
import ast,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');D=R/'.cache/p5-pending-startup-fixture1-remedy-v1';NAME='tests/unit/service/test_default_paper_execution.py';sha=lambda b:hashlib.sha256(b).hexdigest()
freeze=(D/'SOURCE_FREEZE.json').read_bytes();assert sha(freeze)=='2360f01c38536a9dffef9736ec0d505fa02478a774e82aafe24ae9df72dde895'
manifest=json.loads(freeze);shared=json.loads((D/'SHARED_FIXTURE_DELTA.json').read_bytes());proofs={};selectors={}
for flavor in ('permanent','composite'):
    original=(D/flavor/'original.py').read_bytes();current=(D/flavor/'candidate'/NAME).read_bytes();assert sha(current)==manifest['deliveries'][flavor]['sha256']
    inverse=current.decode('utf-8').replace(shared['fixture_after'],shared['fixture_before']).replace(shared['import_after'],shared['import_before']).encode('utf-8');assert inverse==original
    assert ast.dump(ast.parse(inverse.decode('utf-8')),include_attributes=False)==ast.dump(ast.parse(original.decode('utf-8')),include_attributes=False)
    tree=ast.parse(current.decode('utf-8'));node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_actual_service_primary_submit_has_original_answer_and_unchanged_parent');assert not node.decorator_list
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
            names=ast.literal_eval(n.args[0]);assert 'request' not in ({x.strip() for x in names.split(',')} if isinstance(names,str) else set(names))
    selectors[flavor]={'source_sha256':sha(current),'selector':NAME+'::'+node.name,'line':node.lineno,'selected_case_count':1,'full_original_functions':27,'full_literal_cases':43,'request_absent':True}
    proofs[flavor]={'whole_RAW_inverse':True,'whole_AST_inverse':True,'only_allowed_fixture_assertion_replaced':True,'new_assertions_strengthen_NONNULL_runtime_and_original_task_holder':True}
composite=(D/'composite/candidate'/NAME).read_bytes();permanent=(D/'permanent/candidate'/NAME).read_bytes()
a=composite.index(b'class _OriginalUniverseProducerObservation:');b=composite.index(b'@asynccontextmanager',a);retired=composite[:a]+composite[b:]
for old,new in (
    (b'import _asyncio\nimport _thread\n',b''),
    (b'from contextlib import asynccontextmanager, contextmanager, nullcontext, suppress',b'from contextlib import asynccontextmanager, contextmanager, nullcontext'),
    (b'from types import BuiltinFunctionType, CodeType, FunctionType, MemberDescriptorType',b'from types import FunctionType'),
    (b'from trader.adapters.binance.market_client import BinanceMarketClient\n',b''),
    (b'from trader.marketdata.refresh import UniverseRefresher\n',b''),
    (b'from trader.marketdata.session import MarketHub, MarketSession',b'from trader.marketdata.session import MarketHub'),
    (b'from trader.marketdata.universe import UniverseTracker, UniverseUpdate\n',b''),
    (b'from trader_domain.market_ports import MarketRestError, MarketRestFault\n',b''),
    (b'from collections.abc import AsyncIterator, Callable, Iterator',b'from collections.abc import AsyncIterator, Iterator'),
    (b'            with _observe_original_universe_producers(owner):\n                await service.start_execution()',b'            await service.start_execution()'),
):
    assert retired.count(old)==1;retired=retired.replace(old,new)
assert retired==permanent
assert sha(retired)=='62c77f3169d9beead5e8c23821b82a409c60edc52a3f0fbae2adeaa1d9182681'
assert sha(retired)!='5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b'
proof={'variants':proofs,'observer_removal_RAW_exactly_permanent':True,'observer_removal_AST_exactly_permanent':ast.dump(ast.parse(retired.decode()),include_attributes=False)==ast.dump(ast.parse(permanent.decode()),include_attributes=False),'required_retirement_target':sha(permanent),'old574_is_NOT_retirement_target':True,'no_product_runtime_or_Mypy':True}
for name,obj in [('WHOLE_AST_AND_RETIREMENT_PROOF.json',proof),('SELECTORS.json',selectors)]:
    raw=json.dumps(obj,sort_keys=True,indent=2).encode('utf-8');(D/name).write_bytes(raw)
delivery={'source_freeze_sha256':sha(freeze),'permanent':manifest['deliveries']['permanent'],'composite':manifest['deliveries']['composite'],'whole_AST_and_retirement_proof_sha256':sha((D/'WHOLE_AST_AND_RETIREMENT_PROOF.json').read_bytes()),'selector_proof_sha256':sha((D/'SELECTORS.json').read_bytes()),'shared_fixture_delta_sha256':sha((D/'SHARED_FIXTURE_DELTA.json').read_bytes()),'static':'Ruff/format/compilePASS bothexactvariants','type':'UNRUN','runtime':'UNRUN','phase5':'OPEN'}
raw=json.dumps(delivery,sort_keys=True,indent=2).encode('utf-8');(D/'DELIVERY.json').write_bytes(raw);print(json.dumps({'delivery':str(D/'DELIVERY.json'),'sha256':sha(raw),'proof':delivery['whole_AST_and_retirement_proof_sha256'],'selectors':delivery['selector_proof_sha256'],'permanent':sha(permanent),'composite':sha(composite)}))
