from pathlib import Path
import datetime
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/c85-si9-d856'
label='ROOT-SI9-ADV12-D856-ARM-A'
prior=json.loads((R/'.cache/integration/receipts/ROOT-SI9-ADV12-D856-ARM.json').read_text(encoding='utf-8'))
assert prior['exit']==2 and prior['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert not (W/'.cache/linux-gate'/label).exists()
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()=='d85690a4d2616d9f32f6f43169dc632eb55cfcda'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
ag=R/'AGENTS.md'; old=ag.read_bytes(); s=old.decode('utf-8')
rule='- Before dispatching a special gate variant, validate its complete command against the frozen parser, including required flags retained from the ordinary command. `router-pytest --root-control` still requires `--leg A|B`; a parser exit before dispatch is UNRUN, never a native failure. Preserve that receipt and use a new label for the corrected command.\n'
assert rule not in s
marker='## 5. Before you stop (or when a usage limit is near)'
assert marker in s and ag.read_bytes()==old
ag.write_bytes(s.replace(marker,rule+'\n'+marker,1).encode('utf-8'))
p=R/'docs/HANDOFF.md'; old=p.read_bytes(); s=old.decode('utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE/ROOT: CORRECTION prior ROOT-SI9-ADV12-D856-ARM parserexit2/CLEAN, no native run directory or control execution: Root omitted required --leg. Receipt retained; actual frozenparser confirms --leg required even root-control. Rule recorded AGENTS samecorrection. STARTONLY new ROOT-SI9-ADV12-D856-ARM-A with --leg A, same clean d856/source/staticreview/currentPG/unchanged inputs, no passedcheck replay; W staysfrozen. Nativecontrol/result/routeB/full5/6 stillOPEN.\n'
marker='## Now (current entries only)\n'; assert marker in s and p.read_bytes()==old
s=s.replace(marker,marker+'\n'+entry,1)
for task in ('P6 SI9 authenticated initialization and recovery','P6 SI9 init, binding verifier, sbox health, ADV-12 key owners'):
    s=s.replace('| '+task+' |', '| '+task+' |',1)
s=s.replace('Root STARTONLY actualARM sbox-installed-adv12 ondedicatedfrozenW;', 'Root parserexit2 UNRUN retained; corrected ARM-A --legA STARTONLY ondedicatedfrozenW;')
p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','AGENTS.md','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Validate required gate flags and dispatch corrected SI9 control'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'router-pytest','--leg','A','--root-control','sbox-installed-adv12','--label',label],cwd=R).returncode)
