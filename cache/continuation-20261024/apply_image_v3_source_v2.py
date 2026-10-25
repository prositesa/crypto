from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); base=root/'.cache/continuation-20261024'; p6=root/'.claude/worktrees/kimi-p6-chatgpt'; q=base/'p6-image-helper-candidate-v3'; out=base/'p6-image-v3-source-application-v2'; out.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
ready=q/'proof/source-ready.json'; assert sha(ready)=='3e61c1f672752df801efac190c216b8cb957591a4d4cf642d5df8a2522897664'; r=json.loads(ready.read_text(encoding='utf-8'))
selection=q/'proof/native-selection-proposed.json'; assert sha(selection)==r['native_selection_sha256']; sel=json.loads(selection.read_text(encoding='utf-8'));assert sel['root_supplement']['expected_control_ids']==r['expected_root_control_ids'] and len(r['expected_root_control_ids'])==16
assert git(p6,'rev-parse','HEAD')=='cdf410144360ee3996ba3f17f11b999cc4dd108a'
assert git(p6,'status','--porcelain')=='?? deploy/router/brain_spawn_helper.py' # first attempt copied only this exact new file before absent test parent INFRA
for name,x in r['files'].items():
 assert name in ['deploy/router/brain_spawn_helper.py','tests/unit/deploy/test_brain_spawn_helper.py'];assert not (p6/name).exists() or sha(p6/name)==x['sha256'];assert sha(Path(x['path']))==x['sha256'];assert sha(p6/'scripts/linux_gate.py')==r['source_binding']['gate_sha256']
roots=[p6,root,Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO'),root/'.claude/worktrees/codex-p5-e1-vocabulary',root/'.claude/worktrees/codex-p5-e0-guardrails',root/'.claude/worktrees/codex-kr6-public-foundation']
updates=[]
for n,t in enumerate(roots):
 assert t==p6 or not git(t,'status','--porcelain')
 p=t/'docs/HANDOFF.md'; old=p.read_bytes(); s=old.decode('utf-8'); (out/f'{n}.HANDOFF.before.md').write_bytes(old)
 a=s.index('- **Phase6 / PR13:**');b=s.index('- **PR10:**',a)
 new='''- **Phase6 / PR13:** server65 actualLinuxPASS/all1360/raw7d379cc0 and prior149/8/70/145/97/2327
  proofs retained. IMAGE exactNEW2 V3 source-ready3e61c1f6 now SOURCE-APPLIED on SAMEPR13:
  helper1e00ebf3/test1c1c320a, staticRuff/format2+coherentactualcontextmypy2GREEN.
  Released claimea070000/8c179b90; ROOT adopted routine source after reading critical paths,
  independent MV V3 delta in parallel. V2 clock cleanup/binary proc parsing fixes preserved.
  Positive forkPID held unreaped by _spawn through group/PID/groupKILL+wait rollback;
  primary/rollback errors retained, no helpergroup/PIDreuse. Real1101 postforkfault/1120
  noSTDIO native control added; old21ordinary testAST/decorators exact. This is SOURCE ONLY:
  native21+UTF8 and ordered16rootcontrols NEXT, no invented passed count.
  Supplemental harnessdc4d5a6c uses same pinned image/resources/slots/network-none with
  explicit user0:0 for root-only kernel proof; normal uid1000 gate unchanged. Root-frozen
  image-root-plan must bind exacthead/gate/helper/test/ready/nativeplan/ordered16IDs.
  Public entry stays HELD without actual frozen root SF1/policy composition; all4production
  pins UNKNOWN. No existing server/manifest/profile/runner edits, accounts or router actions.
  SF1/charter/attestation/authorityledger/toolobserver/context/fullIMAGE/P6 OPEN.
'''
 s=s[:a]+new+s[b:]
 row='| Phase6 IMAGE privileged spawn helper |'; lines=s.splitlines();ix=[i for i,x in enumerate(lines) if x.startswith(row)];assert len(ix)==1;v=lines[ix[0]].split('|');v[3]=' SOURCE-APPLIED V3ready3e61c1f6/helper1e00ebf3/test1c1c320a onSAMEPR13; static2GREEN/old21ASTexact, positivePIDrollback retainedV2fixes. MVdelta parallel. Nativeordinary21+UTF8/rootexact16 NEXT, no actualcount/fullIMAGE/SF1 acceptance. ';lines[ix[0]]='|'.join(v);s='\n'.join(lines)+'\n'
 if t==p6:
  for name,x in r['files'].items():
   target=p6/name; target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(Path(x['path']).read_bytes())
 assert p.read_bytes()==old;p.write_bytes(s.encode('utf-8'))
 paths=['docs/HANDOFF.md']+list(r['files']) if t==p6 else ['docs/HANDOFF.md']
 for args in [('diff','--check','--',*paths),('add','--',*paths),('commit','-m','feat: add bounded Linux IMAGE spawn helper and rollback controls' if t==p6 else 'docs: record IMAGE helper source adoption and native debt')]:subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=t,check=True)
 branch=git(t,'branch','--show-current');updates.append({'branch':branch,'head':git(t,'rev-parse','HEAD')});(out/'receipt.json').write_text(json.dumps({'ready_sha256':sha(ready),'selection_sha256':sha(selection),'new_files':r['files'],'updates':updates,'native':'PENDING/source only','old65_149_replayed':0},indent=2)+'\n',encoding='utf-8');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
print(json.dumps({'updates':updates,'source':'V3 EXACT2 applied','native':'PENDING'}),flush=True)