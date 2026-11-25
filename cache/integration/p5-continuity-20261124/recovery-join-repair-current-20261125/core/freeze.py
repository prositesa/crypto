from pathlib import Path
import ast
from collections import Counter
import copy
import difflib
import hashlib
import json
import re
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
packet=json.loads((OUT/'candidates.json').read_text(encoding='utf-8'));BASE=packet['base']

def git(*args):
    return subprocess.run(['git','-C',str(ROOT),*args],capture_output=True,check=True).stdout

def dump(n):return ast.dump(n,include_attributes=False)

def find(tree,key):
    nodes=tree.body
    for name in key.split('.'):
        node=next(n for n in nodes if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==name)
        nodes=node.body
    return node

def body(text,node):
    start=min([node.lineno]+[n.lineno for n in getattr(node,'decorator_list',[])])
    return ''.join(text.splitlines(keepends=True)[start-1:node.end_lineno])

def imports_remove(tree,module,name):
    for node in ast.walk(tree):
        if isinstance(node,ast.ImportFrom) and node.module==module:
            node.names=[n for n in node.names if n.name!=name]

patch=[];inverse=[];proofs=[]
for row in packet['files']:
    name=row['path'];raw=git('show',BASE+':'+name)
    old=(OUT/'before'/name).read_text(encoding='utf-8');new=(OUT/'candidate'/name).read_text(encoding='utf-8')
    assert raw==old.encode() and hashlib.sha256(raw).hexdigest()==row['before_sha256']
    assert (ROOT/name).read_bytes().replace(b'\r\n',b'\n')==raw
    a,b=ast.parse(old),ast.parse(new);reverted=copy.deepcopy(b)
    proof={'path':name,'before_sha256':row['before_sha256'],'candidate_sha256':hashlib.sha256(new.encode()).hexdigest(),'changed':old!=new}
    if name.endswith('paper_recovery.py'):
        added={'NativePaperRecoveryHeldError','_require_closed_obligations'}
        reverted.body=[n for n in reverted.body if not getattr(n,'name',None) in added]
        oldfn=find(a,'_joined_flat_census');newfn=find(reverted,'_joined_flat_census')
        original=next(n for n in oldfn.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp) and any(isinstance(v,ast.Compare) and ast.unparse(v.left)=='cut' for v in n.test.values))
        current=next(n for n in newfn.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp) and any(isinstance(v,ast.Compare) and ast.unparse(v.left)=='cut' for v in n.test.values))
        helper=find(b,'_require_closed_obligations');held=helper.body[1]
        assert isinstance(held,ast.If) and isinstance(held.test,ast.BoolOp)
        assert [ast.unparse(n) for n in held.test.values]==['observed.pending_effects','observed.unresolved_dispatches','observed.cash_holds']
        assert len(current.test.values)==8 and len(original.test.values)==11
        current.test.values+=copy.deepcopy(held.test.values)
        newfn.body=[n for n in newfn.body if not(isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and ast.unparse(n.value.func)=='_require_closed_obligations')]
        assert dump(reverted)==dump(a)
        proof.update(new_definitions=sorted(added),changed_definitions=['_joined_flat_census'],whole_module_inverse_AST_identical=True,original_eleven_predicates_held=True,classification='Dedicated subtype only for actual pending/unresolved/cash after all first8 current structural/cut predicates pass; identical original message. No debt can pass S9.')
    elif name.endswith('paper_financial_source.py'):
        oldfn=find(a,'NativePaperFinancialSource._observe_reception');newfn=find(reverted,'NativePaperFinancialSource._observe_reception')
        original=next(n for n in ast.walk(oldfn) if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp) and ast.unparse(n.test).startswith('applied and event.execution_type'))
        current=next(n for n in ast.walk(newfn) if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp) and ast.unparse(n.test).startswith('applied and event.execution_type'))
        assert dump(current.test)==dump(original.test)
        assert [dump(n) for n in current.body]==[dump(n) for n in original.body]
        assert len(current.orelse)==1 and isinstance(current.orelse[0],ast.If)
        branch=current.orelse[0]
        assert ast.unparse(branch.test).startswith("applied and event.execution_type != 'TRADE'")
        assert len(branch.body)==1 and isinstance(branch.body[0],ast.Expr)
        call=branch.body[0].value.value
        assert ast.unparse(call.func)=='self._verify_protected_primary_delivery'
        assert [ast.unparse(n) for n in call.args]==['completed','primary.key','machine.publication_id']
        current.orelse=[]
        imports_remove(reverted,'trader_domain.exchange_models','OrderStatus')
        reverted.body=[n for n in reverted.body if not(isinstance(n,ast.ImportFrom) and not n.names)]
        assert dump(reverted)==dump(a)
        for key in ['_verify_protected_primary_delivery','_primary_delivery_query_stage','_open_primary_stage_owned','_read_primary_key_owned','_write_primary_key_owned','finish_primary_stage']:
            assert body(old,find(a,'NativePaperFinancialSource.'+key))==body(new,find(b,'NativePaperFinancialSource.'+key))
        proof.update(changed_definitions=['NativePaperFinancialSource._observe_reception'],whole_module_inverse_AST_identical=True,original_positive_TRADE_protect_query_body_AST_identical=True,existing_owned_query_loan_task_lock_budget_FULL_methods_bytes_held=True,new_branch='Only applied non-TRADE CANCELED/EXPIRED/EXPIRED_IN_MATCH/REJECTED receptions reuse existing retained genuine QUERY + V2 whole-effect completion, before cursor advance and under the original completed.deadline_ns. Initial NEW path unchanged.')
    elif name.endswith('paper_service.py'):
        imports_remove(reverted,'trader.sys.service','paper_recovery')
        cls=find(reverted,'NativePaperServiceRecoveryHeldError');cls.body=copy.deepcopy(find(a,'NativePaperServiceRecoveryHeldError').body)
        oldfn=find(a,'NativePaperService._start');newfn=find(reverted,'NativePaperService._start')
        oldhandler=next(n for n in ast.walk(oldfn) if isinstance(n,ast.ExceptHandler) and ast.unparse(n.type)=='NativePaperFinancialUnavailableError')
        handler=next(n for n in ast.walk(newfn) if isinstance(n,ast.ExceptHandler) and isinstance(n.type,ast.Tuple))
        assert [ast.unparse(n) for n in handler.type.elts]==['NativePaperFinancialUnavailableError','paper_recovery.NativePaperRecoveryHeldError']
        assert 'isinstance(failure, NativePaperFinancialUnavailableError)' in ast.unparse(handler.body[0].test)
        handler.type=copy.deepcopy(oldhandler.type);handler.body[0].test=copy.deepcopy(oldhandler.body[0].test)
        assert dump(reverted)==dump(a)
        proof.update(changed_definitions=['NativePaperService._start','NativePaperServiceRecoveryHeldError docstring'],whole_module_inverse_AST_identical=True,narrow_category='Existing NativeFinancial allowlist unchanged; only new dedicated true-debt subtype joins that known-held handler, same original failure as explicit cause. Generic invalid recovery/cut exceptions remain uncaught. No activation/GENESIS/S9 publication on held.')
    elif name.endswith('test_default_paper_full_path.py'):
        oldfn=find(a,'_actual_ioc_terminal');newfn=find(reverted,'_actual_ioc_terminal')
        kept=[]
        for n in newfn.body:
            if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in {'runtime','repository'} for t in n.targets):continue
            if isinstance(n,ast.Assert) and ast.unparse(n.test)=='runtime is not None':continue
            kept.append(n)
        newfn.body=kept
        oldloop=next(n for n in oldfn.body if isinstance(n,ast.While));newloop=next(n for n in newfn.body if isinstance(n,ast.While))
        idx=next(i for i,n in enumerate(newloop.body) if isinstance(n,ast.If) and ast.unparse(n.test)=="terminal.state.value == 'EXPIRED'")
        oldidx=next(i for i,n in enumerate(oldloop.body) if isinstance(n,ast.If))
        newloop.body[idx:idx+1]=copy.deepcopy(oldloop.body[oldidx:oldidx+2])
        imports_remove(reverted,'trader_domain.clock','NS_PER_S')
        assert dump(reverted)==dump(a)
        old_asserts=Counter(dump(n) for n in ast.walk(a) if isinstance(n,ast.Assert));new_asserts=Counter(dump(n) for n in ast.walk(b) if isinstance(n,ast.Assert))
        assert not old_asserts-new_asserts
        proof.update(changed_definitions=['_actual_ioc_terminal'],whole_module_inverse_AST_identical=True,all_original_assertions_held=sum(old_asserts.values()),original_main_E2E_and_restart_bodies_bytes_held=True,new_subject='Wait for same actual EXPIRED record AND actual empty pending-primary-effects read under public financial admission, with timeout derived solely from remaining original first deadline. Read only; no progress method, cursor ACK or completion supplied by test.')
    else:
        assert old==new
        proof.update(all_original_recovery_and_safety_oracles_bytes_held=True)
    if old!=new:
        patch.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
        inverse.extend(difflib.unified_diff(new.splitlines(True),old.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
    proofs.append(proof)
(OUT/'candidate.patch').write_text(''.join(patch),encoding='utf-8',newline='\n');(OUT/'inverse.patch').write_text(''.join(inverse),encoding='utf-8',newline='\n')
(OUT/'preservation.json').write_text(json.dumps({'base':BASE,'proofs':proofs,'runtime':'UNRUN','required_review':'Root same integrated independent actual-union review'},indent=2)+'\n',encoding='utf-8')

rawpath=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/DIAG-P5-RECOVERY-JOIN-6b71ff-FAILED2-B.stdout.txt')
raw=rawpath.read_bytes();text=raw.decode();matches=re.findall(r'P5_RECOVERY_JOIN_PREDICATE (\{[^\n]+\})',text)
measured=[json.loads(x) for x in matches];assert len(measured)==2
bycase={r['case']:r for r in measured};assert set(bycase)=={'sent','ioc'}
for row in measured:assert row['observer_errors']==0 and row['owned_tool_released'] and len(row['rows'])==1 and row['status']=='OBSERVING_LOCAL_RAISE_LINE'
sent,ioc=bycase['sent']['rows'][0],bycase['ioc']['rows'][0]
assert sent['first_true']=='unresolved_dispatches' and sent['counts']=={'unpublished_scopes':0,'pending_effects':0,'unresolved_dispatches':1,'cash_holds':1}
assert ioc['first_true']=='pending_effects' and ioc['counts']=={'unpublished_scopes':0,'pending_effects':2,'unresolved_dispatches':0,'cash_holds':0}
(OUT/'measured-causes.json').write_text(json.dumps({'measured_source':packet['measured_base'],'raw_stdout':str(rawpath),'stdout_sha256':hashlib.sha256(raw).hexdigest(),'archive_sha256':'7113a142b34b8b58fc32ab7f0bb48a682e4bfa1e245efaa4fe2a1168d8535f80','actual':'RED2/53.66s original failures preserved; observer valid, archived and owned cleanup','rows':measured,'source_derived_effect_producers':'Measured IOC debt count is 2 publications. Actual same zero-fill path emits NEW then EXPIRED. exec_machine._native_step emits VERIFY_ORDER for each original STREAM observation; terminal also commits RELEASE_UNFILLED. V1 whole completion refuses VERIFY_ORDER; PFS previously invoked original QUERY/V2 completion only after positive TRADE protection. The fix wires that existing genuine lifecycle for applied non-new-fill terminal observations. No separate runtime effect-kind dump was made or claimed.','measured_not_a_cause':'Financial cut/publication/revision/audit/book/clock/currentness predicates all false in both actual rows; no Root/clock workaround.'},indent=2)+'\n',encoding='utf-8')

subjects={
    'src/trader/sys/service/paper_financial_source.py':['NativePaperFinancialSource._observe_reception','NativePaperFinancialSource._verify_protected_primary_delivery','NativePaperFinancialSource._primary_delivery_query_stage','NativePaperFinancialSource._read_primary_key_owned','NativePaperFinancialSource.finish_primary_stage'],
    'src/trader/store/repos/paper.py':['PaperRepository._read_native_primary_stage','PaperRepository._publish_native_primary_query','PaperRepository._complete_primary_effects_with_query'],
    'src/trader/store/repos/paper_risk.py':['_primary_effect_discharge','_primary_effect_discharge_v2'],
    'src/trader_domain/exec_machine.py':['_native_step'],
    'src/trader/adapters/paper/venue.py':['PaperVenue._events'],
}
contracts=[]
for name,keys in subjects.items():
    raw=git('show',BASE+':'+name);content=raw.decode();tree=ast.parse(content)
    contracts.append({'path':name,'sha256':hashlib.sha256(raw).hexdigest(),'excerpts':[{'subject':key,'line':find(tree,key).lineno,'end_line':find(tree,key).end_lineno,'source':body(content,find(tree,key))} for key in keys]})
(OUT/'contracts.json').write_text(json.dumps({'base':BASE,'source_contracts':contracts,'actual_query_and_same_FULL':'Terminal SENT keys with VERIFY_ORDER debt are selected by _read_native_primary_stage. The original source executes owned PaperVenue order_by_client_id through the retained receiver loan and original horizon, then _publish_native_primary_query publishes that actual result and _complete_primary_effects_with_query in the same original FULL before accounting/install. The completion verifier discharges both older observations only from real subsequent verified QUERY data. Existing entire machinery unchanged.'},indent=2)+'\n',encoding='utf-8')
(OUT/'lesson.txt').write_text('Actual recovery join failure must be measured per predicate. Here SENT had unresolved1/cash1 and correctly remained held; classify only that dedicated actual-debt category for the service while preserving its cause and keeping all malformed/current-cut refusals. IOC had pending2 and all cut/clock/currentness checks valid: original NEW and zero-fill terminal STREAM observations owed VERIFY_ORDER; V1 refuses to fabricate completion, while genuine QUERY/V2 completion was wired only after positive TRADE. Connect the existing retained QUERY/FULL lifecycle for applied non-new-fill terminal PRIMARY events, before cursor advancement and within original operation deadline. E2E must await both terminal order and real whole-debt closure under original first deadline before taking restart snapshots. Never clear/filter debt or infer closure from EXPIRED alone.\n',encoding='utf-8')
ruff1=json.loads((OUT/'static01/ruff.json').read_text(encoding='utf-8'));ruff2=json.loads((OUT/'static02/ruff.json').read_text(encoding='utf-8'));mypy=json.loads((OUT/'static02/result.json').read_text(encoding='utf-8'))
ruff={r['path']:r for r in ruff1};ruff.update({r['path']:r for r in ruff2})
assert mypy['exit']==0 and not mypy['uncovered_changed_inputs']
for proof in proofs:
    if proof['changed']:assert ruff[proof['path']]['ruff_exit']==0 and ruff[proof['path']]['candidate_sha256']==proof['candidate_sha256']
files={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.rglob('*')) if p.is_file() and p.name!='manifest.json'}
manifest={'status':'FROZEN_CACHE_SOURCE3_FIXTURE1_STATIC_GREEN_RUNTIME_UNRUN','base':BASE,'measured_base':packet['measured_base'],'claim':packet['claim'],'proposed_paths':[p['path'] for p in proofs if p['changed']],'proofs':proofs,'static':'Ruff4 PASS, strict Mypy4 PASS; two measured complexity findings fixed by cohesive debt helper and narrow tuple catch, no nosec/noqa/broader error suppression. Unchanged PFS/fixture Ruff reused.','runtime':'UNRUN. Root owns same integrated review, exact failed2 genuine regression, affected importer gates and native/full phase obligations. Do not replay unchanged CREATED/peer/92 planner/Store controls without changed input.','diagnostic':'Never merge temporary probe; immutable diagnostic-v1 is evidence only.','patch_sha256':hashlib.sha256((OUT/'candidate.patch').read_bytes()).hexdigest(),'inverse_sha256':hashlib.sha256((OUT/'inverse.patch').read_bytes()).hexdigest(),'files':files}
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'manifest':str(OUT/'manifest.json'),'sha256':hashlib.sha256((OUT/'manifest.json').read_bytes()).hexdigest(),'files':len(files),'patch_sha256':manifest['patch_sha256'],'proofs':proofs},indent=2))
