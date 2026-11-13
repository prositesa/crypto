from pathlib import Path
import datetime,difflib,hashlib,json
E=Path(__file__).parent
files=('src/trader/risk/native_paper.py','src/trader/store/repos/paper.py','tests/unit/service/test_native_paper_query_lifecycle.py')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(n,v):(E/n).write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
expected=json.loads((E/'MYPY4_START.json').read_text(encoding='utf-8'))['candidate_before']
assert {p:sha(E/'candidate'/p)for p in files}==expected
patch=''.join(''.join(difflib.unified_diff((E/'original'/p).read_text(encoding='utf-8').splitlines(keepends=True),(E/'candidate'/p).read_text(encoding='utf-8').splitlines(keepends=True),fromfile='a/'+p,tofile='b/'+p))for p in files)
(E/'QUERY_PRIVATE_REGISTRY_R4.patch').write_text(patch,encoding='utf-8')
manifest={}
for logical in files:
 p=E/'delivery-r13-r2'/logical;p.parent.mkdir(parents=True,exist_ok=True);b=(E/'candidate'/logical).read_bytes()
 if p.exists():assert p.read_bytes()==b
 else:p.write_bytes(b)
 manifest[logical]={'sha256':sha(p),'bytes':len(b),'before_sha256':sha(E/'original'/logical)}
write('SOURCE_REVIEW_FREEZE_R4.json',{'status':'IMMUTABLE_SOURCE_CONTROL_BYTES_PENDING_MYPY4_TERMINAL_AND_INDEPENDENT_REVIEW','utc':datetime.datetime.now(datetime.UTC).isoformat(),'lease':'95cc6f8271752cf9516d9aadbf8976f36b3a6b1a5756e4311e4c72b5c111eb75','shared_object_amendment':'31750353b3c5efcb5dc941f944c975d040c96779c039de3830f329884d5d9275','delivery':'delivery-r13-r2','files':manifest,'proofs':{n:sha(E/n)for n in('SOURCE_PROJECTION_R2.json','TARGET_HYG_AST_PROOF.json','SOURCE_STATIC2.json','SOURCE_STATIC4.json','TEST_STATIC2.json','SELECTORS.json','SELECTOR_AST_PREFLIGHT.json','QUERY_PRIVATE_REGISTRY_R4.patch','MYPY4_START.json')},'Mypy4':'RUNNING80814; terminal separate receipt; immutable absent concrete check/review failure','independent_review':'maintenance_recovery actual full3 batch +typed local delta, pending','runtime':'UNRUN_PENDING_ROOT_LINUX','phase5':'OPEN','historical_unqualified':['whole factory R1 Ruff21/82 +Mypy1typing-onlyPASS','Mypy2RED5','Mypy3RED5','delivery-r13-r1 Store3cba (same semantics but typingUNQUALIFIED)']})
p=E/'ACTION_LEDGER.json';(E/'ACTION_LEDGER_THROUGH_MYPY3_START.json').write_bytes(p.read_bytes());ledger=json.loads(p.read_text(encoding='utf-8'))
for row in ledger['actions']:
 if row['action']=='Final Mypy3':row['result']='TERMINAL RED5 exit1 identityTRUE/full2085 unchanged 1e949dfc; exact FunctionType guard retained but Mypy still narrows untyped fn to Any|None; all logs/context retained'
 if row['action']=='Freeze immutable exact source3 for Root review':row['result']='Historical delivery-r13-r1 +SOURCE_REVIEW_FREEZE_R3 retained unchanged; typed-unqualified Store3cba. No runtime acceptance'
ledger['actions'].extend([
 {'action':'Correct Store typing with same-object local','result':'function: FunctionType = fn; same runtime guard and metadata comparisons, no cast/helper/authority. Store366f STATIC4PASS, fullRAW/body inversePASS; native94e4/testa93b unchanged'},
 {'action':'Final Mypy4 started after independent owner FREE confirmations','result':'RUNNING80814 exact source3/full2085; all owners start-notified, no overlap or source mutation'},
 {'action':'Refresh pure target rule +literal selector packet for exact final source','result':'TARGET_HYG46396423 one removed HYG2/no new stable findings/all other2file findings exact; explicit source pins. SELECTORSdd27f972 unchanged exact5/new1; no runtime'},
 {'action':'Freeze current source3 immutable delivery-r13-r2','result':'SOURCE_REVIEW_FREEZE_R4; patchR4 +sourceprojection +static receipts pinned. Full3 independent batch reviewer maintenance; Root owns final integration/checks'}])
ledger['utc']=datetime.datetime.now(datetime.UTC).isoformat();ledger['remaining']='Mypy4 terminal; independent full3 source batch disposition; Root exact-source Linux new/affected QUERY controls and required gates; Phase5/otherHYG remain OPEN.'
write('ACTION_LEDGER.json',ledger)
print(json.dumps({'review_freeze_sha256':sha(E/'SOURCE_REVIEW_FREEZE_R4.json'),'patch_sha256':sha(E/'QUERY_PRIVATE_REGISTRY_R4.patch'),'ledger_sha256':sha(E/'ACTION_LEDGER.json'),'source_projection_sha256':sha(E/'SOURCE_PROJECTION_R2.json'),'files':manifest},indent=2))
