from pathlib import Path
import datetime,difflib,hashlib,json
E=Path(__file__).parent
files=('src/trader/risk/native_paper.py','src/trader/store/repos/paper.py','tests/unit/service/test_native_paper_query_lifecycle.py')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(n):return json.loads((E/n).read_text(encoding='utf-8'))
def write(n,v):
 p=E/n;assert not p.exists(),n;p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
expected={p:sha(E/'candidate'/p)for p in files};result=load('MYPY5_RESULT.json');start=load('MYPY5_START.json')
assert result['exit']==0 and result['identity_qualified'] is True
assert start['candidate_before']==result['candidate_after']==expected
assert start['context_before']==result['context_after'] and len(result['context_after'])==2085
physical=load('MYPY5_PHYSICAL_CONTEXT_PREFLIGHT.json');assert physical['head_from_metadata']=='abcd9d21528cb0d9dd2a666d4c29d59a6c9f8d72'
assert all(result['context_after'][p]==v for p,v in physical['new2_original_test_hashes'].items())
review_path=E/'independent-integrated-review-r13-v1/INDEPENDENT_INTEGRATED_SOURCE_REVIEW.json';review=json.loads(review_path.read_text(encoding='utf-8'))
assert review['reviewed_files']==expected and review['open_source_findings']==0
# Reuse only configured check/format receipts matching EXACT final bytes.
static=[]
for logical,receipt in ((files[0],'SOURCE_STATIC2.json'),(files[1],'SOURCE_STATIC5.json'),(files[2],'TEST_STATIC2.json')):
 rows=[v for v in load(receipt)if v['file']==logical and v['action']in('check','format_check')]
 assert len(rows)==2 and all(v['exit']==0 and v['source_sha256']==expected[logical]for v in rows)
 static.append({'logical':logical,'receipt':receipt,'receipt_sha256':sha(E/receipt),'actions':['check','format_check'],'exit':0,'source_sha256':expected[logical]})
proof=load('SOURCE_PROJECTION_R2.json');assert all(v['after_sha256']==expected[p]for p,v in proof['pins'].items())
target=load('TARGET_HYG_AST_PROOF.json');assert len(target['removed'])==1 and not target['added']
assert all(target['source_pins'][p]['candidate']==expected[p]for p in files[:2])
manifest={}
for logical in files:
 p=E/'delivery-r13-r3'/logical;p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists();p.write_bytes((E/'candidate'/logical).read_bytes())
 manifest[logical]={'before_sha256':sha(E/'original'/logical),'sha256':sha(p),'bytes':p.stat().st_size}
patch=''.join(''.join(difflib.unified_diff((E/'original'/p).read_text(encoding='utf-8').splitlines(keepends=True),(E/'candidate'/p).read_text(encoding='utf-8').splitlines(keepends=True),fromfile='a/'+p,tofile='b/'+p))for p in files)
(E/'QUERY_PRIVATE_REGISTRY_FINAL.patch').write_text(patch,encoding='utf-8')
# Keep earlier current ledger exact, then replace its now-superseded current typing status.
p=E/'ACTION_LEDGER.json';(E/'ACTION_LEDGER_THROUGH_MYPY4_START.json').write_bytes(p.read_bytes());ledger=load('ACTION_LEDGER.json')
for row in ledger['actions']:
 if row['action']=='Final Mypy4 started after independent owner FREE confirmations':row['result']='TERMINAL RED1 identityTRUE094f1deb; typedalias fixes unionattr, duplicate exact typecheck becomes statically alwaysfalse. Old R4/delivery-r13-r2 preserved unchanged/unqualified typing.'
ledger['actions'].extend([
 {'action':'Root ordered Mypy5 hold during physical diagnostic2 integration','result':'No job launched during hold. Root supplied abcd9d21/tree001d; original source3 beforepins unchanged7c/f8/d815; new2 actual74b/44e fullhashes verified in MYPY5_PHYSICAL_CONTEXT_PREFLIGHT'},
 {'action':'Fix only standalone original function-kind guard before typedalias','result':'Storee580; exact original RepositoryError; no duplicate check/cast/new call/weakening. One exact-string preparation assertion failed before source write/dependent checks due expected Ruff linebreak; retained GUARD_ORDER_PREPARATION_FAILURE1 +firstscript.'},
 {'action':'Final configured static/body proofs','result':'Native94e4 sourceSTATIC2, Storee580 sourceSTATIC5, testa93b TESTSTATIC2 all AST/compile/Ruff/format PASS; complete native+Store RAW inverse and old testprefix unchanged apart CellType import. All firstfailed artifacts retained.'},
 {'action':'Final actual Mypy5','result':'PASS3 exit0 identityTRUE/full2085 before-after unchanged on actual abcd/001d, receiptf5326dcd. No context/source input edits during check; canonical slot released/notified all owners.'},
 {'action':'Independent final integrated source review +narrow final order delta','result':'Final exact94e4/e580/a93b CLOSED0 sourcefindings; review'+sha(review_path)+'. Type-status historical at review may still say pending; actual Mypy5 separate receipt authoritative. Runtime remainsUNRUN.'},
 {'action':'Freeze final immutable source3 and proof handback','result':'delivery-r13-r3 +SOURCE_FREEZE.json +FINAL_PROOF.json +patchFINAL +SELECTORS. No further source edits; Root owns physical integration/affected Linux controls/gates/merge/release/HANDOFF.'}])
