from pathlib import Path
import hashlib
import json
import subprocess
import tomllib

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=root/'.claude/worktrees/kimi-p6-chatgpt'
out=base/'p6-b5-subset-implementation/root-checkpoint'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
ready=base/'p6-b5-subset-implementation/source-ready.json';assert sha(ready)=='2d60a87a8df8412ac30fe2a201ee04491ca9a411d189e22104888202efc559d9'
data=json.loads(ready.read_text(encoding='utf-8'));pins=data['owned_pins']
assert git('rev-parse','HEAD')=='448194f23bfa85628f0dd1c2633871aa0d7a575e'
assert not git('diff','--cached','--name-only')
assert set(git('diff','--name-only').splitlines())==set(pins)
for name,digest in {**pins,**data['preserved_dependency_pins']}.items():assert sha(tree/name)==digest,name
manifest=tree/'src/trader_safebox/data/MANIFEST.toml';raw=manifest.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='25efcf3c9fc8c0fb476c9f86f727387ab449cbc905e538c5ef2292aa3c0db00c'
before=tomllib.loads(raw.decode('utf-8'));file=data['root_only_MANIFEST_update']['existing_FILE']
old=next(r for r in before['file'] if r['path']==file);assert old['kind']=='FILE'
oldrow='path = '+json.dumps(file)+'\nkind = "FILE"\nsha256 = '+json.dumps(old['sha256'])
newrow=oldrow.replace(old['sha256'],pins[file]);text=raw.decode('utf-8');assert text.count(oldrow)==1
out.mkdir();(out/'MANIFEST.before.toml').write_bytes(raw)
assert manifest.read_bytes()==raw
manifest.write_text(text.replace(oldrow,newrow,1),encoding='utf-8',newline='\n')
after=tomllib.loads(manifest.read_text(encoding='utf-8'));expected=json.loads(json.dumps(before))
next(r for r in expected['file'] if r['path']==file)['sha256']=pins[file]
assert after==expected
p=tree/'docs/HANDOFF.md';hand=p.read_text(encoding='utf-8');marker=next(x for x in hand.splitlines() if x.startswith('## Now ('))+'\n'
note='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / win-naji: B5 exact4source checkpoint.
  AMD6 removesONLYCodex-o/{last_file}; rawprofilec7cbf963 and8fieldsubset70c2f09d literalpins
  bind L0mirror without runtimeSAFE_BOX read/import. All19productionclass/functionASTs exact,
  otherproviderfacts/parser/prep/B6/SI8production/data unchanged; directcomparisonreplacesone
  temporarySI8test. ROOTupdatedONLYits existingFILEtest manifestdigest3269ce95, no kind/grant.
  Static4GREEN/source-ready2d60a87a8df8412ac30fe2a201ee04491ca9a411d189e22104888202efc559d9.
  NEXT immutablearchive+only8namedchangedargv/bindingnativecases, independentpeerpending.
  ActualSI8native149retained with1changedcomparisonselectedagain; no whole128/cohort replay.
  No actualserver/IMAGE/attestation/releasepin/PROBEpromotion or fullPhase6 acceptance.
'''
assert p.read_text(encoding='utf-8')==hand
p.write_text(hand.replace(marker,marker+note,1),encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*pins,'src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md'],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(pins)|{'src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md'}
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','fix: bind B5 mirror and remove Codex answer-file output'],cwd=tree,check=True)
head=git('rev-parse','HEAD');subprocess.run(['git','-c','core.fsmonitor=false','push','origin','kimi/p6-chatgpt-provider'],cwd=tree,check=True)
receipt={'head':head,'pins':pins,'manifest_only_one_existing_FILE_digest_changed':True,'manifest_sha256':sha(manifest),'native':'NEXT8_PENDING','phase_acceptance':False}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(receipt),flush=True)
