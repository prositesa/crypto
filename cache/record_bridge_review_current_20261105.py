from pathlib import Path
import subprocess, hashlib
root=Path('C:/Users/NSDAA/CRYPTO')
report=root/'.cache/p6-full-closure/p5-native-entry-admission-20261104/independent-review-PR94-bridge-current-20261105.json'
assert hashlib.sha256(report.read_bytes()).hexdigest()=='dacb94a66bc9ea3c6a7967f4603ae077b818451f6969ae5f6b97cc3764026fbc'
result='PR94 currenta01080 ordinarymain integration ownBridge2pins exactdaacc, independentintegratedreview dacb94a6 CLOSED0; actualcriticalnativefixtures/import/data/config/grants/plans held, original12PASS EACH reusable ONLYdirectBridge scope. EnumeratedBybit/OKXclassifier changes stillneedcurrentarchitecture/consumerqualification. Actual378ALLtracked datedbb3b; DRAFT/noautomergeready. Currentaffectedarchitecture/fullgate/dependencyqualification/finalsize/expectedhead/verifiedmerge OPEN; dependentPR101 actualEngine recheck/D10 repair not inferred fromBridge. No fullfiniteEngine/runtime/phase5/6 acceptance.'
for tree in [root/'.claude/worktrees/project-status-remaining-dd262f',root]:
 assert subprocess.check_output(['git','status','--porcelain'],cwd=tree)==b''
 p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  if line.startswith('- **P5 E17 actual native EntryAdmission bridge'):
   lines[i]='- **P5 E17 actual native EntryAdmission bridge CURRENT (Codex successor / win-naji; PR94DRAFT):** '+result;hits+=1
  elif line.startswith('| P5 E17 actual EntryAdmission bridge |'):
   cols=line.split('|');cols[3]=' '+result+' ';lines[i]='|'.join(cols);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):
   lines[i]=line+' '+result;hits+=1
 assert hits==3,hits
 p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True)
 subprocess.run(['git','commit','-m','docs: close bounded bridge integrated review and retain whole-gate debt'],cwd=tree,check=True)
 subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
