"""Freeze confirmed race remedy, preserve original V1 whole-source/test oracles."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');parent=Path(__file__).parent/'high3-repair';out=parent/'v2'
def sha(raw):return hashlib.sha256(raw).hexdigest()
assert sha((parent/'SOURCE_READY.json').read_bytes())=='30bdd3bc7174f133f06f61dfa247724cd4d5e5ee518818799461ef991925ae19'
assert all(r['exit']==0 for r in json.loads((out/'ruff.json').read_text(encoding='utf-8')))
assert json.loads((out/'mypy.json').read_text(encoding='utf-8'))['exit']==0
v1=json.loads((parent/'SOURCE_READY.json').read_text(encoding='utf-8'))
changed={'src/trader/execution/ejournal.py','tests/unit/service/test_safety_boot.py'}
pins={};patch=[];total=0;delta=0
for p in sorted((out/'files').rglob('*.py')):
    rel=p.relative_to(out/'files').as_posix();raw=p.read_bytes();old=(out/'originals'/rel).read_bytes()
    assert sha(old)==v1['pins'][rel]['sha256']
    if rel not in changed:assert raw==old
    original=parent/'originals'/rel;base=original.read_bytes() if original.exists() else b''
    if original.exists():
        r=subprocess.run(['git','diff','--no-index','--numstat','--',str(original),str(p)],capture_output=True);assert r.returncode==1
        a,d=map(int,r.stdout.decode().split('\t')[:2])
    else:a,d=len(raw.splitlines()),0
    r=subprocess.run(['git','diff','--no-index','--numstat','--',str(out/'originals'/rel),str(p)],capture_output=True);assert r.returncode in(0,1)
    va,vd=map(int,r.stdout.decode().split('\t')[:2]) if r.stdout else (0,0)
    total+=a+d;delta+=va+vd
    pins[rel]={'sha256':sha(raw),'v1_sha256':sha(old),'base_PR48_sha256':sha(base) if base else None,'added':a,'deleted':d,'v1_added':va,'v1_deleted':vd,'whole_lines':len(raw.splitlines())}
    patch.extend(difflib.unified_diff(base.decode('utf-8').splitlines(True),raw.decode('utf-8').splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
rel='src/trader/execution/ejournal.py'
old=ast.parse((out/'originals'/rel).read_bytes());new=ast.parse((out/'files'/rel).read_bytes())
oldclass=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='JournalCustody')
newclass=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='JournalCustody')
class StripSynchronization(ast.NodeTransformer):
    def visit_FunctionDef(self,node):
        if node.name in {'_duplicate_from','take','close'}:
            assert len(node.body)==1 and isinstance(node.body[0],ast.With)
            assert ast.unparse(node.body[0].items[0].context_expr)=='self._state'
            node.body=node.body[0].body
        if node.name in {'__init__','duplicate'}:
            states=[n for n in node.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Attribute) and t.attr=='_state' for t in n.targets)]
            assert len(states)==1 and ast.unparse(states[0].value)=='threading.Lock()'
            node.body=[n for n in node.body if n not in states]
        return node
normalized=StripSynchronization().visit(copy.deepcopy(newclass))
assert ast.dump(oldclass,include_attributes=False)==ast.dump(normalized,include_attributes=False)
old.body=[n for n in old.body if n is not oldclass];new.body=[n for n in new.body if n is not newclass]
assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False)
rel='tests/unit/service/test_safety_boot.py';oldtest=(out/'originals'/rel).read_bytes();newtest=(out/'files'/rel).read_bytes()
assert newtest.startswith(oldtest)
tree=ast.parse(newtest);selectors=[]
for rel in ['tests/unit/service/test_safety_boot.py','tests/unit/service/test_safety_provision_entry.py']:
    tree=ast.parse((out/'files'/rel).read_bytes())
    for node in tree.body:
        if not isinstance(node,ast.FunctionDef) or not node.name.startswith('test_'):continue
        count=1
        for d in node.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                assert 'request' not in d.args[0].value.split(',');count*=len(d.args[1].elts)
        selectors.append({'selector':rel+'::'+node.name,'cases':count})
proof={'ONLY_two_candidate_paths_changed':True,'other5_v1_byte_exact':True,'entire_EJ_except_Custody_AST_exact':True,'entire_Custody_AST_exact_after_only_stateLock_initialization_and3_guarded_method_bodies':True,'ALL_v1_whole_safety_boot_test_bytes_prefix_exact':True,'WHOLE_provision_test_byte_exact':True,'original7_READY':sha((out/'preserved-v1-SOURCE_READY.json').read_bytes()),'original7_FREEZE':sha((out/'preserved-v1-FREEZE.json').read_bytes()),'review_OPEN_P2_preserved':sha((out/'preserved-v1-INDEPENDENT_CRITICAL_REVIEW_UID.json').read_bytes())}
(out/'AST-proof.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
(out/'candidate.patch').write_text(''.join(patch),encoding='utf-8')
packet=copy.deepcopy(v1)
packet.update({'version':'V2_CONFIRMED_CUSTODY_ONEUSE_RACE_REMEDY','status':'CACHE_SOURCE_STATIC_READY_NATIVE_UNRUN_REVIEW_FINDING_PENDING_INDEPENDENT_CLOSURE','pins':pins,'whole_source_test_added_deleted':total,'v1_twofile_added_deleted':delta,'selectors':selectors,'new_whole_tests_authored_cases':sum(x['cases'] for x in selectors),'static':'Ruff14+strictmypy7 GREEN against intended PR48 projection; no tests/imports/native. First newtestcomplexity findings raw retained inruff-first-concurrency.json andtest-concurrency-first-draft.py. Nativeinstrumentation/scheduling/ownershipcleanup separated inONEwholemodule, noassertion/payloaddrop.','confirmed_finding':'H3-CUSTODY-ONEUSE-01 independently OPENP2 accepted Root: oldtake/close can bothsnapshot sameactualFD across native syscalls. No native reproduction claimed yet.','remedy':'Per-instance realthreading.Lock initialized independently in constructor ANDduplicatednativecustody. _duplicate_from/take/close all hold sameinstanceLock acrossvalidation/flock/stateconsumption/close, blockingFDreuse races. Duplicate failure cleanup runs afterguard unwinds, no reentrantLock deadlock. Existingnativeowner/UID/type/inode/flock checks andallotherproductionmethods remainexactAST.','review_proof':proof,'race_native_plan':{'baseline':'Exact frozen actual7V1 production30bdd +WHOLEcurrent2testmodules; select only test_native_custody_one_use_is_serialized_across_real_syscalls[take] and[close]. ExistingV1 JournalCustody API used, no missinghelper/statefield check.','causal_expectation':'First actual native file_check delegates beforebarrier; secondoldtake snapshots sameFD andalsoenters realcheck ->twoactualownerreturns; secondoldclose callsactualos.close ->firsttakeactualflock EBADF. Testpreservesoutcomes anddeduplicatesrealFDownership forcleanup, never doublecloses/unrelatednumericFD.','remedy_first':'Same2case selectors exactV2. NewLock stopssecondnativeoperation untilfirstconsumes; exactlyone actualowner, secondtakefixedCONSUMED orclosewithoutclosingcallerFD. Actualos.fstat stillsees originalnativeinode.','limits':'RealEvent waits andnativefile_check/flock/os.close delegated; no fabricatedUID/inode/owner/positivewait. Negativeobservation consumes half existing60s Storefixture waitbound (notnewproducttimeout). Allfinally gatesrelease andworkerresults joined beforeownedcleanup. No hardwall kernelIO claim. Whole18cases remainUNRUN andrequiredafterreview/currentinputqualification.','independent_review':'Root/UID verify meaningful baseline safety before scheduling; findingnotselfdeclaredclosed.'}})
(out/'SOURCE_READY.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
(out/'FREEZE.json').write_text(json.dumps({n:sha((out/n).read_bytes()) for n in ['SOURCE_READY.json','AST-proof.json','candidate.patch','ruff.json','mypy.json','mypy.log']},indent=2),encoding='utf-8')
print(json.dumps({'READY':sha((out/'SOURCE_READY.json').read_bytes()),'FREEZE':sha((out/'FREEZE.json').read_bytes()),'total':total,'delta':delta,'cases':packet['new_whole_tests_authored_cases']}))
