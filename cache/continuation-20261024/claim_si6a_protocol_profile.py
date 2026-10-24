from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/kimi-p6-chatgpt'
base=root/'.cache/continuation-20261024/p6-b6-component/si6a-readonly-inventory'
proposal=base/'ownership-proposal.json'
assert hashlib.sha256(proposal.read_bytes()).hexdigest()=='a7406f92631516e517a5873526dd461f355e798f45574262b0dba00bbfe911b2'
paths=[f'src/trader_safebox/attestd/{name}' for name in ['__init__.py','protocol.py','spawn_profile.py','data/__init__.py','data/deciders.toml']]+[f'tests/safebox/attestd/{name}' for name in ['__init__.py','test_protocol.py','test_spawn_profile.py']]
manifest='src/trader_safebox/data/MANIFEST.toml'
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
assert git(tree,'branch','--show-current')=='kimi/p6-chatgpt-provider'
assert git(tree,'rev-parse','HEAD')=='a81ed4de72f6f87c98753155eb28b2fe683b29af'
assert not git(tree,'status','--porcelain=v1')
assert git(root,'branch','--show-current')=='claude/project-status-remaining-dd262f'
assert not git(root,'status','--porcelain=v1')
for name in paths:assert not (tree/name).exists(),name
preimage=(tree/manifest).read_bytes()
block='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / win-naji: SAME Phase6 B6/SI6A protocol-profile CLAIM.
  Existing B6component8paths sourcea81 native70GREEN retained; no repeated145/97/70 cohorts.
  Readonly inventory51926731 plus qualifiedsync missingcache ownershipproposala7406f92 found
  reusable SAFE_BOX wire.AttestFrame/AuthorityStatementV1 and peers.toml attest.sock1120,
  not local attestd/server/spawn_profile/IMAGE. Existing SI3candidate/work/review paths are
  separatevault/clock/closure work, not rebuilt/restored or called absent globally.
  Continue SAME PR13 .claude/worktrees/kimi-p6-chatgpt, exact8NEW agent paths:
  src/trader_safebox/attestd/{__init__.py,protocol.py,spawn_profile.py,data/__init__.py,data/deciders.toml};
  tests/safebox/attestd/{__init__.py,test_protocol.py,test_spawn_profile.py}.
  ROOT exclusively owns src/trader_safebox/data/MANIFEST.toml FILE rows for these8 only; no
  frozenkind/oracle/grant/scope suppression. SB_PACKAGES already contains whole SAFE_BOX;
  import-stdlib/manifest-exact/scope/census controls remain required, native after coherentpins.
  Implement pure stdlib strict call.run {call_id,episode_id,kind,role,model,body}, peer-bound;
  provider/UID/argv/env/home/limits belong trusted pinnedprofile, never supplied by body.
  Parse trustedprofile bytes and retain unknownrelease/tree hashes as HELD, no fabricatedpin.
  Body system_text/user_text remain untrustedcoreinput, never authoritativecharter_core;
  later attestd fetches charter and hashes exact written/read bytes before any answer.
  No socket/exec/SCM_RIGHTS/processauthority/CallPortadapter in this8path slice. Existing
  BrainCallRequest lacks episode_id/kind: cycle_id is not episode_id, PROBE is not FINAL;
  later adapter requires trustedowner context, not guessedmapping or runner-sentAttestFrame.
  SI6/B10 prerequisites/server/IMAGE/slots/FDcustody/RSS/caps/timeout/authority.register remain
  explicit before fullSI6A/B6/S09/Phase6 acceptance. AMD6/PC2-14 and Codexwithout-o govern.
  Source only afterclaimcommit+sync; ROOT Git/docs/index. No account/capture/paidmodel/deploy.
'''
heads={}
for place,branch in [(tree,'kimi/p6-chatgpt-provider'),(root,'claude/project-status-remaining-dd262f')]:
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
 assert 'SAME Phase6 B6/SI6A protocol-profile CLAIM.' not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 old=next(x for x in after.splitlines() if x.startswith('| Linux SAFE BOX foundation (existing SI3/SI7) |'))
 row='| Phase6 B6/SI6A protocol/profile preparation | win-naji; Codex01a16a93 ROOT / handoff_audit; SAME PR13 | Exact8newpaths CLAIMED; ROOT MANIFEST rows only. Pure peer-bound protocol/trustedprofiles; source release aftersync, actualserver/IMAGE/SI6/B10/fullacceptance OPEN. |'
 after=after.replace(old,old+'\n'+row,1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert git(place,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim peer-bound attestd protocol and frozen profile foundation'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
with (base/'claim.json').open('x',encoding='utf-8') as f:
 json.dump({'heads':heads,'agent_new_paths':paths,'root_manifest':manifest,'manifest_preimage_sha256':hashlib.sha256(preimage).hexdigest(),'release':'WAIT_SUCCESSFUL_SYNC','phase_acceptance':False},f,indent=2)
print(json.dumps(heads),flush=True)
