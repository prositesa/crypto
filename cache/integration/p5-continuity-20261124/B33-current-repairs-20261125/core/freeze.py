"""Freeze exact six-test B33 repair proposals and contract/byte proof, no runtime."""
from pathlib import Path
import ast
import copy
import datetime
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
author=json.loads((OUT/'AUTHORING.json').read_text(encoding='utf-8'))
BASE=author['base'];paths=author['paths']
static=json.loads((OUT/'static-02/results.json').read_text(encoding='utf-8'))
assert static['mypy']==0 and static['owned_fresh_cache_removed']
SUMMARY=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/tool-selected-current/P5-INVALIDATION-c1af57-B/terminal-summary.json')
STDOUT=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/P5-INVALIDATION-c1af57-B.stdout.txt')
measured=json.loads(SUMMARY.read_text(encoding='utf-8'))
failures=measured['steps']['pytest-B']['report']['failures']
assert len(failures)==8

def sha(data):return hashlib.sha256(data).hexdigest()
def dump(node):return ast.dump(node,include_attributes=False)
def write(name,data):(OUT/name).write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
def seg(text,node):
    lines=text.splitlines(keepends=True)
    start=min([node.lineno]+[d.lineno for d in getattr(node,'decorator_list',[])])-1
    return ''.join(lines[start:node.end_lineno])
def fn(tree,name):
    found=[n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name]
    assert len(found)==1,name
    return found[0]
def nonfunction_shape(text,tree,allowed):
    result=[]
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in allowed for t in node.targets):continue
        if isinstance(node,(ast.Import,ast.ImportFrom)) and 'imports' in allowed:continue
        result.append(seg(text,node))
    return result

forward=[];inverse=[];proof={}
for relative in paths:
    before=(OUT/'before'/relative).read_bytes();after=(OUT/'candidate'/relative).read_bytes()
    assert before==subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    assert (ROOT/relative).read_bytes()==before
    assert static['files'][relative]=={'sha256':sha(after),'ast':0,'ruff':0,'format':0}
    old,new=before.decode(),after.decode();ot,nt=ast.parse(old),ast.parse(new)
    allowed=set(author['changes'][relative]['scopes'])
    held=[]
    for node in ot.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name not in allowed:
            other=fn(nt,node.name)
            assert seg(old,node)==seg(new,other)
            held.append(node.name)
    assert nonfunction_shape(old,ot,allowed)==nonfunction_shape(new,nt,allowed)
    row={'before_sha256':sha(before),'candidate_sha256':sha(after),'held_functions_byte_exact':held,
         'other_top_level_nodes_byte_exact':True,'scopes':sorted(allowed),'tracked_bytes_unchanged':True}
    if relative.endswith('test_native_paper_service.py'):
        name='test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph'
        original=fn(ot,name);changed=copy.deepcopy(fn(nt,name))
        literals=[n for n in ast.walk(changed) if isinstance(n,ast.Constant) and n.value=='load_native_flat_financial_source']
        assert len(literals)==1
        literals[0].value='load'
        assert dump(original)==dump(changed)
        row['only_function_delta']='one independent expected callback-name literal; ordering/open-once/thread and all real assertions exact'
    elif relative.endswith('test_native_paper_contract_prices.py'):
        name='test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'
        original=fn(ot,name);changed=copy.deepcopy(fn(nt,name))
        target=[n for n in ast.walk(changed) if isinstance(n,ast.Name) and n.id=='_series_pass_keeps_the_served_price']
        assert len(target)==1
        target[0].id='_series_pass_unbinds_the_served_price'
        assert dump(original)==dump(changed)
        old_helper,new_helper=fn(ot,'_series_pass_unbinds_the_served_price'),fn(nt,'_series_pass_keeps_the_served_price')
        old_end=next(i for i,n in enumerate(old_helper.body) if isinstance(n,ast.Assert) and ast.unparse(n.test)=='installed is held[0]')
        assert [dump(n) for n in old_helper.body[1:old_end]]==[dump(n) for n in new_helper.body[1:old_end]]
        row['original_whole_lifecycle_test_AST_held_except_helper_rename']=True
        row['helper_original_peer_schedule_wait_deadline_and_captures_AST_exact']=True
        row['new_oracle']='exact scalar/time/Decimal text and retained actual serving connection/generation/frame sequence; latest serves unchanged old scalar and receipt'
    elif relative.endswith('test_native_paper_system_journal.py'):
        name='test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history'
        original=fn(ot,name);changed=copy.deepcopy(fn(nt,name))
        outer_with=next(n for n in changed.body if isinstance(n,ast.With))
        new_assignment=[n for n in outer_with.body if isinstance(n,ast.Assign) and any(isinstance(c,ast.Call) and isinstance(c.func,ast.Name) and c.func.id=='_census_after_required_startup_grade' for c in ast.walk(n))]
        assert len(new_assignment)==1
        outer_with.body.remove(new_assignment[0])
        assert dump(original)==dump(changed)
        for nested in ('commit_setting','restore'):
            assert seg(old,fn(original,nested))==seg(new,fn(fn(nt,name),nested))
        helper=fn(nt,'_census_after_required_startup_grade')
        sql=[n.value for n in ast.walk(helper) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith('SELECT ')]
        for expected in ('SELECT seq,kind,event_id,audit_seq FROM event_outbox ORDER BY seq','SELECT * FROM paper_order','SELECT * FROM paper_fill'):
            assert expected in sql
        assert len(sql)==5
        assert all(statement.startswith('SELECT ') for statement in sql)
        assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='grade' for n in ast.walk(helper))
        assert 'old_head.sequence + 1' not in ast.unparse(helper)
        row['entire_original_case_AST_exact_except_one_pre_replay_baseline_assignment']=True
        row['commit_and_restore_nested_bodies_byte_exact_including_entire_census_equality']=True
        row['new_oracle']='full AuditLog.verify+old head/hash anchor; exactly the real required startup-grade row/context/payload/link; old outbox/order/fill exact; entire fresh pre-replay census compared after restore'
        row['no_SQL_mutation_no_grade_remeasurement_no_baseline_plus_one_pin']=True
    proof[relative]=row
    forward.extend(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+relative,tofile='b/'+relative))
    inverse.extend(difflib.unified_diff(new.splitlines(keepends=True),old.splitlines(keepends=True),fromfile='a/'+relative,tofile='b/'+relative))
