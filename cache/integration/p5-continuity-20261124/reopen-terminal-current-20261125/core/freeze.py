from pathlib import Path
import ast
from collections import Counter
import copy
import difflib
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='b5ca93a31c0249d96d196c17d74c89c1da0955a8'
packet=json.loads((OUT/'candidates.json').read_text(encoding='utf-8'))

def git(*args):
    return subprocess.run(['git','-C',str(ROOT),*args],capture_output=True,check=True).stdout

def dump(n):
    return ast.dump(n,include_attributes=False)

def defs(text):
    return {n.name:n for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}

def body(text,node):
    start=min([node.lineno]+[n.lineno for n in getattr(node,'decorator_list',[])])
    return ''.join(text.splitlines(keepends=True)[start-1:node.end_lineno])

def calls(node):
    return [ast.unparse(n.func) for n in ast.walk(node) if isinstance(n,ast.Call)]

proofs=[];patch=[];inverse=[]
for row in packet['files']:
    name=row['path'];raw=git('show',BASE+':'+name)
    old=(OUT/'before'/name).read_text(encoding='utf-8');new=(OUT/'candidate'/name).read_text(encoding='utf-8')
    assert raw==old.encode() and hashlib.sha256(raw).hexdigest()==row['before_sha256']
    a,b=defs(old),defs(new)
    proof={'path':name,'before_sha256':row['before_sha256'],'candidate_sha256':hashlib.sha256(new.encode()).hexdigest()}
    if name.endswith('test_default_paper_execution.py'):
        changed={'_leave_original_restart_row','_resume_original_service_files','test_original_service_recovers_same_file_created_and_holds_sent_before_s9'}
        added={'_reopened_recovery_service'}
        assert set(b)==set(a)|added
        for key in a:
            if key not in changed:
                assert body(old,a[key])==body(new,b[key]),key
        assert body(old,a['_unstarted_recovery_service'])==body(new,b['_unstarted_recovery_service'])
        old_assertions=Counter(dump(n) for n in ast.walk(ast.parse(old)) if isinstance(n,ast.Assert))
        new_assertions=Counter(dump(n) for n in ast.walk(ast.parse(new)) if isinstance(n,ast.Assert))
        assert not old_assertions-new_assertions
        # Inverse the three actual Settings/file identity captures and their saved DATA.
        key='_leave_original_restart_row';n=copy.deepcopy(b[key]);inner=n.body[1].body
        captures=[i for i,v in enumerate(inner) if isinstance(v,ast.Assign) and any(isinstance(t,ast.Name) and t.id in {'settings','directory','files'} for t in v.targets)]
        assert len(captures)==3
        for i in reversed(captures):inner.pop(i)
        update=next(v.value for v in inner if isinstance(v,ast.Expr) and isinstance(v.value,ast.Call) and ast.unparse(v.value.func)=='saved.update')
        assert {'settings','database_ids'}<=set(k.arg for k in update.keywords)
        update.keywords=[k for k in update.keywords if k.arg not in {'settings','database_ids'}]
        assert dump(n)==dump(a[key])
        key='_resume_original_service_files';n=copy.deepcopy(b[key]);n.args=copy.deepcopy(a[key].args)
        context=next(v for v in ast.walk(n) if isinstance(v,ast.Call) and ast.unparse(v.func)=='_reopened_recovery_service')
        context.func.id='_unstarted_recovery_service';context.args[0].id='directory'
        assert dump(n)==dump(a[key])
        new_helper_calls=calls(b['_reopened_recovery_service'])
        assert 'settings_at' not in new_helper_calls and 'build_settings' not in new_helper_calls and '_offloop_actual_core' not in new_helper_calls
        proof.update(changed_definitions=sorted(changed),new_definitions=sorted(added),all_original_assertions_held=sum(old_assertions.values()),all_other_original_definitions_bytes_held=True,fresh_constructor_bytes_held=True,leave_inverse_AST_identical=True,resume_inverse_AST_identical=True,physical_reopen='Original Settings retained before old physical cleanup; new real rig/clock and ExecutionStoreRuntime outside asyncio; open_writer on same configured data_path, matching core.db/paper.db device+inode, no new settings paths/config seed/SQLite replacement. Original original recovery assertions unchanged.')
    else:
        changed={'test_default_paper_ioc_expiry_restores_same_physical_terminal_state'}
        added={'_actual_ioc_terminal','_assert_actual_ioc_terminal_saved'}
        assert set(b)==set(a)|added
        for key in a:
            if key not in changed:assert body(old,a[key])==body(new,b[key]),key
        # The original E2E body is exact after inverse of the initial-ACK correction
        # and the two added actual terminal read/proof calls. No original exit row is lost.
        key=next(iter(changed));n=copy.deepcopy(b[key])
        class Revert(ast.NodeTransformer):
            changed_ack=0
            removed_wait=0
            removed_saved=0
            def visit_Assert(self,item):
                if ast.unparse(item.test)=="report.order_state.value == 'ACKED'":
                    self.changed_ack+=1
                    item.test.comparators[0].value='EXPIRED'
                return self.generic_visit(item)
            def visit_Assign(self,item):
                if isinstance(item.value,ast.Await) and isinstance(item.value.value,ast.Call) and ast.unparse(item.value.value.func)=='_actual_ioc_terminal':
                    self.removed_wait+=1
                    assert ast.unparse(item.value.value.args[-1])=='deadline'
                    return None
                return self.generic_visit(item)
            def visit_Expr(self,item):
                if isinstance(item.value,ast.Call) and ast.unparse(item.value.func)=='_assert_actual_ioc_terminal_saved':
                    self.removed_saved+=1
                    return None
                return self.generic_visit(item)
        reversal=Revert();n=reversal.visit(n)
        assert reversal.changed_ack==reversal.removed_wait==reversal.removed_saved==1
        assert dump(n)==dump(a[key])
        wait=b['_actual_ioc_terminal'];actual_calls=calls(wait)
        allowed={'DispatchKey','DispatchPurpose','execution._records.order','clock.monotonic_ns','asyncio.sleep'}
        assert set(actual_calls)<=allowed
        assert not any(isinstance(v,(ast.Try,ast.Raise)) for v in ast.walk(wait))
        assert all(isinstance(v.value,ast.Call) and ast.unparse(v.value.func)=='asyncio.sleep' for v in ast.walk(wait) if isinstance(v,ast.Await))
        assigned={t.id for v in ast.walk(wait) if isinstance(v,ast.Assign) for t in v.targets if isinstance(t,ast.Name)}
        assert 'deadline_ns' not in assigned and 'deadline' not in assigned
        proof.update(changed_definitions=sorted(changed),new_definitions=sorted(added),all_other_original_definitions_bytes_held=True,original_E2E_body_inverse_AST_identical=True,original_restart_helper_bytes_held=True,original_report_assertion_subject_change='report snapshot EXPIRED changes to explicit initial ACKED; exact EXPIRED oracle retained against same actual PRIMARY/client/order durable record and PaperSaved, then original financial+machine restart equality.',readonly_wait_calls=actual_calls,no_private_driven_progress_or_deadline_renewal=True,terminal_physical_proof='Same client/order ID and PRIMARY key; exact EXPIRED; zero cumulative quantity, zero real CoreOrder/engine/transition fills; actual financial history and original restart machine/financial equality.')
    patch.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
    inverse.extend(difflib.unified_diff(new.splitlines(True),old.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
    proofs.append(proof)
(OUT/'candidate.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
(OUT/'inverse.patch').write_text(''.join(inverse),encoding='utf-8',newline='\n')
(OUT/'preservation.json').write_text(json.dumps({'base':BASE,'decision':packet['decision'],'proofs':proofs,'product_edits':[],'runtime':'UNRUN','planner92':'All 92 actual prior planner passes reused unchanged; no author rerun'},indent=2)+'\n',encoding='utf-8')

subjects={
    'tests/unit/service/test_app.py':['settings_at'],
    'tests/unit/service/test_paper_profiles.py':['_core'],
    'tests/unit/service/test_native_paper_financial_source.py':['actual_core'],
    'tests/unit/service/test_native_paper_service.py':['test_default_service_restores_actual_completed_not_sent_from_same_physical_database'],
    'src/trader/store/settings.py':['core_database_settings'],
    'src/trader/store/migrate.py':['paper_database_settings'],
    'src/trader_domain/venue_core.py':['VenueCore.accept','VenueCore.advance','VenueCore._execute'],
    'src/trader/adapters/paper/venue.py':['PaperVenue._prepare','PaperVenue._response','PaperVenue.submit_order'],
    'src/trader/execution/engine.py':['ExecutionReport','ExecEngine._observed'],
    'src/trader/sys/service/paper_execution.py':['NativePaperExecution._read_events','NativePaperExecution._market_events','NativePaperExecution._observe_market'],
    'src/trader/sys/service/paper_financial_source.py':['NativePaperFinancialSource.refresh_market','NativePaperFinancialSource._run_market','NativePaperFinancialSource._complete_primary_observed'],
    'src/trader/sys/service/paper_order_records.py':['NativePaperOrderRecords.order','_snapshot'],
}
contracts=[]
for name,keys in subjects.items():
    raw=git('show',BASE+':'+name);text=raw.decode();tree=ast.parse(text);excerpts=[]
    for key in keys:
        nodes=tree.body
        for part in key.split('.'):
            node=next(n for n in nodes if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part)
            nodes=node.body
        excerpts.append({'subject':key,'line':node.lineno,'end_line':node.end_lineno,'source':body(text,node)})
    contracts.append({'path':name,'before_sha256':hashlib.sha256(raw).hexdigest(),'excerpts':excerpts})
(OUT/'contracts.json').write_text(json.dumps({'base':BASE,'evidence':contracts,'measured_cause':{'recovery':'Fresh settings_at is intentionally exclusive and mkdir refuses existing data_dir. Actual reopen must retain Settings and open the existing Store, never regenerate bootstrap/dirs or reseed config.','IOC':'VenueCore.accept sets ready_ns=now+actual plan RTT; immediate advance skips until readiness. PaperVenue commits NEW snapshot and later waits RTT but returns the saved reply JSON. Initial ACKED report is correct. Existing automatic native Hub lifecycle advances actual order on subsequent public-market observations and PFS completes real primary observations. Fixture waits readonly within its original first deadline; no product or forced-progress change.'}},indent=2)+'\n',encoding='utf-8')
(OUT/'lesson.txt').write_text('Do not use fresh settings_at/actual_core to reopen an existing native database: retain the actual compiled Settings, close the original physical owners, create a new original Store on the same data path outside asyncio, and prove the same Core/PAPER files before original recovery. A keyless Paper submit can correctly return its durably committed initial ACK before actual RTT readiness; terminal acceptance must await the original automatic public-market receiver and assert the same durable order EXPIRED with zero fills before the original first deadline, then compare financial/machine state after restart. Never make fresh mkdir globally exist_ok, replace an ACK snapshot with an invented terminal, privately advance matching, renew the deadline, or weaken terminal/recovery assertions.\n',encoding='utf-8')
ruff=json.loads((OUT/'static05/result.json').read_text(encoding='utf-8'))
mypy=json.loads((OUT/'mypy05/result.json').read_text(encoding='utf-8'))
assert all(r['ruff_exit']==0 for r in ruff) and mypy['exit']==0 and not mypy['uncovered_changed_inputs']
assert all(r['candidate_sha256']==next(p['candidate_sha256'] for p in proofs if p['path']==r['path']) for r in ruff)
files={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.rglob('*')) if p.is_file() and p.name!='manifest.json'}
manifest={'status':'FROZEN_CACHE_TEST2_STATIC_GREEN_RUNTIME_UNRUN','base':BASE,'decision':packet['decision'],'proposed_paths':[p['path'] for p in proofs],'proofs':proofs,'product_edits':[],'static':'Ruff2 and strict Mypy2 PASS; actual style/import/typing failures preserved and repaired, no successful unchanged runtime replay. Existing baseline contexts pinned; unrelated paths absent at baseline recorded.','runtime':'UNRUN. Root owns exact changed3 causal run and later required official scopes; original actual92 planner passes reused. All full phase/review/merge/deploy status remains Root-owned.','patch_sha256':hashlib.sha256((OUT/'candidate.patch').read_bytes()).hexdigest(),'inverse_sha256':hashlib.sha256((OUT/'inverse.patch').read_bytes()).hexdigest(),'files':files}
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(OUT/'manifest.json'),'sha256':hashlib.sha256((OUT/'manifest.json').read_bytes()).hexdigest(),'frozen_files':len(files),'patch_sha256':manifest['patch_sha256'],'proofs':proofs},indent=2))
