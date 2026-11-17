from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,subprocess,os
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';D=TA/'factory-offloop-fixture1-integration-20261117-v1';sha=lambda b:hashlib.sha256(b).hexdigest();xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p));env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');at=datetime.now(timezone.utc).isoformat()
def git(root,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root,env=env)
def save(p,j):
 with p.open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
 return sha(p.read_bytes())
assert git(W,'rev-parse','HEAD').decode().strip()=='58085839f682b9d49651d0f3e0444f0619e1dbd9'
j=json.loads((R/'.cache/p5-factory-offloop-fixture-first-type1/JOB.json').read_bytes());n=j['targets'][0];row=j['shadows'][n];b=(R/'.cache/p5-factory-offloop-fixture-first-type1/RESULT.json').read_bytes();assert sha(b)=='1dc2d53cea710070801493ab7a707689bdf5d1bb1d3bbdd6a61a5a4226a70b74';r=json.loads(b);assert r['process_exit']==0 and r['all_static2112_long_short_tools_metadata_identity'];p=Path(row['original_delivery_path']);F=next(p for p in p.parents if p.name=='genuine-native-paper-default-factory-r17-v1');review=F/'actual-loop-fixture-test1-r17-v1/independent-source-review-r3/INDEPENDENT_FIXTURE_TEST1_SOURCE_REVIEW_CLOSED0.json';assert sha(xp(review).read_bytes())=='002b4f360c7acf28eabe94cd2697e8fda7514fbf36820c49ebbe7e46f7f5b901'
old=(W/n).read_bytes();new=xp(p).read_bytes();assert sha(old)==row['before_sha256']=='39c5abff1ccdcbd13ddb76f82439079b524f294910625f1ac264e4a6705343c6';assert sha(new)==row['after_sha256']=='35a22dfe7a8da42c11f7652c3b524b57aac434c635d659a80ff027ac6c0dbeaf';assert new==Path(row['short_shadow_path']).read_bytes();assert not git(W,'status','--porcelain','--',n,'docs/HANDOFF.md','docs/evidence/phase-5/report.md').strip();assert not D.exists();D.mkdir();(D/'BEFORE_test_native_paper_inputs.py').write_bytes(old)
tmp=W/(n+'.codex-offloop-tmp');assert not tmp.exists();tmp.write_bytes(new);os.replace(tmp,W/n)
base=TA/'factory-r16-physical-integration-20261117-v1/STATIC_PHYSICAL2112_AFTER.json';b=base.read_bytes();assert sha(b)=='f8f95a0a79e385dcab08e36aabb01fecf5efdd920653e5e33581cdfccc41e0c7';expected=json.loads(b)['physical2112'];expected[n]={'sha256':sha(new),'bytes':len(new)}
meta=git(W,'ls-files','-s','-z');aliases=[];names=[]
for v in meta.split(b'\0'):
 if not v:continue
 a,name=v.split(b'\t',1);name=name.decode('utf-8')
 if a.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':aliases.append(name)
 if name.endswith('.py') or name.endswith('/py.typed') or name in ('pyproject.toml','requirements.lock','requirements-dev.lock'):names.append(name)
assert aliases==['deploy/router/bootstrap.toml'] and len(names)==2112
actual={}
for name in sorted(names):
 b=(W/name).read_bytes();actual[name]={'sha256':sha(b),'bytes':len(b)}
