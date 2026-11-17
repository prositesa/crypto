from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';D=R/'.cache/p5-pending-startup-fixture-proposal-v1';sha=lambda raw:hashlib.sha256(raw).hexdigest()
names=['src/trader/sys/service/paper_service.py','tests/unit/service/test_default_paper_execution.py','tests/unit/service/test_native_paper_service.py','tests/unit/marketdata/support.py','tests/support/journal_wait.py','pyproject.toml']
pins={n:sha((W/n).read_bytes()) for n in names}
assert pins[names[0]]=='fd0762092301ed933e6bb3dc3db039d79e0ead8c16cc36f7db785e404f895774'
assert pins[names[1]]=='5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b'
module=ast.parse((W/names[0]).read_text(encoding='utf-8'));cls=next(n for n in module.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperService')
assign=[]
for fn in cls.body:
    if isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)):
        for node in ast.walk(fn):
            targets=node.targets if isinstance(node,ast.Assign) else [node.target] if isinstance(node,ast.AnnAssign) else []
            if any(isinstance(t,ast.Attribute) and isinstance(t.value,ast.Name) and t.value.id=='self' and t.attr=='_startup' for t in targets):assign.append({'function':fn.name,'line':node.lineno,'expression':ast.unparse(node)})
assert {r['function'] for r in assign}=={'__init__','start'}
assert not D.exists();D.mkdir(parents=True)
proposal={
 'status':'READONLY_PROPOSAL_NO_EDITS_OR_RUNTIME',
 'source_pins_before_after':pins,
 'scope':'ONE existing _owner_case startup observation in tests/unit/service/test_default_paper_execution.py; source3 R22 same inherited helper must be composed under its owner before any code edit.',
 'source_contract':'Public start observes original retained Task; a None return may be pending and grants no ready owner. Repeating start would open another observer timeout, so do not poll or call start a second time.',
 'original_task_assignments':assign,
 'proposed_sequence':['runtime = await service.start()', 'if runtime is None: capture retained = vars(service)["_startup"]', 'require exact native asyncio.Task and non-null retained (not caller-created)', 'runtime = await asyncio.shield(retained)', 'require vars(service)["_startup"] is retained', 'require type(runtime) is NativePaperRuntime', 'require service.runtime is runtime', 'retain original owner = service._execution and exact NativePaperExecution assertion'],
 'genuine_reference_basis':'Fresh original Service constructor sets _startup=None. Original public start sole creator assigns create_task(self._start()) before shield/first await. No other original method assigns _startup. Controlled fixture has no donor/test body before _owner_case yields. Capture from this original holder only after first original start return; hold SAME Task through completion. This is a bounded fixture provenance argument, not a new public issuer or an arbitrary caller-supplied Task API.',
 'semantics':'Shielding an existing Task does not construct/restart _start and does not reschedule any financial/HTTP/Writer work or deadline. It only awaits the completion already in progress. If original result is None, exact runtime-kind assertion still refuses; if original Task fails, its exact exception propagates. Caller cancellation still enters original service.close finally, which owns retained physical drain. No retry, refresh, class replacement, fallback facts or new timeout.',
 'existing_helper_evidence':'test_native_paper_service.py340-344 already requires exact non-null NativePaperRuntime before idempotent second-start assertion. Existing default fixture84 instead accepts None is None; proposed postconditions strengthen this error-prone assertion.',
 'bound_disposition':'FUNCTIONAL_JOURNAL_WAIT_MS=30000 is a public observer/work configuration, not proof that pending physical task completed. run_async147-152 has no local timeout. pyproject268-272 explicitly says faulthandler_timeout120 only dumps and does NOT stop tests. Therefore do not claim a new or pre-existing hard 120s bound. Retain actual original governed runner process bound unchanged; this proposal adds NO fresh per-await timeout, clock read, limit or deadline. If Root requires a local total bound, its existing concrete owner must be identified before implementation, not invented here.',
 'new_or_modified_files_proposed':[names[1]],
 'product_source_needed':False,
 'acceptance':'Source-only proposal; no test/runtime/typing result and no Source3 acceptance. Exact final source3 fixture join needs owner lease and review.',
}
assert {n:sha((W/n).read_bytes()) for n in names}==pins
raw=json.dumps(proposal,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8');(D/'PROPOSAL.json').write_bytes(raw)
print(json.dumps({'path':str(D/'PROPOSAL.json'),'sha256':sha(raw),'source_unchanged':True}))
