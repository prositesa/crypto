from pathlib import Path
import datetime
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-image-input-identity';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union';before='d7831991acc32cd96aef9c5c04cfb45b042df9fd';target='770e660ba25854d874dc14fa327d490c4fa19147'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==before and not git('status','--porcelain')
for name in ['AGENTS.md','docs/HANDOFF.md']:
    for role,head in [('ours',before),('theirs',target)]:(Q/('LATEST_'+name.split('/')[-1]+'_'+role+'.bin')).write_bytes(git('show',head+':'+name))
result=subprocess.run(['git','merge','--no-commit','--no-ff',target],cwd=W,capture_output=True,encoding='utf-8');(Q/'LATEST_DEPENDENCY_MERGE.log').write_text(result.stdout+result.stderr,encoding='utf-8');unmerged=git('ls-files','-u').decode('utf-8');(Q/'LATEST_DEPENDENCY_STAGES.txt').write_text(unmerged,encoding='utf-8');conflicts={line.split('\t',1)[1] for line in unmerged.splitlines()};assert conflicts<={'AGENTS.md','docs/HANDOFF.md'}
for name in conflicts:
    for stage in (1,2,3):(Q/(name.split('/')[-1]+f'_latest_stage{stage}.bin')).write_bytes(git('show',f':{stage}:'+name))
for name in ['AGENTS.md','docs/HANDOFF.md']:(W/name).write_bytes((R/name).read_bytes())
F='tests/unit/deploy/test_entrypoint_static.py';assert (W/F).read_bytes()==git('show',target+':'+F);assert b'payload_boundary' in (W/F).read_bytes()
for f in ['scripts/container_checks.py','tests/unit/deploy/test_container_checks.py']:assert (W/f).read_bytes()==git('show',before+':'+f)
proof={'before':before,'ordinary_dependency':target,'conflicts':sorted(conflicts),'resolution':'Bothoriginals+all1/2/3 saved, newer currentcanonical instructions/board adopted. Source136census2 bytes unchangedd783; originalR1fixedentry+allE11fixture bytes inheritedexact770.','native':'UNRUN','scope':'Dependencyintegrationonly, upcomingtrackedIMAGEtemplate cause remainsOPEN'};(Q/'LATEST_DEPENDENCY_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';prior=p.read_bytes();hf=prior.decode('utf-8').replace('\r\n','\n');marker='## Now (current entries only)\n\n';assert hf.count(marker)==1;stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: Root SAME136 ordinary770 dependency integrated, originalR1payloadfixed+E11fixture10 bytesexact, source136strictcensus2 exactd783; onlyAGENTS/HF conflictstages retained/currentcanonicalrulesadopted. No oldR1 leftinunion, no native/gateGREEN inferred. Actualtrackedbootstrap missing cause nextRoot-ownedsource-template rename, no broadersecretwhitelist/runtimepathchange.\n',1);lines=hf.splitlines();idx=next(i for i,x in enumerate(lines) if x.startswith('| TRAIN7 PR136 container context union repair |'));lines[idx]='| TRAIN7 PR136 container context union repair | Root01a187fc / win-naji / SAME136latest770 dependency | Ordinary770 actualR1fixed+fixture10 dependency integrated, sourcecensus2 exactd783/source review0 retained; currentcanonicalAGENTS/HF conflicts only preservedallstages. Native/currentPG/failed+affected/fulltrain OPEN; trackedIMAGEbootstrap name collision fixnext underRootlease, no runtime/build/deploy. |';hf='\n'.join(lines)+'\n';assert p.read_bytes()==prior;p.write_text(hf,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--','AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','merge: bring reviewed entrypoint and account fixtures into image input carrier'],['git','push','origin','codex/p6-image-input-identity']]:subprocess.run(command,cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip();(Q/'LATEST_DEPENDENCY_COMMIT.json').write_text(json.dumps({'head':head,'parents':git('show','-s','--format=%P','HEAD').decode().strip(),'native':'UNRUN'},indent=2)+'\n',encoding='utf-8');print(head)
