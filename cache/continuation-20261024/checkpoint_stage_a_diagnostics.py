from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=root/'.claude/worktrees/codex-kr6-public-foundation';out=base/'kr6-foundation/final-gate-integrated/diagnostic-root-checkpoint'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
ready=base/'kr6-foundation/final-gate-integrated/diagnostic-applied/source-ready.json'
assert sha(ready)=='8f9cd61bfd19b016359ad9c14115278f36f0281c1aea4c9e305a6c5ec8e4d6af'
file='tests/unit/ctl/test_stage_a_wiring.py'
assert sha(tree/file)=='a535939cbcae90bbec09e391b1e069f4e3baac1dcfc10f4104c52ed78f273975'
assert git(tree,'rev-parse','HEAD')=='6271ce4b2d6f52e1f77a6cb812459ff5337ee936'
assert git(tree,'diff','--name-only')==file and not git(tree,'diff','--cached','--name-only')
assert not out.exists();out.mkdir()
archive=base/'linux-archives/KR6-FOUNDATION-INTEGRATED'
pins=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))['files']
production={n:d for n,d in pins.items() if n.startswith('src/')}
for name,digest in production.items():assert sha(tree/name)==digest,name
oldast=ast.parse((archive/'source'/file).read_bytes());newast=ast.parse((tree/file).read_bytes())
assert [ast.dump(n.test) for n in ast.walk(oldast) if isinstance(n,ast.Assert)]==[ast.dump(n.test) for n in ast.walk(newast) if isinstance(n,ast.Assert)]
receipt={'reviewer':'Codex01a16a93 ROOT independent of kr4_review author','source_sha256':sha(tree/file),'existing_assertion_conditions_exact':True,'all_production_blobs_exact':len(production),'review':'only failure-context diagnostics; structured market/clock/pool snapshots are labelled AFTER failure, original traceback bracket reads exact typed native fields only, caught refusal/cause text retained; no data/header/config/secret dump','original_gate':'RED6_NEW_UNRESOLVED','new_native_runs':0,'fix_claim':False}
(out/'independent-review.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
state='Diagnostic-only sourcecheckpoint a535939c/source-ready8f9cd61b/staticGREEN/ROOTpeer. Every original assertion condition and all production blobs exact to failedb3dd. NEXT exact6newfailed nodes once; original whole gate remainsRED, no cause/fix/fullacceptance claim.'
updates=[]
for t in (tree,root):
    p=t/'docs/HANDOFF.md';raw=p.read_bytes();(out/(t.name+'.HANDOFF.before.md')).write_bytes(raw)
    text=(root/'docs/HANDOFF.md').read_text(encoding='utf-8') if t==tree else raw.decode('utf-8')
    a=text.index('- **Current focused successor claims');b=text.index('- **Phase4 CLOSED',a)
    text=text[:a]+'''- **Current source ownership:** PR10 kr4_review diagnostic1path a535939c frozen,
  ROOTpeer/wholeproduction/oldassertions exact. Six original failed nodes selected NEXT;
  original whole gateRED preserved, no cause/fix claim. PR15 twoUserEvent files active
  with mv14c_review aftersync68147. ROOT owns Git/docs and exact frozen-source checkpoints.
  E1 fixture correction4dc89dddd has one native run73517 selecting only5failed cases;
  retain143actual successes. PolicyPR16merged/main0d8f68d6 received all4branches.
'''+text[b:]
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if line.startswith('| KR6 final-gate Stage A failure diagnostics |'):
            parts=line.split('|');parts[3]=' '+state+' ';lines[i]='|'.join(parts)
    text='\n'.join(lines)+'\n'
    assert p.read_bytes()==raw;p.write_text(text,encoding='utf-8',newline='\n')
    files=[file,'docs/HANDOFF.md'] if t==tree else ['docs/HANDOFF.md']
    subprocess.run(['git','-c','core.fsmonitor=false','add','--',*files],cwd=t,check=True)
    assert set(git(t,'diff','--cached','--name-only').splitlines())==set(files)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','test: retain Stage A assertions and expose failure-only native diagnostics' if t==tree else 'docs: track exact diagnostic checkpoint without claiming a repair'],cwd=t,check=True)
    head=git(t,'rev-parse','HEAD');branch=git(t,'branch','--show-current')
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
    updates.append({'branch':branch,'head':head})
receipt['updates']=updates;(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipt),flush=True)
