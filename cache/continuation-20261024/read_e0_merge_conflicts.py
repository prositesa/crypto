from pathlib import Path
import json

t=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e0-guardrails')
for name in ['docs/HANDOFF.md','docs/spec/readme-answers.md']:
 lines=(t/name).read_text(encoding='utf-8').splitlines();blocks=[]
 for i,line in enumerate(lines):
  if line.startswith('<<<<<<< '):
   m=next(j for j in range(i+1,len(lines)) if lines[j]=='=======')
   e=next(j for j in range(m+1,len(lines)) if lines[j].startswith('>>>>>>> '))
   left=lines[i+1:m];right=lines[m+1:e]
   blocks.append({'line':i+1,'own_lines':len(left),'main_lines':len(right),'own':left if len(left)<30 else left[:3]+['...']+left[-3:],'main':right if len(right)<30 else right[:3]+['...']+right[-3:]})
 print(json.dumps({'path':name,'conflicts':blocks},ensure_ascii=True),flush=True)
