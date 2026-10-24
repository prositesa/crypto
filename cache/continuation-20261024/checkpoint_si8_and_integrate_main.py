from pathlib import Path
import hashlib
import json
import subprocess
import tomllib

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024'
tree=root/'.claude/worktrees/kimi-p6-chatgpt';branch='kimi/p6-chatgpt-provider'
old='784e76b07d3003f6c1f864cb7a9ec55b18858752';main='bcdf167c247d69bc2fe3efba9015a9eb42b021dc'
out=base/'p6-si6a-protocol-profile/checkpoint-main-integration'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
def rawgit(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree)
ready_path=base/'p6-si6a-protocol-profile/source-ready.json';rows_path=base/'p6-si6a-protocol-profile/manifest-rows-for-root.json'
assert sha(ready_path)=='421874c6f52c833dcae292ad239f931cc025065518122c73ccbf1ffd1b3783ac'
assert sha(rows_path)=='bf9b07d3c2c367682ffa0d34e54ef0847b012ca1f265dcdfe5817cc69f68c6ab'
ready=json.loads(ready_path.read_text(encoding='utf-8'));rows=json.loads(rows_path.read_text(encoding='utf-8'))['file_rows']
pins=ready['owned_paths'];assert len(pins)==len(rows)==8
assert git('branch','--show-current')==branch and git('rev-parse','HEAD')==old
assert git('rev-parse','origin/main')==main
assert set(git('diff','--name-only').splitlines())==set()
assert not git('diff','--cached','--name-only')
for name,digest in {**pins,**ready['preserved_dependency_pins']}.items():assert sha(tree/name)==digest,name
out.mkdir()
manifest=tree/'src/trader_safebox/data/MANIFEST.toml';original=manifest.read_bytes()
assert hashlib.sha256(original).hexdigest()=='b455825d6cf0d5bde7c5fd6cc85aa3f837a5325ee0206b9cfe7f9a1f21f33069'
(out/'MANIFEST.before.toml').write_bytes(original)
addition='\n# P6 SI6A pure protocol and immutable spawn-profile preparation.\n'
for row in rows:
 assert row['kind']=='FILE' and pins[row['path']]==row['sha256']
 addition+='\n[[file]]\npath = '+json.dumps(row['path'])+'\nkind = "FILE"\nsha256 = '+json.dumps(row['sha256'])+'\n'
assert manifest.read_bytes()==original
manifest.write_bytes(original+addition.encode('utf-8'))
before=tomllib.loads(original.decode('utf-8'));after=tomllib.loads(manifest.read_text(encoding='utf-8'))
assert after['file']==before['file']+rows
assert {k:v for k,v in before.items() if k!='file'}=={k:v for k,v in after.items() if k!='file'}
p=tree/'docs/HANDOFF.md';hand=p.read_text(encoding='utf-8')
marker=next(x for x in hand.splitlines() if x.startswith('## Now ('))+'\n'
note='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / kr4_review / win-naji: SI6A8 source checkpoint.
  SAME PR13 frozen8pureprotocol/profile files plus ROOT8FILE manifestrows only. StaticGREEN,
  independentpeerfbc0ac31fb58834d0054526db8f039bbea12f3a226f0bf80f97059dc1f0aba40 clean;
  nativeNOTYET. Preserve B6actual70/Grok145/corpus97/oldCodex2327, no cohort replay. Next ordinary
  acceptedPhase4main integration, freeze coherent source and only128new+affectedboundary/arch.
  Missing release treepins stayHELD; no exec/server/IMAGE/custody/attestation/authority invented.
  Codex-o B5migration explicitly next claimed4paths. Phase4 CLOSED/MERGED; Phase5/6 OPEN.
'''
assert p.read_text(encoding='utf-8')==hand
p.write_text(hand.replace(marker,marker+note,1),encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*pins,'src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md'],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(pins)|{'src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md'}
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','feat: add peer-bound attestd protocol and trusted spawn profiles'],cwd=tree,check=True)
checkpoint=git('rev-parse','HEAD')
subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
assert not git('status','--porcelain=v1')
r=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit',main],cwd=tree,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(out/'merge.log').write_bytes(r.stdout)
assert r.returncode in {0,1}
unmerged=git('diff','--name-only','--diff-filter=U').splitlines()
allowed={'docs/HANDOFF.md','docs/spec/readme-answers.md','src/trader_safebox/data/MANIFEST.toml'}
for name in unmerged:
 for stage,label in [(1,'base'),(2,'own'),(3,'main')]:
  (out/(Path(name).name+'.'+label)).write_bytes(rawgit('show',f':{stage}:{name}'))
assert set(unmerged)<=allowed,unmerged
for name in unmerged:
 p=tree/name
 if name.endswith('MANIFEST.toml'):
  incoming=rawgit('show',f'{main}:{name}')
  main_toml=tomllib.loads(incoming.decode('utf-8'))
  assert all(row in main_toml['file'] for row in before['file'])
  assert not set(pins)&{row['path'] for row in main_toml['file']}
  p.write_bytes(incoming+addition.encode('utf-8'))
  continue
 lines=p.read_text(encoding='utf-8').splitlines(keepends=True);result=[];i=0
 while i<len(lines):
  if not lines[i].startswith('<<<<<<< '):result.append(lines[i]);i+=1;continue
  mid=next(j for j in range(i+1,len(lines)) if lines[j].rstrip('\n')=='=======')
  end=next(j for j in range(mid+1,len(lines)) if lines[j].startswith('>>>>>>> '))
  own=lines[i+1:mid];incoming=lines[mid+1:end]
  if name=='docs/spec/readme-answers.md':
   assert not own or own==incoming,'Inspect genuine user-decision conflict'
   chosen=incoming
  elif i<20:chosen=incoming
  elif all(not x.strip() or x.startswith('|') for x in own+incoming):
   keys={x.split('|')[1].strip() for x in incoming if x.startswith('|')}
   chosen=incoming+[x for x in own if x.startswith('|') and x.split('|')[1].strip() not in keys]
  elif own==incoming:chosen=own
  else:chosen=own+(['\n'] if own and incoming else [])+incoming
  result.extend(chosen);i=end+1
 p.write_text(''.join(result),encoding='utf-8',newline='\n')
for name,digest in {**pins,**ready['preserved_dependency_pins']}.items():assert sha(tree/name)==digest,name
main_manifest=tomllib.loads(rawgit('show',main+':src/trader_safebox/data/MANIFEST.toml').decode('utf-8'))
merged_manifest=tomllib.loads(manifest.read_text(encoding='utf-8'))
assert merged_manifest['file']==main_manifest['file']+rows
assert {k:v for k,v in main_manifest.items() if k!='file'}=={k:v for k,v in merged_manifest.items() if k!='file'}
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*unmerged],cwd=tree,check=True)
assert not git('diff','--name-only','--diff-filter=U')
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Merge accepted phase4 main into phase6 continuation'],cwd=tree,check=True)
head=git('rev-parse','HEAD');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
with (out/'receipt.json').open('x',encoding='utf-8') as f:json.dump({'checkpoint':checkpoint,'head':head,'main':main,'owned_pins':pins,'dependencies_preserved':ready['preserved_dependency_pins'],'conflicts':unmerged,'manifest_existing_rows_exact':True,'new_rows':8,'native':'NEXT_NOT_YET','phase_acceptance':False},f,indent=2)
print(json.dumps({'checkpoint':checkpoint,'head':head,'new_manifest_sha256':sha(manifest),'new_rows':8,'native':'NEXT_NOT_YET'}),flush=True)
