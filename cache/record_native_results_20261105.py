from pathlib import Path
import subprocess
ROOT=Path('C:/Users/NSDAA/CRYPTO')
items=[('gate-timeout-producer','P5 AM5 actual gate timeout producer','P5 actual gate timeout producer','Actualsource f570718c: x86 and router ARM20PASS (logs6fa0f356/dbeb8f18), archive P5-GATE-TIMEOUT-PRODUCER-FIRST identity held before/after. Source review5814c160 CLOSED0. Clock deadlines use exact Python integer arithmetic; no invented INT64 overflow cap. Fullcurrent gates/actualBybit consumer binding/verifiedmerge pending; PR98DRAFT, phase5/6 OPEN.'),('risk-status-service','P5 E17 risk.status service projection','P5 risk.status service projection','Actualsource29215b80: x86 and router ARM191PASS (logs470f6cfc/2c08dc25), archive P5-RISK-STATUS-SERVICE-FIRST identity held before/after. Source review1c83bea3 CLOSED0. Actualfiniteowner/runtime binding and wholecurrent gates/verifiedmerge remain OPEN; sync port fixture passes do not prove bounded asyncCoreloop. PR97DRAFT, phase5/6 OPEN.')]
def update(tree,main=False):
 p=tree/'docs/HANDOFF.md'; text=p.read_text(encoding='utf-8'); lines=text.splitlines()
 for _,now,row,result in items:
  if not main and tree.name!=_: continue
  found=False
  for i,line in enumerate(lines):
   if line.startswith('- **'+now):
    lines[i]=line+' TERMINAL2026-11-05: '+result; found=True
   elif line.startswith('| '+row+' |'):
    cells=line.split('|'); cells[3]=' '+result+' '; lines[i]='|'.join(cells)
  assert found, (tree,now)
 for i,line in enumerate(lines):
  if line.startswith('- ROOT current2026-11-05:'):
   lines[i]=line+' Latest: GateTimeout20PASS and Risk.status191PASS EACH x86+nativeARM, source reviews CLOSED0; both remain Draft/currentfullgates+realruntimebinding OPEN.'
 p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for name,*_ in items:
 tree=ROOT/'.claude/worktrees'/name
 assert not subprocess.check_output(['git','status','--porcelain'],cwd=tree,text=True).strip()
 update(tree)
 subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True)
 subprocess.run(['git','commit','-m','docs: retain native focused results and remaining acceptance debt'],cwd=tree,check=True)
 subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
update(ROOT,True)
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=ROOT,check=True)
subprocess.run(['git','commit','-m','docs: record actual router gate producer and risk status results'],cwd=ROOT,check=True)
subprocess.run(['git','push','origin','main'],cwd=ROOT,check=True)
