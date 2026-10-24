from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'kr6-foundation/stage-a-diagnostic-native-review'
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
run=base/'linux-archives/KR6-STAGE-A-DIAGNOSTIC/KR6-STAGE-A-DIAGNOSTIC-NATIVE'
res=json.loads((run/'result.json').read_text(encoding='utf-8'))
assert res['exit']==0 and res['source_unchanged'] is True
assert res['log_sha256']=='da5b9e7a74bf040fc7ac634534b47f1ce34fb12d9c81283e0d7060332a9c27b5'
stats=json.loads(next(x.removeprefix('LINUX-GATE-RESULT ') for x in (run/'run.log').read_text(encoding='utf-8').splitlines() if x.startswith('LINUX-GATE-RESULT ')))
assert stats['steps']['pytest-B']['report']['outcomes']=={'passed':6}
assert not out.exists();out.mkdir()
updates=[]
for tree in (root/'.claude/worktrees/codex-kr6-public-foundation',root):
    p=tree/'docs/HANDOFF.md';raw=p.read_bytes();(out/(tree.name+'.HANDOFF.before.md')).write_bytes(raw)
    text=(root/'docs/HANDOFF.md').read_text(encoding='utf-8') if tree!=root else raw.decode('utf-8')
    a=text.index('- **Current source ownership:**');b=text.index('- **Phase4 CLOSED',a)
    text=text[:a]+'''- **Current source ownership:** PR10 StageA diagnostic-only source5c918ba6 completed
  actual6LinuxPASS/all1291pins unchanged/rawda5b9e7a. The original full-gate6failures did
  NOT reproduce in this focused run; no failure-only context fired, no product fix or
  full-gate GREEN claimed. OriginalRED/source/trace preserved; no further replay launched.
  ROOT owns unresolved causal diagnosis. PR14 originalRED2under handoff_audit diagnosis.
  PR15 UserEvent2files frozen9c0276d9 (133static expected/native0), kr4_review peer reading;
  MV proposes exact type-only scope/events ABI, ROOT owns metadata/Git/shared docs.
  Models/ports qualified148case union CLOSED; events/mutations/finalE1/fullPhase5 remain OPEN.
'''+text[b:]
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if line.startswith('| KR6 final-gate Stage A failure diagnostics |'):
            parts=line.split('|');parts[3]=' Diagnostic-only5c918ba6 actual6LinuxPASS/1291pins unchanged/rawda5b9e7a; original whole-gate6failures NOT REPRODUCED. Failure-only context did not fire; cause/product fix/fullgateGREEN NOT proved. OriginalRED/raw02377b77 retained. ROOT causal-diagnosis next; no extra replay. ';lines[i]='|'.join(parts)
    text='\n'.join(lines)+'\n'
    assert p.read_bytes()==raw;p.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: preserve red gate and qualify focused Stage A nonreproduction'],cwd=tree,check=True)
    head=git(tree,'rev-parse','HEAD');branch=git(tree,'branch','--show-current');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
    updates.append({'branch':branch,'head':head})
receipt={'focused_diagnostic':res,'actual_passes':6,'original_gate':'RED_UNRESOLVED','failure_only_context_triggered':False,'product_fix_proved':False,'no_retry_launched':True,'updates':updates}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipt),flush=True)
