from pathlib import Path
import datetime,difflib,hashlib,json
E=Path(__file__).parent
files=('src/trader/risk/native_paper.py','src/trader/store/repos/paper.py','tests/unit/service/test_native_paper_query_lifecycle.py')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(n,v):(E/n).write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
patch=''.join(''.join(difflib.unified_diff((E/'original'/p).read_text(encoding='utf-8').splitlines(keepends=True),(E/'candidate'/p).read_text(encoding='utf-8').splitlines(keepends=True),fromfile='a/'+p,tofile='b/'+p))for p in files)
(E/'QUERY_PRIVATE_REGISTRY_R3.patch').write_text(patch,encoding='utf-8')
manifest={}
for logical in files:
 p=E/'delivery-r13-r1'/logical;p.parent.mkdir(parents=True,exist_ok=True);b=(E/'candidate'/logical).read_bytes()
 if p.exists():assert p.read_bytes()==b
 else:p.write_bytes(b)
 manifest[logical]={'sha256':sha(p),'bytes':len(b),'before_sha256':sha(E/'original'/logical)}
write('SOURCE_REVIEW_FREEZE_R3.json',{'status':'IMMUTABLE_SOURCE_CONTROL_BYTES_PENDING_MYPY3_TERMINAL_AND_ROOT_REVIEW','utc':datetime.datetime.now(datetime.UTC).isoformat(),'lease':'95cc6f8271752cf9516d9aadbf8976f36b3a6b1a5756e4311e4c72b5c111eb75','shared_object_amendment':'31750353b3c5efcb5dc941f944c975d040c96779c039de3830f329884d5d9275','delivery':'delivery-r13-r1','files':manifest,'proofs':{n:sha(E/n)for n in('SOURCE_PROJECTION_R2.json','TARGET_HYG_AST_PROOF.json','SOURCE_STATIC2.json','SOURCE_STATIC3.json','TEST_STATIC2.json','SELECTORS.json','SELECTOR_AST_PREFLIGHT.json','QUERY_PRIVATE_REGISTRY_R3.patch')},'Mypy3':'RUNNING8589; final receipt will be separate, source immutable absent concrete failure','runtime':'UNRUN_PENDING_ROOT_LINUX','phase5':'OPEN'})
ledger=[
 {'action':'Read exact Root lease and preserve original3 bytes','result':'PASS exact native7c375bf3/Storef8edf89f/testd815da26; BEFORE_INPUTS.json','authorization':'95cc6f82; Root sole physical/Git/runtime'},
 {'action':'Author whole three-function shared lexical-cell prototype R1','result':'SOURCE_STATIC1 RED C90121>12 +PLR0915 82>50 outer factory; no waiver; historical-unqualified-r1 source2 preserved'},
 {'action':'Whole-body/class/module R1 projection','result':'First proof incorrectly assumed release freevars only dictionary; actual release also captured local getter. Failure1 +first proof preserved; corrected proof PASS records actual getter lookup difference; no runtime claim'},
 {'action':'Prepare early exact typing diagnostic','result':'Two preparation-only failures retained: sibling template depth; newline boundary. No Mypy launched on either failure; checked stop before dependent steps'},
 {'action':'Early actual R1 Mypy1','result':'PASS2 exit0 identityTRUE/full2085 unchanged 4c0cee9f; typing strategy only, prototype remains UNQUALIFIED due Ruff/lookup difference'},
 {'action':'Root accepted same one strong object through three lexical cells','result':'Amendment31750353 committed by Root; no new API, no weakrefs, no lookup or retirement relaxation'},
 {'action':'Author source R2 three sealed builders; table pins actualclass2+getter+writer','result':'Native94e4/Storefcdb STATIC2 AST/compile/Ruff/format PASS2; whole native+Store RAW inverse/body projection PASS'},
 {'action':'Author genuine active QUERY negative/positive controls','result':'Test7ebf STATIC1 PASS; actual work_created field verified before static. Add exact3 cell identity +all builder seals; testa93b STATIC2 PASS; old test RAWprefix exact except CellType import'},
 {'action':'Final candidate Mypy2','result':'RED5 identityTRUE99acf02c only Store conditional lookup inferred fn Any|None before metadata getters; preserved original fcdb and full logs/context'},
 {'action':'Serialize canonical Mypy jobs','result':'I omitted maintenance second-start notice; maintenance62850 briefly overlapped my95369, then owner stopped62850 exit1 and retained orchestration failure. My inputs/context unchanged; no hidden acceptance. Subsequent Mypy3 launched only after maintenance final2 terminal/free and notices to all owners'},
 {'action':'Fix exact Store function-kind validation','result':'Store3cba added exact FunctionType-first refusal before owner lookup/metadata; STATIC3 PASS; complete body/raw inverse refreshed. No runtime cast/type/lint waiver'},
 {'action':'Apply exact existing pure HYG AST rule to changed source2','result':'PASS f5c86359 one HYG2 mutableglobal _QUERY_DISPOSITIONS removed; no new stable findings, all other findings exact; not pytest/gate or whole-tree acceptance'},
 {'action':'Validate frozen literal selectors and reserved params','result':'PASS new1 +affected old4 =5 cases; SELECTORS dd27f972; all file literal parametrize names exclude request; no tests/imports executed'},
 {'action':'Final Mypy3','result':'RUNNING8589 native94e4/Store3cba/testa93b with all2085 source/config context pins; no source mutations during run'},
 {'action':'Freeze immutable exact source3 for Root review','result':'delivery-r13-r1 +SOURCE_REVIEW_FREEZE_R3; patchR3/proofs statics pinned; runtime/wholephase/review/gates/merge/release remain Root-owned OPEN'}]
write('ACTION_LEDGER.json',{'utc':datetime.datetime.now(datetime.UTC).isoformat(),'actions':ledger,'forbidden_operations_performed':False,'no_product_or_test_imports_or_execution':True,'no_physical_source_Git_native_SSH_Docker_operations':True,'remaining':'Mypy3 terminal; Root integrated independent source review; exact-source Linux new/affected QUERY controls and required gates; only then component qualification. Other HYG and Phase5 debt remain OPEN.'})
print(json.dumps({'review_freeze_sha256':sha(E/'SOURCE_REVIEW_FREEZE_R3.json'),'patch_sha256':sha(E/'QUERY_PRIVATE_REGISTRY_R3.patch'),'ledger_sha256':sha(E/'ACTION_LEDGER.json'),'files':manifest},indent=2))