(OUT/'B33_CURRENT_TEST_REPAIRS.patch').write_text(''.join(forward),encoding='utf-8',newline='')
(OUT/'B33_CURRENT_TEST_REPAIRS.inverse.patch').write_text(''.join(inverse),encoding='utf-8',newline='')
replay=OUT/'inverse-proof';replay.mkdir(exist_ok=False)
for relative in paths:
    target=replay/relative;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes((OUT/'before'/relative).read_bytes())
for patch_name,prefix in (('B33_CURRENT_TEST_REPAIRS.patch','candidate'),('B33_CURRENT_TEST_REPAIRS.inverse.patch','before')):
    command=['git','apply','--directory='+replay.relative_to(ROOT).as_posix(),str(OUT/patch_name)]
    for check_only in (True,False):
        done=subprocess.run([*command[:2],'--check',*command[2:]] if check_only else command,cwd=ROOT,capture_output=True)
        assert done.returncode==0,done.stderr
    for relative in paths:assert (replay/relative).read_bytes()==(OUT/prefix/relative).read_bytes()
write('DELTA-PROOF.json',{'files':proof,'forward_inverse_actually_applied_only_own_cache_all_original_bytes_restored':True,'runtime':False})

contracts={
 'src/trader/risk/market_source.py':['OwnedMarketController._publish'],
 'src/trader_domain/market_source.py':['OwnedContractPrice','_kept_contract_price','_copy_series_pass'],
 'src/trader/sys/service/paper_contract_prices.py':['NativePaperContractPrices.latest','_price_scope'],
 'src/trader/marketdata/candle_store.py':['CandleStore._contract_published','_issued_contract_row'],
 'src/trader/store/runtime.py':['ExecutionStoreRuntime.open_paper'],
 'src/trader/store/audit_db.py':['AuditContext','AuditHead','AuditLog.append_pending','AuditLog.verify'],
 'src/trader/store/grade.py':['SqliteGradeRecord'],
}
def named_nodes(body,prefix=''):
    for node in body:
        if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            name=prefix+node.name;yield name,node
            if isinstance(node,ast.ClassDef):yield from named_nodes(node.body,name+'.')
inventory={}
for relative,names in contracts.items():
    raw=subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    assert (ROOT/relative).read_bytes()==raw
    text=raw.decode();tree=ast.parse(text)
    selected={name:{'line':node.lineno,'end_line':node.end_lineno,'sha256':sha(seg(text,node).encode()),'source':seg(text,node)} for name,node in named_nodes(tree.body) if name in names}
    assert len(selected)==len(names),(relative,set(names)-set(selected))
    inventory[relative]={'base_sha256':sha(raw),'current_unchanged':True,'selected':selected}