assert actual==expected,'Unowned static input changed'
mh=save(D/'STATIC_PHYSICAL2112_AFTER.json',{'physical2112':actual,'prior_source_map_sha256':'f8f95a0a79e385dcab08e36aabb01fecf5efdd920653e5e33581cdfccc41e0c7','overlay_test1':row,'physical_integration_source_only_not_a_whole_type_or_runtime_gate':True,'protected':'NAME/OIDmetadataonly; aliases exactprivateNAME; no path/stat/hash/contentIO'})
ih=save(D/'SOURCE_INTEGRATION.json',{'at':at,'path':n,'before_sha256':sha(old),'after_sha256':sha(new),'static2112_map_sha256':mh,'source_review':'002b4f360c7acf28eabe94cd2697e8fda7514fbf36820c49ebbe7e46f7f5b901','actual_type1':'1dc2d53cea710070801493ab7a707689bdf5d1bb1d3bbdd6a61a5a4226a70b74','original_runtime_failure':'4c6d1903c977ba480cbe3bb14c14c7c6d89b5a7e85b635650ccdf728223777e3','product_source_commit':'728eb914894c75f79c0d9c050ecfb8d3e88b5c27','status':'WIP_TEST_FIXTURE1_INTEGRATED_IN_THIS_COMMIT_RUNTIME_FAILED16_PENDING','phase5':'OPEN'})
updates=[]
for root in [W,R]:
 p=root/'docs/HANDOFF.md';old=p.read_bytes();ls=old.decode('utf-8').splitlines();ix=[i for i,s in enumerate(ls) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(ix)==1
 ls[ix[0]]=ls[ix[0]].replace('CURRENT_FACTORY_R16_THIS_COMMIT','CURRENT_FACTORY_R16_W728eb91489').replace('source9 physicallyintegratedinthisPR181commit','source9 physicallyintegratedinW728eb91489').replace('native_quote actualCoreenter-exitoffloop+sameexistingCore-donorsetup666','native_quote actualCoreenter-exitoffloop+sameexistingCore-donorsetup666 COMPLETEfixture35a22/sourceC0002b/typePASS1dc2 physicallyintegratedTHIS_COMMITreceipt'+ih[:12]+'/map'+mh[:12])
 ls[ix[0]]+=' NEXT immediateactualFAILED16ONLY onnewfrozencurrenttest35a22; original7PASS16FAIL/CLEAN4c6d retained,no aggregate23GREEN. AdditionalBootstrapDATA Bfreeze e2bcacc1257c originalrun0/CLEAN/sourceheld, early -I-S-B-Xutf8/GILtrue/ABIregular beforeJSONplatform; onlyDATA, nativeCconditionalproof/currentprefix/own-declarationpurity stillseparate; A postsiteobservationalonly/source3e96/e50d reused/no re-export, no product/gateflagchange. Sync64487stillpending/nooverride.'
 for i,s in enumerate(ls):
  if s.startswith('| P5 genuine native PAPER input factory |'):ls[i]='| P5 genuine native PAPER input factory | RootCodex01a1d35d / win-naji; PR181 | Productsource9W728eb9 C05660/typesc75. Firstactual23RED7P16F/CLEAN4c6d beforeproduct atCoreasyncfixture. Qualifiedtest1fix35a22 sourceC0002b/typePASS1dc2 PHYSICALLY_INTEGRATED_THIS_COMMIT receipt'+ih[:12]+'/2112map'+mh[:12]+', all159asserts/Storeguard/budgetsheld. Nextfailed16ONLY; passedcold6+Kernel1unreplayed, no synthetic23GREEN. Default/runtimewholegates/fullphaseOPEN. |'
 updates.append((p,old,('\n'.join(ls)+'\n').encode('utf-8')))
 p=root/'docs/evidence/phase-5/report.md';old=p.read_bytes();ls=old.decode('utf-8').splitlines();ix=[i for i,s in enumerate(ls) if s.startswith('Current checkpoint')];assert len(ix)==1;ls[ix[0]]=ls[ix[0]].replace('source9/held1 PHYSICALLY_INTEGRATED_THIS_COMMIT','source9/held1 PHYSICALLY_INTEGRATED_W728eb91489')+' Fixturetest1fix35a22 sourceC0002b/strictType1PASS1dc2 physicallyintegratedTHIS_COMMIT receipt'+ih[:12]+'/2112map'+mh[:12]+'; 159asserts/originalStoreguard/coredata/timebudgetheld, nextfailed16ONLY. Bootstrap BDATAe2bc earlynoSite/GILregular qualifiedavailabilityonly; Cnativeeffect/currentprefix/owndefinitionpurity remainseparate, no product/gateflagschanged.';updates.append((p,old,('\n'.join(ls)+'\n').encode('utf-8')))
for p,old,new in updates:assert p.read_bytes()==old
for p,old,new in updates:p.write_bytes(new)
for root in [W,R]:
 files=[n,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'] if root==W else ['docs/HANDOFF.md','docs/evidence/phase-5/report.md']
 subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*files],cwd=root,env=env,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','test: retain off-loop Core fixture setup and cleanup','--',*files],cwd=root,env=env,check=True)
 print('COMMIT',root,git(root,'rev-parse','HEAD').decode().strip(),flush=True)
save(D/'COMMITTED_SOURCE.json',{'fixture_source_commit':git(W,'rev-parse','HEAD').decode().strip(),'main_pointer_commit':git(R,'rev-parse','HEAD').decode().strip(),'integration_receipt':ih,'static_map_sha256':mh})
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'integrate_qualified_actual_offloopfixture1_originalassert159held','receipt':ih,'source_commit':git(W,'rev-parse','HEAD').decode().strip(),'bootstrapDATA_B':'e2bcacc1257c1a8ec59a516d1a654801f38a4634acfdc3683ff5e9b5f246999d','phase5':'OPEN'},ensure_ascii=False)+'\n')
print('INTEGRATION',ih,'MAP',mh,flush=True)
