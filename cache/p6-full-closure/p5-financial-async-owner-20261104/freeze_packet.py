from pathlib import Path
import ast, hashlib, json
root=Path('C:/Users/NSDAA/CRYPTO')
out=root/'.cache/p6-full-closure/p5-financial-async-owner-20261104'
def sha(raw): return hashlib.sha256(raw).hexdigest()
def save(name,obj):
    target=out/name
    assert not target.exists(),name
    target.write_bytes((json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
initial=json.loads((out/'readonly-input-pins.json').read_text(encoding='utf-8'))
proof={}
for name,expected in initial['files'].items():
    raw=(root/name).read_bytes()
    actual=sha(raw)
    assert actual==expected,(name,expected,actual)
    copy=out/'original-inputs'/name
    copy.parent.mkdir(parents=True,exist_ok=True)
    assert not copy.exists()
    copy.write_bytes(raw)
    entry={'sha256':actual,'original_bytes_preserved':str(copy.relative_to(out)),'unchanged':True}
    if name.endswith('.py'):
        tree=ast.parse(raw.decode('utf-8'))
        functions=[node for node in ast.walk(tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))]
        entry['function_count']=len(functions)
        entry['function_AST_sha256']=sha('\n'.join(ast.dump(node,include_attributes=False) for node in functions).encode('utf-8'))
    proof[name]=entry
save('original-input-proof.json',proof)
plan_files=['.cache/p5-design/PLAN.md','docs/spec/RULES-PRECEDENCE.md','docs/spec/readme-answers.md','AGENTS.md']
preflight={name:sha((root/name).read_bytes()) for name in plan_files}
assert preflight['.cache/p5-design/PLAN.md'].startswith('a370'),preflight
save('effective-preflight.json',{'claim':'ROOT01a187fc / native_ej_existing / win-naji; task claimed before source at main007b547c7','pins':preflight,'scope':'Existing P5 E4/E11/E17; AMENDMENT 3 and AMENDMENT 5; no Core venue writes, approvals, signing, vault, new key/default or independent financial format. Later Engine and genuine shim lease/Stack integration remain OPEN. ROOT owns Git/HANDOFF/sync/native/review.','coordination':'Current HANDOFF Now owns NEW financial_owner.py and NEW focused test module only; all delivered code is cache-only.'})
files={}
for name in ['src/trader/sys/service/financial_owner.py','tests/unit/service/test_financial_owner.py']:
    raw=(out/'files'/name).read_bytes()
    tree=ast.parse(raw.decode('utf-8'))
    assert not (root/name).exists(),f'new-file lease collision {name}'
    files[name]={'sha256':sha(raw),'bytes':len(raw),'lines':len(raw.splitlines()),'original':'ABSENT; new file only','module_AST_sha256':sha(ast.dump(tree,include_attributes=False).encode('utf-8'))}
selectors=[]
for node in ast.parse((out/'files/tests/unit/service/test_financial_owner.py').read_text(encoding='utf-8')).body:
    if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or not node.name.startswith('test_'): continue
    count=1
    dimensions=[]
    for decorator in node.decorator_list:
        if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=='parametrize':
            names=ast.literal_eval(decorator.args[0])
            columns=names.split(',') if isinstance(names,str) else names
            assert all(column.strip()!='request' for column in columns),node.name
            values=ast.literal_eval(decorator.args[1])
            count*=len(values)
            dimensions.append({'names':names,'values':values})
    selectors.append({'selector':'tests/unit/service/test_financial_owner.py::'+node.name,'cases':count,'literal_parametrize':dimensions})
assert sum(entry['cases'] for entry in selectors)==11,selectors
save('literal-selector-proof.json',{'parsed_without_import':True,'reserved_request_absent':True,'selectors':selectors,'cases':11})
ruff=json.loads((out/'ruff-third.json').read_text(encoding='utf-8'))
assert all(item['exit']==0 for item in ruff)
mypy=json.loads((out/'mypy-third.json').read_text(encoding='utf-8'))
assert mypy['exit']==0
key=json.loads((out/'report-key-dependency.json').read_text(encoding='utf-8'))
for name,expected in key['files'].items(): assert sha((out/'dependency-files'/name).read_bytes())==expected
lines=sum(file['lines'] for file in files.values())
ready={
 'status':'SOURCE_READY_STATIC_ONLY_SIZE_HELD',
 'canonical_claim':'ROOT main007b547c7; no tracked files, worktrees, Git, HANDOFF, native tests, gates or memory changed by this child',
 'files':files,
 'goal':{'description':'One bounded async lifetime owner of the original complete NativeOmsPublication job; no financial transaction/lock/seal changes', 'new_source_and_test_lines':lines,'budget':400,'size_status':'SIZE_HELD; exceeds 400 before any parent coordination lines; no assertion cuts or minification performed'},
 'dependency':key,
 'proofs':{name:sha((out/name).read_bytes()) for name in ['readonly-input-pins.json','original-input-proof.json','effective-preflight.json','literal-selector-proof.json','report-key-dependency.json']},
 'checks':{'ruff_check_format':'4 checks GREEN, ruff-third.json','mypy_strict':'2 files GREEN, actual Root key registration --shadow-file overlay, mypy-third.json/log','failed_stops_preserved':['ruff-first.json','mypy-first.json','mypy-first.log','ruff-second.json','mypy-second.json','mypy-second.log'],'native':'NOT RUN by this child; ROOT must adopt exact 2 files AND exact actual 44ae key dependency before native/gates','independent_review':'OPEN; author has not reviewed own source as independent'},
 'causal_controls':['Actual native FULL Store and SAME DurableRiskPublication/NativeOmsPublication NativeFillRig. Business exchange/order/settings/deadline facts are synthetic DATA, not dispatch authority.','Real WriterThread.call hold, original complete operation in max_workers=1 retained Future, caller control callback yields before writer release; fill/outcome × timeout/cancel × config-shorter/caller-shorter gives 8 cases.','One uncollected actual Future blocks duplicate admission; timed-out close retains SAME job and Store/root reference; finally release+reap then real ledger/outbox/order/fill count and SQL/RAM equality checks.','Actual original OMS conflict observed once, prevents future admission; no fabricated rollback/transaction result.','Already-expired admission creates no job and no native financial effects.','One actual executor DATA queue barrier advances SAME ManualClock to deadline before worker start; original native publication must never be called and count/outbox/root remain unchanged.'],
 'remaining_debt':['SIZE_HELD: 400-line goal not met; parent must disposition scope before acceptance.','Registration is exact genuine Root head44ae but not accepted native/main dependency at this packet; no fabricated Registry or fallback default.','Absolute deadline_ns is REQUIRED trusted composition DATA from SAME Store Clock, not an authenticated shim lease. Genuine Engine/shim producer binding and EX-03 runtime acceptance remain OPEN.','Actual Engine sync OutcomePublisher adaptation and later service/AsyncExitStack wiring remain OPEN. Caller Stack must not dispose borrowed Store until release_ready; timed/cancelled close is unfinished, not a successful cleanup.','Loop close/process kill/recovery of retained native job and physical thread reaping are separate OPEN integration/recovery concerns. release_ready asserts completed job plus shutdown requested, not physical pool reaping or financial success/rollback.','No native x86/ARM evidence, whole gates, mutation/phase acceptance, independent integrated review, merge, release or router deployment performed or claimed.'],
 'next':'ROOT adopts only two leased NEW files and exact genuine registration dependency into isolated owned branch, validates AST/source identity then native focused scope; one independent integrated reviewer and required gates follow. Existing native financial/writer/seal originals held byte-exact.'
}
save('SOURCE_READY.json',ready)
print(json.dumps({'SOURCE_READY_sha256':sha((out/'SOURCE_READY.json').read_bytes()),'files':files,'total_new_lines':lines,'selectors':len(selectors),'cases':11},indent=2))