write('READ-CONTRACTS.json',inventory)
original_census=subprocess.check_output(['git','show',f'{BASE}:tests/unit/service/test_native_paper_initial_state.py'],cwd=ROOT).decode()
node=fn(ast.parse(original_census),'physical_census')
write('CENSUS-BOUNDARY-PROOF.json',{'root_decision':'D-P5-READONLY-CENSUS-AFTER-STARTUP-GRADE-20261125',
 'original_census_source':seg(original_census,node),
 'observed_original_delta':'AuditHead16->17/hash changed; all12 event_outbox rows identical, paper_order/fill empty and identical. Actual startup row action was not dumped by original failure.',
 'source_boundary':'_same_actual_sqlite_store closes oldStore, then actual ExecutionStoreRuntime.open_paper synchronously appends SQLITE_STARTUP_GRADE before yielding reopened inputs. Old census was after old teardown but before that next genuine Writer startup.',
 'new_boundary':'new helper runs on reopened paper Writer BEFORE _reopen_actual_economic_case/load/replay; verifies original audit anchor/full valid chain and actual strict startup-grade record, unchanged outbox/order/fill. Entire exact fresh census, including new AuditHead, stays the unchanged readonly restore assertion.',
 'new_runtime_proof':'UNRUN. Prepared assertions must prove the actual action/context/payload/link at official Root runtime, not inferred as +1.',
 'all_original_money_root_machine_unknown_and_source_read_refusal_assertions_held':True,
 'unexpected_audit_actions_still_fail':True,'production_SQLITE_STARTUP_GRADE_unchanged':True})
product_c1af=subprocess.check_output(['git','show','c1af5771692a2ef5ea03490a730bac4b40369749:src/trader/risk/market_source.py'],cwd=ROOT)
assert product_c1af==subprocess.check_output(['git','show',f'{BASE}:src/trader/risk/market_source.py'],cwd=ROOT)
write('COUNT-DELTA-PROOF.json',{'measured_source':'c1af5771692a2ef5ea03490a730bac4b40369749','actual_report':{'top':{'typed':12,'constructor':1,'hash':1,'starts':146},'three_mark_rows':{'typed':36,'constructor':3,'hash':3,'starts':430}},
 'independent_expected_literals':{'TOP_STARTS':146,'MARK_STARTS':430},
 'historical_literals':{'TOP_STARTS':145,'MARK_STARTS':427},
 'derivation':'_publish invalidates_instruments checks INSTRUMENT and then any(type(patch) is _InvalidationUpdate for patch in delta.updates). Each normal applied top/mark completes one instrument row; this adds exactly one generator PY_START per row. Thus1 top gains1 start,3 applied marks gain3; all measured type/constructor/hash counts held.',
 'c1af_and_current_publish_source_bytes_equal':True,'isolated_timing_gain':'NOT_CLAIMED','no_real_guard_changed':True})
classification=[]
for case in failures:
    identity=case['id']
    if 'market_source_event_cost' in identity:kind='EXACT_MEASURED_ONE_GENERATOR_PER_ROW_COUNT_UPDATE'
    elif 'test_binance_capabilities' in identity or 'test_native_store_operating' in identity:kind='RETIRED_CANCELLED_IN_PROCESS_FORGERY'
    elif 'contract_prices' in identity:kind='SCALAR_AND_REAL_STREAM_LINEAGE_ORACLE_FOLLOWS_EXISTING_KEEP_CONTRACT'
    elif 'paper_service' in identity:kind='INDEPENDENT_ACTUAL_FACTORY_NAME_LITERAL_ORDERING_HELD'
    else:kind='REAL_READONLY_ORACLE_PRESERVED_AFTER_PROVEN_REQUIRED_WRITER_STARTUP_AUDIT'
    classification.append({'id':identity,'original_fingerprint':case['fingerprint'],'classification':kind,'candidate_runtime':'UNRUN'})
write('ASSERTION-CLASSIFICATION.json',{'reported8':classification,'additional_previously_GREEN_cancelled_cases':[
 'tests/unit/service/test_binance_capabilities.py::test_plan_original_held_result_cannot_be_borrowed_by_equal_or_replaced_data[approval-copy]',
 'tests/unit/service/test_binance_capabilities.py::test_plan_original_held_result_cannot_be_borrowed_by_equal_or_replaced_data[result-after-await]'],
 'cancellation_authority':'SIMPLIFY-SELF-TAMPER-FENCES-20261119 +shared simplification baseline; Root explicitly required all4 Binance cases and one Store private slot replacement',
 'real_foreign_tasks_Store_clock_SQL_health_external_deadline_and_money_controls':'all unaffected functions byte-held; no blanket failure exemption',
 'remaining_real_product_gap':'NONE established in these8. Startup grading is intentional; fresh full readonly oracle and actual audit-tail proof remain runtime obligations, not a pass.',
 'phase_acceptance':False})
