"""Read-only source/log evidence, no product imports or runtime probe."""
from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';D=R/'.cache/p5-native19cba-prelude-source-trace-v1'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
names=['src/trader/sys/service/paper_service.py','src/trader/config/settings.py','src/trader/risk/paper_config.py','tests/unit/service/test_default_paper_execution.py','tests/unit/service/test_native_paper_inputs.py','tests/unit/service/test_native_paper_financial_source.py','tests/unit/service/test_paper_profiles.py']
before={name:sha((W/name).read_bytes()) for name in names}
assert before['src/trader/sys/service/paper_service.py']=='fd0762092301ed933e6bb3dc3db039d79e0ead8c16cc36f7db785e404f895774'
assert before['tests/unit/service/test_default_paper_execution.py']=='5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b'
runtime_dir=R/'.cache/p5-native-universe-producer-one/DIAG-P5-NATIVE-UNIVERSE-PRODUCER-ONE-A'
result_raw=(runtime_dir/'ROOT_ACTUAL_RESULT.json').read_bytes();assert sha(result_raw)=='19cba99fe40eb0e01d5628944774f3265bd4e927ff44bd211b88e2dc862c92dc'
result=json.loads(result_raw);log=(runtime_dir/'ARCHIVED_router-pytest-A.log').read_bytes();assert sha(log)==result['pins']['router-pytest-A.log']['sha256']
text=log.decode('utf-8')
for fragment in ('owner = service._execution', "assert <class 'NoneType'> is NativePaperExecution", 'src/trader/sys/service/paper_service.py:643', 'src/trader/sys/service/paper_service.py:813', 'PAPER_SERVICE_LIFETIME_CHANGED'):
    assert fragment in text
source=(W/names[0]).read_text(encoding='utf-8');tree=ast.parse(source)
service=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperService')
methods={n.name:n for n in service.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
current=methods['_current'];condition=next(n.test for n in current.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp))
assert isinstance(condition.values[0],ast.Attribute) and condition.values[0].attr=='_closed'
closed_assignments=[]
for name,node in methods.items():
    for statement in ast.walk(node):
        if isinstance(statement,ast.Assign) and any(isinstance(t,ast.Attribute) and isinstance(t.value,ast.Name) and t.value.id=='self' and t.attr=='_closed' for t in statement.targets):
            closed_assignments.append((name,statement.lineno,ast.literal_eval(statement.value)))
assert sorted((name,value) for name,_,value in closed_assignments)==[('__init__',False),('close',True)]
assert source.index('self._closed = True',source.index('    async def close(self)')) < source.index('await asyncio.shield(self._retirement)',source.index('    async def close(self)'))
settings=(W/'src/trader/config/settings.py').read_text(encoding='utf-8')
assert '@dataclass(frozen=True, slots=True)\nclass Settings:' in settings
assert 'return Settings(bootstrap, MappingProxyType(dict(values)), MappingProxyType(dict(versions)))' in settings
after={name:sha((W/name).read_bytes()) for name in names};assert after==before
assert not D.exists();D.mkdir(parents=True)
facts={
 'status':'READONLY_SOURCE_AND_RETAINED_LOG_CAUSAL_TRACE',
 'actual_result_sha256':sha(result_raw),'actual_native_log_sha256':sha(log),'physical_before_after':before,
 'observed':['Service.start identity assertion completed; subsequent ownerNone assertion failed before observer scope.', 'Retirement stack awaits original startup at Service813; startup raises _current at643 after activation; final exception is LIFETIME_CHANGED555.', 'No universe producer marker; no actual values/versions/loop snapshot observed.'],
 'source_order':[
  {'path':names[0],'lines':[510,521],'fact':'Constructor retains same settings object and its values/versions slot objects once.'},
  {'path':names[0],'lines':[544,555],'fact':'Four arms ordered closed, loop identity, values identity, versions identity; closed short-circuits the rest.'},
  {'path':names[0],'lines':[668,690],'fact':'start shields retained original startup; timeout returns None only if task is still pending (done task returns/raises task.result).'},
  {'path':names[0],'lines':[693,701],'fact':'runtime property returns None while market is absent; None identity is not readiness.'},
  {'path':names[0],'lines':[890,936],'fact':'Successful startup tail returns original runtime only after assigning genuine execution owner at935.'},
  {'path':names[0],'lines':[867,878],'fact':'close sets closed=True before creating/awaiting original retirement task.'},
  {'path':names[0],'lines':[808,815],'fact':'retirement first awaits the retained startup; this is the actual traceback parent of643.'},
 ],
 'causal_inference':'The completed assertion followed by ownerNone and later retained startup failure at643 is consistent specifically with public start returning pending None at690; normal successful tail assigns owner, and a terminal None at616 cannot later resume to643. After old owner assertion fails, finally calls close, which sets closed=True before retained startup resumes. Thus the logged _current555 in that retirement trace is explained by the first closed arm, not evidence for settings snapshot replacement.',
 'settings_contract':'Actual fixture is Settings frozen/slotted plain values/versions fields from build_settings270; _core93 builds once and yields same object107, offloop helper returns same tuple97/108. activate_initial_async2510-2564 updates original configuration/repository records and work bookkeeping; no Settings assignment appears on that path. Literal RegisteredSettingsSnapshots not found in bounded current src scan; no such getter contract assumed.',
 'not_proven':['Which earlier await consumed the start observation horizon; no timing allocation or activation duration observation.', 'No independent proof that every possible settings mutation is impossible; only actual retained source route and field contract reviewed.', 'No producer/listing failure reason inferred; old5f93 missing3 remains unknown.'],
 'branch_observer':'No new branch observer requested for this recorded cleanup trace: source order already explains closed first. If a future independently qualified failure occurs before close, re-evaluate that exact call instead of retroactively labeling its operands.',
 'ownership':'Future any source fix belongs RecoverySource3; this task made no source/test/fixture/guard/budget change and ran no runtime/Mypy.',
 'phase5':'OPEN'
}
raw=json.dumps(facts,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8');(D/'FACTS.json').write_bytes(raw)
print(json.dumps({'path':str(D/'FACTS.json'),'sha256':sha(raw),'source_identity':before==after,'no_runtime':True}))
