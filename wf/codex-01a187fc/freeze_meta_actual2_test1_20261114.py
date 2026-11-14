from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-market-schema-metadata'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'native-market-schema-actual2-test1-repair-v1'
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.check_output(['git','-C',str(W),*args]).decode('utf-8').strip()
def save(n,j):
 p=E/n;assert not p.exists();p.write_bytes((json.dumps(j,indent=2)+'\n').encode('utf-8'));return sha(p.read_bytes())
sp=E/'static-001/RESULT.json';j=json.loads(sp.read_text(encoding='utf-8'))
assert j['status']=='PASS_STATIC_ONLY' and j['all_static_inputs_index_held']
cp=json.loads((B/'native-market-schema-physical-source10-author-v1/checkpoint-001-final-physical-source10/CHECKPOINT.json').read_text(encoding='utf-8'))
for n,s in cp['source10'].items():
 if n!='tests/unit/store/test_market_schema.py':assert sha((W/n).read_bytes())==s,n
changed=set(git('diff','--name-only').splitlines())
assert changed=={'AGENTS.md','docs/spec/mistakes-ledger.md','tests/unit/store/test_market_schema.py'},changed
old=ast.parse((E/'BEFORE_TEST.py').read_text(encoding='utf-8'))
new=ast.parse((W/'tests/unit/store/test_market_schema.py').read_text(encoding='utf-8'))
oldc=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='_FinalCallerClockFault')
newc=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='_FinalCallerClockFault')
od={n.name:ast.dump(n,include_attributes=False) for n in oldc.body if isinstance(n,ast.FunctionDef)}
nd={n.name:ast.dump(n,include_attributes=False) for n in newc.body if isinstance(n,ast.FunctionDef)}
assert od.keys()==nd.keys()
assert {n for n in od if od[n]!=nd[n]}=={'__init__','caller','assert_completed_result'}
selectors=[
'tests/unit/store/test_market_schema.py::test_genuine_market_full_provision_reopens_normal_and_returns_fresh_readonly_schema',
'tests/unit/store/test_market_schema.py::test_actual_final_caller_clock_failure_poisons_completed_market_owner_without_resurrection']
alltestnames={n.name for n in new.body if isinstance(n,ast.FunctionDef)}
assert all(s.split('::')[1] in alltestnames for s in selectors)
oldtest={n.name:ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')}
newtest={n.name:ast.dump(n,include_attributes=False) for n in new.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')}
assert oldtest.keys()==newtest.keys()
assert {n for n in oldtest if oldtest[n]!=newtest[n]}=={selectors[0].split('::')[1]}
for n in new.body:
 if isinstance(n,ast.FunctionDef) and n.name in {s.split('::')[1] for s in selectors}:
  assert not n.decorator_list
qual={'at':datetime.datetime.now(datetime.UTC).isoformat(),'status':'SOURCE_AST_FAILED2_QUALIFIED_RUNTIME_UNRUN',
'selector_case_count':2,'selectors':selectors,'only_changed_test_body':selectors[0],
'clock_helper_changes':['__init__','caller','assert_completed_result'],'all_other_top_level_test_bodies_AST_exact':True,
'all_other_clock_helper_methods_AST_exact':True,'all_other_9_source10_bytes_held':True,'original44_not_replayed':True,
'static1_sha256':sha(sp.read_bytes()),'source_proof_sha256':sha((E/'SOURCE_PROOF.json').read_bytes()),
'product_gates':'OPEN','independent_review':'PENDING_NOT_A_PER_SLICE_BLOCKER','actual_failed2':'UNRUN_ON_NEW_SOURCE'}
qs=save('FAILED2_QUALIFICATION.json',qual);ss=save('SELECTORS2.json',selectors)
hp=W/'docs/HANDOFF.md';raw=hp.read_bytes();ls=raw.decode('utf-8').splitlines();stamp=datetime.datetime.now(datetime.UTC).isoformat()
fact=('ACTUAL_FAILED2_TEST1_SOURCE_FIXED_STATIC_PASS_RUNTIME_UNRUN. Beforeclaim2a119/docsclaim83386; '
      'testcefa50e6319f26e47e22bf4986f1e84d358bcadd403cdeb55c83e576d5161554/proofdaab0e17. '
      'ActualgenuineFULL/NORMALwriterqueryatownthreadopenreturn +Futureentry/return/callercorrelation/retainedpaircleared; '
      'oldpoison-primary-retirement-noresurrectionchecksheld/no productbytechanges. Ruff-format-strictMypy1PASS0ed00b2a/allstaticinput+indexheld. '
      'ASTfailed2qual'+qs+'/selectors'+ss+'; other44source-specificpasses586bheld/notreplayed; '
      'originalFIRST46RED44P2F/CLEAN586b+label3c4f retained/no46GREEN. '
      'SamefixAGENTS+mistakes-ledgerappendonly/oldrulesheld. NEXT independentdelta/currentoriginalPG/onlyfailed2runtimeinnewP5window; '
      'P5Storejoin/CoreRootexport/native/default/gates/merge/release/full5-6OPEN.')
ids=[i for i,l in enumerate(ls) if l.startswith('ANSWER ') and 'MARKET_SCHEMA_METADATA10 CURRENT' in l];assert len(ids)==1
ls[ids[0]]=f'ANSWER {stamp} TO ROOT / CODEX-P5: MARKET_SCHEMA_METADATA10 CURRENT '+fact
ids=[i for i,l in enumerate(ls) if l.startswith('| P6 actual market schema metadata producer |')];assert len(ids)==1
ls[ids[0]]='| P6 actual market schema metadata producer | RootP6Codex01a1d35d-6f16 / test1fixed-staticPASS-runtimepending / win-naji; [Draft202](https://github.com/prositesa/crypto/pull/202) | Actual44P2F586b held; test1cefa/inversedaab/static1PASS0ed00/onlyfailed2ASTqualified'+qs[:8]+'. Product9+44passesheld/no replay/no46GREEN; docs2samefixlessons. NEXT independentdelta/currentPG/failed2only; P5Storejoin/CoreRootexport/native/default/full6OPEN. |'
ids=[i for i,l in enumerate(ls) if l.startswith('- المرحلة٦ مفتوحة.')];assert len(ids)==1
ls[ids[0]]='- المرحلة٦ مفتوحة. صُححت مراقبة حالتي مخطط السوق الفاشلتين دون تغيير المنتج، واجتاز التصحيح فحوصه الثابتة؛ إعادة الحالتين الفعلية باقية. النتيجة الأصلية٤٤ نجاحًا وحالتا فشل محفوظة. إصلاح اتصال السوق والواجهة وفاحصRoot ومسار PAPER والقبول الشامل مستمرة.'
assert hp.read_bytes()==raw;(E/'BEFORE_FIX_HANDOFF.md').write_bytes(raw);hp.write_bytes(('\n'.join(ls)+'\n').encode('utf-8'))
files=['tests/unit/store/test_market_schema.py','AGENTS.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md']
subprocess.run(['git','-C',str(W),'diff','--check'],check=True)
subprocess.run(['git','-C',str(W),'add','--',*files],check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(files)
subprocess.run(['git','-C',str(W),'commit','-m','Fix genuine writer and Future return observations in market controls'],check=True)
subprocess.run(['git','-C',str(W),'push','origin','HEAD:codex/p6-market-schema-metadata'],check=True)
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/codex/p6-market-schema-metadata').split()[0]==head
meta=subprocess.check_output(['git','-C',str(W),'ls-files','-s','-z']);names=[x.split(b'\t',1)[1].decode('utf-8') for x in meta.split(b'\0') if x]
assert len(names)==2490 and 'deploy/router/bootstrap.toml' not in names
frozen={'status':'FROZEN_TEST1_PLUS_DOCS2_STATIC_PASS_RUNTIME_UNRUN','head':head,'tree':git('rev-parse','HEAD^{tree}'),'count':2490,
'source10':{n:sha((W/n).read_bytes()) for n in cp['source10']},'docs2':{n:sha((W/n).read_bytes()) for n in ['AGENTS.md','docs/spec/mistakes-ledger.md']},
'static1_sha256':sha(sp.read_bytes()),'proof_sha256':sha((E/'SOURCE_PROOF.json').read_bytes()),'qual_sha256':qs,'selectors_sha256':ss,
'test_claim_sha256':'2a1196752bc1915dc9eee1d2a9c05e45005cf2defe4898f6ea028c1257cd0e3d','docs_claim_sha256':'83386c8518c38ddd1a233eea31517180e90a9b746c8d76f8774d36c5763bcff2',
'clean':not git('status','--porcelain=v1'),'remote_verified':True,'source_independent_review':'PENDING','actual_failed2':'UNRUN','phase6':'OPEN'}
print('CHECKPOINT',save('CHECKPOINT.json',frozen),head,frozen['tree'],flush=True)
