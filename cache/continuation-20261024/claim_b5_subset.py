from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024'
tree=root/'.claude/worktrees/kimi-p6-chatgpt';out=base/'p6-b5-subset-proposal/claim'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
proposal=base/'p6-b5-subset-proposal/proposal.json'
assert sha(proposal)=='02b0570809ce4707a8e5d53c797f92fd7d38014467f68f000d31a8dc10d2646a'
data=json.loads(proposal.read_text(encoding='utf-8'));paths=list(data['tracked_ownership_exact4'])
assert len(paths)==4 and git(tree,'rev-parse','HEAD')=='d0679be6c7c07e69b093812d9c5942d4dffd65ee'
assert git(root,'rev-parse','HEAD')=='8418e19672e20e68251599298dccb5872d20b0f9'
assert not git(tree,'status','--porcelain=v1') and not git(root,'status','--porcelain=v1')
pins={name:data['source_pins_before_claim'][name]['sha256'] for name in paths}
for name,digest in pins.items():assert sha(tree/name)==digest,name
manifest=tree/'src/trader_safebox/data/MANIFEST.toml'
assert sha(manifest)=='25efcf3c9fc8c0fb476c9f86f727387ab449cbc905e538c5ef2292aa3c0db00c'
out.mkdir()
note='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / win-naji: SAME PR13 B5 subset migration CLAIM.
  SI6A8 committed4833b6fe5 and acceptedmain integratedd0679be6c; 8FILE rows added without any
  frozenkind/grant change. ONE SI6A native session22906 on immutable1356file source is RUNNING,
  not yetGREEN; all8source/staticpeer retained. Exact4agentpaths: src/trader_domain/brain_specs.py;
  tests/unit/brain/{test_specs_codex.py,test_specs.py}; tests/safebox/attestd/test_spawn_profile.py.
  Remove only Codex-o/{last_file} perAMD6, add non-authoritative rawprofile/canonical8field subset
  literalpins; directB5/profile equality replaces temporarydelta. All other ProviderSpec ABI,
  env/status/version/login/parser/prep/B6/profileproduction bytes preserved. L0 no SAFE_BOX read.
  ROOT owns MANIFEST update of this1existingFILE testrow only. Source afterclaimcommit+sync.
  No2327/145/97/70/whole128 replay for thisdelta; only changedargv/binding/native controls.
  PR10 finalgate18911 and E0 finalgate53913 eachRUNNING once, priorfocusedproofs retained.
  Phase4 CLOSED/PUBLISHED/MERGED; realIMAGE/server/release/custody/attestation/full5/6 OPEN.
'''
heads={}
for place,branch in [(tree,'kimi/p6-chatgpt-provider'),(root,'claude/project-status-remaining-dd262f')]:
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+note,1)
 row='| Phase6 B5 profile subset migration | win-naji; Codex01a16a93 ROOT / handoff_audit; SAME PR13 | Exact4paths CLAIMED; ROOT1MANIFEST row only; AMD6 no-output-file and literalmirrorpins. Source aftersync; no wholecohort replay. |'
 assert not any(x.startswith('| Phase6 B5 profile subset migration |') for x in after.splitlines())
 old=next(x for x in after.splitlines() if x.startswith('| Phase6 B6/SI6A protocol/profile preparation |'))
 after=after.replace(old,old+'\n'+row,1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert git(place,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim B5 mirror pin and Codex no-file migration'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
with (out/'receipt.json').open('x',encoding='utf-8') as f:json.dump({'heads':heads,'paths':pins,'manifest_preimage_sha256':sha(manifest),'root_manifest_delta':'only existing test_spawn_profile FILE digest after sourcefreeze','release':'WAIT_SUCCESSFUL_SYNC','phase_acceptance':False},f,indent=2)
print(json.dumps(heads),flush=True)
