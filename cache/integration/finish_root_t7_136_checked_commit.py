from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-image-input-identity';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
assert git('rev-parse','HEAD')=='ca92efbe1a07511ab1fde8a491534d5e72c6840b'
proof=json.loads((Q/'EXACT_COPY_SOURCE_CAUSE_AND_REMEDY.json').read_text(encoding='utf-8'));files=list(proof['source_sha256'])
before={f:(W/f).read_bytes() for f in files}
for f,digest in proof['source_sha256'].items():assert hashlib.sha256(before[f]).hexdigest()==digest
(Q/'INITIAL_RUFF_FAILURE.log').write_bytes((Q/'CURRENT_RUFF.log').read_bytes())
run=subprocess.run([str(R/'.venv/Scripts/ruff.exe'),'format',*files],cwd=W,capture_output=True,encoding='utf-8');(Q/'FORMAT_REMEDY.log').write_text(run.stdout+run.stderr,encoding='utf-8');assert run.returncode==0
for f,data in before.items():assert ast.dump(ast.parse(data.decode('utf-8')),include_attributes=False)==ast.dump(ast.parse((W/f).read_text(encoding='utf-8')),include_attributes=False)
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*files]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*files]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',*files])]:
    r=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(Q/f'FINAL_{name.upper()}.log').write_text(r.stdout+r.stderr,encoding='utf-8');checks.append({'tool':name,'exit':r.returncode});assert r.returncode==0,(name,r.stdout,r.stderr)
canon=(R/'docs/HANDOFF.md').read_bytes();(Q/'CURRENT_CANONICAL_HANDOFF_ADOPTED.bin').write_bytes(canon);hf=canon.decode('utf-8').replace('\r\n','\n');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');marker='## Now (current entries only)\n\n';assert hf.count(marker)==1
hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: Root SAME136 ordinary142dependency42d81 union resolvedONLY HANDOFF conflict; allstage1/2/3/originalbytes archived, latestcanonical currentboard adopted while obsoletebranch currentrows superseded, originalhistoryretained. Exact sourceidentity adds safebox_state onlyatEND soV1first13 unchanged; generatedCORE_SUBSETS boundoriginal contextproducer +exactCOPY/report/bakedhashscope, now8artifacts. ActualoldfunctionHOSTDATArefused, newfunctionexactclosurePASS and3missing-source/bootstrap/subset refuse; NOTnative/imagebuild. CurrenttwoRuff/format/mypyGREEN, newmissing_subset control; alloriginalfixture goals preserved, Rule48samefix. Initial104columnRuff failure preserved, formattingonlywholeASTexact. Native/fulltrain/review OPEN, no mergeACK.\n',1)
lines=hf.splitlines();at=next(i for i,x in enumerate(lines) if x.startswith('| TRAIN7 PR136 container context union repair |'));lines[at]='| TRAIN7 PR136 container context union repair | Root01a187fc personally / win-naji / SAME136 | Ordinary14242d81 dependency integrated; allproduct files merged without conflicts, HFOld/current/stages archived/currentcanonical board preserved. Actual3nativeunion causes repaired exactSOURCE/COPY/report/core-subsets identity; legacyV1first13 exact, originalstrictrefusals +newmissing_subset. HostexactAST DATA oldrefused/newclosed census/missing3refused, Ruff/format/mypy2GREEN. Native/currentPG/fulltrain/review OPEN; no image build/deploy or broadallowlist. |';hf='\n'.join(lines)+'\n';(W/'docs/HANDOFF.md').write_text(hf,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md','AGENTS.md',*files],['git','commit','-m','merge: integrate current image dependency and close exact context provenance census'],['git','push','origin','codex/p6-image-input-identity']]:subprocess.run(command,cwd=W,check=True)
proof['head']=git('rev-parse','HEAD');proof['checks']=checks;proof['source_sha256']={f:hashlib.sha256((W/f).read_bytes()).hexdigest() for f in files};(Q/'SOURCE_COMMIT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({'head':proof['head'],'checks':checks,'native':'UNRUN'}))