shutil.copyfile(SUMMARY,OUT/'ORIGINAL-TERMINAL-SUMMARY.json')
shutil.copyfile(STDOUT,OUT/'ORIGINAL-STDOUT.txt')
write('EVIDENCE-PINS.json',{'original_archive_sha256':'4b87c073653c9b3040713693f13abf7904ce150c85ac5b29fda2e8ada6c28edb','summary_sha256':sha(SUMMARY.read_bytes()),'stdout_sha256':sha(STDOUT.read_bytes()),'original_outcomes':{'passed':6402,'failed':8},'original_pytest_seconds':1796.2,'no_new_runtime':True})
write('STATIC-ATTEMPTS.json',{'static01':'AST/Ruff/format/strict Mypy6 GREEN; source contract self-read then removed one unnecessary host UTC ordering assertion from the newly added helper (no product guarantee of monotonic UTC).','static02':'unchanged5 lint/format reused by exact SHA; changed Journal helper lint/format and strict Mypy6 GREEN; all original assertions held, no product/runtime.','fresh_mypy_caches_removed':True})
write('SYNC-START.json',{'one_normal_session':81973,'exit':1,'result':'LOCK_HELD','retry_override_break':False})
(OUT/'LESSON.txt').write_text('A physical readonly recovery oracle starts after required real Writer startup effects and before the readonly load; prove the exact permitted startup audit/context/link and old durable prefix, then compare the entire fresh census. Never patch a raw audit-count difference to +1 or ignore SQL/head fields. A series pass carrying an unchanged scalar without provenance does not revoke its real serving lineage; assert scalar types, Decimal text and all actual stream metadata/receipt fields, not DTO pointer identity. Source-based deterministic call pins account for exactly one changed generator per instrument row while keeping type/copy/hash assertions. Retire the whole cancelled internal-forgery subject, including previously passing parameters; keep real foreign/external/currentness controls.\n',encoding='utf-8')
members=[]
for prefix in ('before','candidate','static-01','static-02'):
    members.extend(p for p in (OUT/prefix).rglob('*') if p.is_file())
members.extend(OUT/name for name in ('AUTHORING.json','DELTA-PROOF.json','READ-CONTRACTS.json','CENSUS-BOUNDARY-PROOF.json','COUNT-DELTA-PROOF.json','ASSERTION-CLASSIFICATION.json','ORIGINAL-TERMINAL-SUMMARY.json','ORIGINAL-STDOUT.txt','EVIDENCE-PINS.json','STATIC-ATTEMPTS.json','SYNC-START.json','LESSON.txt','B33_CURRENT_TEST_REPAIRS.patch','B33_CURRENT_TEST_REPAIRS.inverse.patch','build.py','prepare.py','freeze.py'))
inventory={p.relative_to(OUT).as_posix():{'size':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in sorted(members)}
write('MANIFEST.json',{'base':BASE,'frozen_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'root_head_at_freeze':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'paths':paths,'path_count':6,'scope':'CACHE_TEST_PROPOSALS_ONLY_NO_TRACKED_PRODUCT_OR_RUNTIME_EDITS','members':inventory})
members.append(OUT/'MANIFEST.json')
archive=OUT/'B33-CURRENT-TEST-REPAIRS.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in members:z.write(path,path.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==len(members)
    for path in members:assert z.read(path.relative_to(OUT).as_posix())==path.read_bytes()
delivery={'manifest_sha256':sha((OUT/'MANIFEST.json').read_bytes()),'patch_sha256':sha((OUT/'B33_CURRENT_TEST_REPAIRS.patch').read_bytes()),'inverse_sha256':sha((OUT/'B33_CURRENT_TEST_REPAIRS.inverse.patch').read_bytes()),'archive_sha256':sha(archive.read_bytes()),'archive_members':len(members),'CRC_and_all_member_bytes_verified':True,'test_paths':6,'AST_Ruff_format_strict_Mypy':{'files':6,'exit':0},'tracked_source_unchanged':True,'runtime':'UNRUN','remaining_real_product_gap':'NONE established; strict actual startup-grade/entire readonly census proof still requires Root runtime','original_sql_and_financial_assertions_held':True}
write('DELIVERY.json',delivery)
print(json.dumps(delivery))
