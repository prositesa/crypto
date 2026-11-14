"""Bounded independent review of the two actual observer repairs, no tests executed."""
from pathlib import Path
from datetime import datetime,timezone
import subprocess,json,hashlib,os,ast
R=Path('C:/Users/NSDAA/CRYPTO');B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-market-schema-actual2-test1-repair-v1';E=B/'independent-root-review-v1';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest()
raw=(B/'CHECKPOINT.json').read_bytes();assert sha(raw)=='520feb2309489a8e8b73b558d7b3e181e3c7c9581d8f8299340b119c9221bfca';j=json.loads(raw);head=j['head'];base='a886cb93'
def g(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env)
pins={}
for name,h in {**j['source10'],**j['docs2']}.items():
 b=g('show',head+':'+name);assert sha(b)==h,name;pins[name]=h
 if name in j['source10'] and name!='tests/unit/store/test_market_schema.py':assert g('show',base+':'+name)==b,name
old=g('show',base+':tests/unit/store/test_market_schema.py').decode('utf-8');new=g('show',head+':tests/unit/store/test_market_schema.py').decode('utf-8');a=ast.parse(old);z=ast.parse(new)
oldfn={n.name:ast.dump(n,include_attributes=False) for n in a.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};newfn={n.name:ast.dump(n,include_attributes=False) for n in z.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};changed={n for n in oldfn if oldfn[n]!=newfn.get(n)}
assert changed=={'test_genuine_market_full_provision_reopens_normal_and_returns_fresh_readonly_schema','_FinalCallerClockFault'},changed
E.mkdir()
failure={'at':datetime.now(timezone.utc).isoformat(),'scope':'Read-only review preparation, no product/test execution or edits','failure':'First Root metadata assertion guessed positive function suffix readonly_fact; actual frozen AST suffix is readonly_schema. Assertion stopped before saving disposition. Corrected only expected literal name; reviewed source/payload/assertions unchanged.','actual_changed_declarations':sorted(changed),'checkpoint_sha256':sha(raw)}
(E/'ROOT_PREPARATION_NAME_FAILURE.json').write_bytes(json.dumps(failure,sort_keys=True,indent=2).encode('utf-8'))
report={'at':datetime.now(timezone.utc).isoformat(),'reviewer':'RootCodex01a1d35d/win-naji independent from RootP6 author','scope':'Finite exact test1+docs2 delta only, no fresh full10/release/phase acceptance','checkpoint_sha256':sha(raw),'head':head,'tree':j['tree'],'source10_plus_docs2_pins':pins,'other9_source10_RAW_held':True,'changed_top_level_declarations':sorted(changed),'all_other_test_declaration_AST_held':True,'findings':[],'disposition':'CLOSED0_SOURCE_BOUNDED_DELTA','reviewed_mechanism':['Original _open uses actual FULL provisioning then NORMAL reopen Store/Writer operations unchanged','Observer original WriterConnection.open return/exact WriterConnection+path, original readonly PRAGMA on owning thread; retained FULL/NORMAL+thread/retirement oracles and added strict actual sequence','Future.result original call captures exact Future/cancelled+owner/operation/caller; original return correlates exact caller objects, clears retained pair BEFORE same one-shot initial Clock fault','Original result identity/Future success/UTC+17/checksum/poison/no resurrection/cleanup/retirements/fresh-lifetime assertions held. No synthetic Future/result patch or deadline/currentness relaxation','Docs2 record actual test-observer cause and retain original44P2F without whole46 claim'],'runtime':'UNRUN_ON_REPAIRED_SOURCE','checks_rerun':False,'phase5':'OPEN','phase6':'OPEN'}
p=E/'INDEPENDENT_TEST1_DOCS2_SOURCE_REVIEW.json';p.write_bytes(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));assert (B/'CHECKPOINT.json').read_bytes()==raw
print('REVIEW',sha(p.read_bytes()),flush=True)
