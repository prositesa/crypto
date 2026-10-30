from pathlib import Path
import json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; result=root/'.cache/p6-full-closure/published-si5-integration-20261030/native-first/P6-PUBLISHED-SI5-AFFECTED-4de-result.json'
r=json.loads(result.read_text(encoding='utf-8')); assert r['qualified'] and r['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':54}
note='Current exact prerequisite qualification is complete for its bounded scope: architecture B9/raw2865ac82 plus affected SI6A B54/raw'+r['log_sha256']+' on 4de/1936/ZIPabdb123d; not full phase acceptance. Three disjoint workers continue source and static checks. IMAGE projection additionally binds measured kernel time namespace as well as boot id; actual cross-container RO/P0/time-namespace acceptance remains UNRUN. ROOT next: collect exact worker receipts, integrate owned files with current MF/grants and preserve WIP, then new/affected native checks and the SAME integrated batch reviewer. Last ordinary sync7914 returned LOCK_BUSY, lock respected; direct Git pushes succeeded. Read-only status61952 still pending. No deployment performed.'
summary='- 2026-10-30 (ROOT الحالي): يعمل ثلاثة مساعدين بالتوازي داخل السادسة: ربط Core والحسابات، وبدء الصورة وبصمات المزودين، وSafeBox والميثاق. نجحت فحوص الربط المتأثرة بـSI5 في54حالة، وفحوص المعمارية9، وإصلاح شاهد SafeBox في21تحقق Root. الفحوص السابقة محفوظة؛ المصدر الجديد قيد التنفيذ والفحص. السادسة كاملة مفتوحة، ثم السابعة ثم الثامنة.'
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines()
i=next(i for i,l in enumerate(lines) if l.startswith('- **P6 integrated startup CURRENT CLAIM')); lines[i]+=' '+note
i=next(i for i,l in enumerate(lines) if l.startswith('| Phase 6 full closure (')); lines[i]='| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT01a187fc / win-naji; PR48 | '+note+' |'
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]=summary.replace(' (ROOT الحالي)','')
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): checkpoint verified dependency checks and parallel next steps'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,encoding='utf-8').strip()
assert subprocess.check_output(['git','status','--porcelain'],cwd=root,encoding='utf-8').strip()==''
m=root/'docs/HANDOFF.md'; main=m.read_text(encoding='utf-8').splitlines(); src=h.read_text(encoding='utf-8').splitlines()
i=next(i for i,l in enumerate(main) if l.startswith('- **Phase 6 CURRENT FULL CLOSURE')); main[i]=next(l for l in src if l.startswith('- **P6 integrated startup CURRENT CLAIM')).replace('- **P6 integrated startup CURRENT CLAIM','- **Phase 6 CURRENT FULL CLOSURE',1)+' Canonical pointer only to PR48 '+head+'.'
i=next(i for i,l in enumerate(main) if l.startswith('| Phase 6 full closure (')); main[i]=next(l for l in src if l.startswith('| Phase 6 full closure ('))
i=next(i for i,l in enumerate(main) if l.startswith('- 2026-10-30 (ROOT الحالي):')); main[i]=summary
m.write_text('\n'.join(main)+'\n',encoding='utf-8',newline='\n')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md'); ml=memory.read_text(encoding='utf-8').splitlines(); i=next(i for i,l in enumerate(ml) if l.startswith('CURRENT2026-10-30 user transfer:')); ml[i]+=' Latest docs PR48 '+head+'. '+note; memory.write_text('\n'.join(ml)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): preserve exact parallel handoff and prerequisite results'],['git','push','origin','main']): subprocess.run(a,cwd=root,check=True)