ledger['utc']=datetime.datetime.now(datetime.UTC).isoformat();ledger['remaining']='Root exact3 integration on verified beforepins; focused new1+affected old4 Linux cases and required authoritative checks/current source identity; only this one HYG2 target statically removed. Other HYG/wholePhase5 acceptance remainsOPEN.'
p.write_text(json.dumps(ledger,indent=2)+'\n',encoding='utf-8')
finalproof={'status':'FINAL_SOURCE_STATIC_PASS_REVIEW_CLOSED_RUNTIME_UNRUN','files':manifest,'source_scope_projection_sha256':sha(E/'SOURCE_PROJECTION_R2.json'),'target_existing_rule_proof_sha256':sha(E/'TARGET_HYG_AST_PROOF.json'),'configured_static_checks':static,'mypy5':{'receipt_sha256':sha(E/'MYPY5_RESULT.json'),'start_sha256':sha(E/'MYPY5_START.json'),'exit':0,'identity_qualified':True,'context_files':2085,'head':'abcd9d21528cb0d9dd2a666d4c29d59a6c9f8d72','tree':'001dfeada069b61ed3aba630c815c5fd856ae060','new2_physical_context':physical['new2_original_test_hashes']},'independent_source_review':{'path':'independent-integrated-review-r13-v1/INDEPENDENT_INTEGRATED_SOURCE_REVIEW.json','sha256':sha(review_path),'reviewer':review['reviewer'],'open_source_findings':0,'reviewed_files':review['reviewed_files']},'runtime':'UNRUN_PENDING_ROOT_LINUX','phase5':'OPEN','whole_HYG':'OPEN','patch_sha256':sha(E/'QUERY_PRIVATE_REGISTRY_FINAL.patch'),'action_ledger_sha256':sha(E/'ACTION_LEDGER.json'),'selectors_sha256':sha(E/'SELECTORS.json')}
write('FINAL_PROOF.json',finalproof)
freeze={'status':'CACHE_ONLY_SOURCE_DELIVERY_COMPLETE_RUNTIME_ACCEPTANCE_PENDING','utc':datetime.datetime.now(datetime.UTC).isoformat(),'lease_sha256':'95cc6f8271752cf9516d9aadbf8976f36b3a6b1a5756e4311e4c72b5c111eb75','amendment_sha256':'31750353b3c5efcb5dc941f944c975d040c96779c039de3830f329884d5d9275','immutable_delivery':'delivery-r13-r3','files':manifest,'final_proof_sha256':sha(E/'FINAL_PROOF.json'),'patch':'QUERY_PRIVATE_REGISTRY_FINAL.patch','patch_sha256':sha(E/'QUERY_PRIVATE_REGISTRY_FINAL.patch'),'selectors_sha256':sha(E/'SELECTORS.json'),'selector_cases':5,'new_selector_cases':1,'source_code_change':'ONE strong physical QUERY dict object in three original defining function cells, all exact metadata pinned before delegation; no raw mutator/builders survive. Original full commit/release/getter logic, global getter lookup, actual class identity, budgets/retirement and PFS FOURtuple retained.','no_lint_type_scanner_grant_waivers':True,'no_native_operations_productimports_or_tests':True,'historical_failure_preservation':['SOURCE_STATIC1 RED21/82','SOURCE_PROJECTION_R1_FAILURE1','MYPY_PREPARATION_FAILURE1','MYPY_PREPARATION_FAILURE2','MYPY2 RED5','MYPY3 RED5','MYPY4 RED1','GUARD_ORDER_PREPARATION_FAILURE1','canonical Mypy overlap/canceled peer62850 logged; final5 serialized cleanly'],'remaining':'Root physical integration +affected/new Linux controls/current required gates/verified merge/release/HANDOFF; wholePhase5/HYG OPEN. Final Mypy PASS is static only.'}
write('SOURCE_FREEZE.json',freeze)
print(json.dumps({'SOURCE_FREEZE_sha256':sha(E/'SOURCE_FREEZE.json'),'FINAL_PROOF_sha256':sha(E/'FINAL_PROOF.json'),'patch_sha256':sha(E/'QUERY_PRIVATE_REGISTRY_FINAL.patch'),'ACTION_LEDGER_sha256':sha(E/'ACTION_LEDGER.json'),'mypy5_receipt_sha256':sha(E/'MYPY5_RESULT.json'),'review_sha256':sha(review_path),'files':manifest},indent=2))
