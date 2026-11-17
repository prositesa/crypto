"""Integrate reviewed frozen source9 into its existing WIP branch, never main."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,subprocess,os,ast
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';D=TA/'factory-r16-physical-integration-20261117-v1';sha=lambda b:hashlib.sha256(b).hexdigest();xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p));env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');at=datetime.now(timezone.utc).isoformat()
def git(root,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env)
def save(p,j):
 with p.open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
 return sha(p.read_bytes())
assert sha((R/'.cache/p5-design/PLAN.md').read_bytes())=='d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
assert git(W,'branch','--show-current').decode().strip()=='claude/p5-primary-receiver'
parent=git(W,'rev-parse','HEAD').decode().strip();assert parent=='1cfcdf287006cd63d44e3acbf6d997282331cd7e'
j=json.loads((R/'.cache/p5-factory-r16-failed4-v2/JOB.json').read_bytes());assert sha((R/'.cache/p5-factory-r16-failed4-v2/JOB.json').read_bytes())=='ae1c680781389125fb39cfa9894d2bfc87aca2c9df59ea65bd1bce6403efd020'
fpath=Path(j['shadows']['src/trader/risk/__init__.py']['original_delivery_path']);F=next(p for p in fpath.parents if p.name=='genuine-native-paper-default-factory-r17-v1')
p=F/'independent-integrated-factory-review-v1/r16-three-test1-delta-v1/INDEPENDENT_R16_SOURCE_DELTA_REVIEW_CLOSED0.json';assert sha(xp(p).read_bytes())=='5660af570f64e9aee8f87c79a23e2ee7b469b7bda7c1466e9c312f651582c01c'
result=R/'.cache/p5-factory-r16-failed4-v2/RESULT.json';b=result.read_bytes();assert sha(b)=='c75b2a1458e0457953a45bfbd80842e3e115b1e60f0e3b610b5a28dbe08ff45d';r=json.loads(b);assert r['process_exit']==0 and r['all_static2112_long_short_tools_metadata_identity']
assert not D.exists();D.mkdir();source={};rows={}
for n,row in j['shadows'].items():
 old=(W/n).read_bytes();new=xp(Path(row['original_delivery_path'])).read_bytes();assert sha(old)==row['before_sha256'] and sha(new)==row['after_sha256'];assert new==Path(row['short_shadow_path']).read_bytes();ast.parse(new.decode('utf-8'))
 rows[n]={'before_sha256':sha(old),'after_sha256':sha(new),'changed':old!=new,'bytes':len(new),'delivery_path':row['original_delivery_path']}
 if old!=new:
  q=D/'old'/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(old);source[n]=new
assert len(rows)==10 and len(source)==9
assert not git(W,'status','--porcelain','--',*source,'docs/HANDOFF.md','docs/evidence/phase-5/report.md').strip()
base=json.loads((R/'.cache/p5-hyg-r2-first-type2/INPUTS_AFTER.json').read_bytes())['effective2112'];expected=dict(base)
for n,b in source.items():expected[n]={'sha256':sha(b),'bytes':len(b)}
for n,b in source.items():
 q=W/(n+'.codex-r16-tmp');assert not q.exists();q.write_bytes(b);os.replace(q,W/n)
metadata=git(W,'ls-files','-s','-z');names=[];aliases=[]
for raw in metadata.split(b'\0'):
 if not raw:continue
 a,n=raw.split(b'\t',1);n=n.decode('utf-8')
 if a.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':aliases.append(n)
 if n.endswith('.py') or n.endswith('/py.typed') or n in ('pyproject.toml','requirements.lock','requirements-dev.lock'):names.append(n)
assert aliases==['deploy/router/bootstrap.toml'] and len(names)==2112
actual={}
for n in sorted(names):
 b=(W/n).read_bytes();actual[n]={'sha256':sha(b),'bytes':len(b)}
assert actual==expected,'Unowned static input changed during integration'
mapsha=save(D/'STATIC_PHYSICAL2112_AFTER.json',{'physical2112':actual,'parent_source_base':'fc2b3ff23ebefac3073f2a214fa37a0202a431970256ae0719ae4803ff085c35','source_overlay':rows,'protected':'NAME/OID ONLY; no IO; aliases exactprivateNAME','metadata_sha256':sha(metadata),'physical_integration_source_only_not_a_whole_type_or_runtime_gate':True})
receipt=save(D/'SOURCE_INTEGRATION.json',{'at':at,'owner':'RootCodex01a1d35d/win-naji samePR181','parent_commit':parent,'source_files':rows,'changed9_held1':True,'static2112_map_sha256':mapsha,'exact_source_review':'5660af570f64e9aee8f87c79a23e2ee7b469b7bda7c1466e9c312f651582c01c','actual_failed4_type_result':'c75b2a1458e0457953a45bfbd80842e3e115b1e60f0e3b610b5a28dbe08ff45d','status':'WIP_BRANCH_PHYSICAL_SOURCE_INTEGRATED_NOT_MERGED_NOT_RUNTIME_ACCEPTED','remaining':'new19+affectedactualruntime/HYG/currentwholegates/Candle/defaultCoreOMS-admin/all17exits/LinuxARM/batchreview/verifiedmerges/release','phase5':'OPEN'})
updates=[]
for root in [W,R]:
 p=root/'docs/HANDOFF.md';old=p.read_bytes();ls=old.decode('utf-8').splitlines();ix=[i for i,s in enumerate(ls) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(ix)==1
 ls[ix[0]]=ls[ix[0]].replace('Physical product unchanged Root3f775+FactoryR8c113+HYGpartial2 769e; currentWHEAD79187 sourcecontext2593metadata/2592publicRAW/static2112.','Physical product Root3f775+HYGpartial2 769e plus CURRENT_FACTORY_R16_THIS_COMMIT source9/held1 WIP-only receipt'+receipt[:12]+'/static2112map'+mapsha[:12]+'.').replace('NonauthorR16integrateddelta reviewmaintenance_recovery active beforephysicaljoin.','NonauthorR16integrateddelta SOURCECLOSED5660af570f64 witha9b9/0b144reused; source9 physicallyintegratedinthisPR181commit, notmainmerged/runtimeaccepted.')
 for i,s in enumerate(ls):
  if s.startswith('| P5 genuine native PAPER input factory |'):ls[i]='| P5 genuine native PAPER input factory | RootCodex01a1d35d / win-naji; PR181 | R16source9/held1 PHYSICALLY_INTEGRATED_THIS_COMMIT receipt'+receipt[:12]+' /2112map'+mapsha[:12]+'. IndependentsourceC05660/a9b9/0b144; actualfailed4typesPASSc75/other4R15+Kernelcleanheld. WIPonly/no mainmerge orcurrentruntimeacceptance. Nextnew19+affectedactualLinux, HYG/currentwholegates/defaultCoreOMS-admin/fullphaseOPEN. |'
  elif s.startswith('| Phase 5 full closure |'):ls[i]=s.replace('integrateddelta reviewbeforephysical10','sourceC05660/physical9-held1thiscommit'+receipt[:12]+'; currentruntime/gatespending')
 updates.append((p,old,('\n'.join(ls)+'\n').encode('utf-8')))
 p=root/'docs/evidence/phase-5/report.md';old=p.read_bytes();ls=old.decode('utf-8').splitlines();ix=[i for i,s in enumerate(ls) if s.startswith('Current checkpoint')];assert len(ix)==1;ls[ix[0]]=ls[ix[0]].replace('source-delta review thenphysical10join pending.','independentSOURCECLOSED5660 witha9b9/0b144 reused; source9/held1 PHYSICALLY_INTEGRATED_THIS_COMMIT onWIPPR181 receipt'+receipt[:12]+'/static2112map'+mapsha[:12]+', no mainmerge/runtime/currentwholegateacceptance.');updates.append((p,old,('\n'.join(ls)+'\n').encode('utf-8')))
for p,old,new in updates:assert p.read_bytes()==old
for p,old,new in updates:p.write_bytes(new)
for root in [W,R]:
 files=list(source)+['docs/HANDOFF.md','docs/evidence/phase-5/report.md'] if root==W else ['docs/HANDOFF.md','docs/evidence/phase-5/report.md']
 subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*files],cwd=root,env=env,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','feat: retain original native PAPER factory and earlier caller provenance','--',*files],cwd=root,env=env,check=True)
 h=git(root,'rev-parse','HEAD').decode().strip();print('COMMIT',root,h,flush=True)
save(D/'COMMITTED_SOURCE.json',{'source_commit':git(W,'rev-parse','HEAD').decode().strip(),'main_pointer_commit':git(R,'rev-parse','HEAD').decode().strip(),'source_integration_sha256':receipt,'static2112_map_sha256':mapsha,'status':'WIP_SOURCE_COMMITTED_NOT_MERGED_OR_RUNTIME_ACCEPTED'})
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'integrate_reviewed_frozen_factoryR16_source9_samePR181_WIP','receipt':receipt,'source_commit':git(W,'rev-parse','HEAD').decode().strip(),'phase5':'OPEN'},ensure_ascii=False)+'\n')
print('INTEGRATION',receipt,'MAP',mapsha,flush=True)
