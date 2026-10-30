from pathlib import Path
import json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); branch=root/'.claude/worktrees/wf_9d669769-6a3-9'
branch_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=branch,encoding='utf-8').strip()
assert subprocess.check_output(['git','status','--porcelain'],cwd=root,encoding='utf-8').strip()==''
source=(branch/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
current=next(l for l in source if l.startswith('- **P6 integrated startup CURRENT CLAIM'))
row_names=('P6 parallel Core control and account-context relay','P6 parallel IMAGE installed-provider projection','P6 parallel SI7 charter persistence and authenticated acts','P6 IMAGE transport policy and trusted startup budgets','P6 Core link idle and frame deadline semantics','P6 program wheel packaging input qualification')
rows=[next(l for l in source if l.startswith('| '+name+' |')) for name in row_names]
h=root/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines()
i=next(i for i,l in enumerate(lines) if l.startswith('- **Phase 6 CURRENT FULL CLOSURE')); lines[i]=current.replace('- **P6 integrated startup CURRENT CLAIM','- **Phase 6 CURRENT FULL CLOSURE',1)+' CANONICALpointerONLYtoPR48'+branch_head+'; source stays branch, unfinishedPR not merged. RootSafeBoxctime repair actual21PASS977691c2 on55c source; session35529 publishedSI5 architecture thenaffectedproducer/client on4de has no terminalverdict yet.'
for row,name in zip(rows,row_names,strict=True):
 matches=[i for i,l in enumerate(lines) if l.startswith('| '+name+' |')]
 if matches: assert len(matches)==1; lines[matches[0]]=row
 else:
  i=next(i for i,l in enumerate(lines) if l.startswith('| Phase 6 full closure (')); lines.insert(i+1,row)
i=next(i for i,l in enumerate(lines) if l.startswith('## ملخص للمستخدم')); j=i+2
newsummary='- 2026-10-30 (ROOT الحالي): يعمل التوازي داخل السادسة علىCoreوالحسابات، والصورة والبصمات، وSafeBoxوالميثاق بملفات منفصلة. PR48حفظإصلاحالخمول8ناجحة، وسياسةالتشغيل244ناجحة و12شاهدRootللصورة. فشل توقيت شاهدSafeBoxمحفوظوإصلاحهقيدالفحص. SI5المنشورمدمجفيالفرعفقطوفحصالربطباقٍ. السادسةكاملةمفتوحة، ثم7ثم8؛ كيميمتوقفولايراسل.'
if lines[j].startswith('- 2026-10-30 (ROOT الحالي):'): lines[j]=newsummary
else: lines.insert(j,newsummary)
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
a=root/'docs/spec/readme-answers.md'; text=a.read_text(encoding='utf-8'); marker='## 2026-10-30: التوازي داخل المرحلة السادسة'; branch_answers=(branch/'docs/spec/readme-answers.md').read_text(encoding='utf-8')
changed_answers=False
if marker not in text:
 section=branch_answers[branch_answers.index(marker):]; nexthead=section.find('\n## ',len(marker)); section=section[:nexthead] if nexthead>=0 else section
 a.write_text(text.rstrip()+'\n\n'+section.rstrip()+'\n',encoding='utf-8',newline='\n'); changed_answers=True
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md'); ml=memory.read_text(encoding='utf-8').splitlines()
prefix='CURRENT2026-10-30 user transfer:'; found=[i for i,l in enumerate(ml) if l.startswith(prefix)]; assert len(found)==1
ml[found[0]]=prefix+' ROOT01a187fc/win-naji ownswhole6then7then8; no Kimi messaging/quota. PR48source4de760cb2 (ordinarypublishedSI5exact060b internalmerge, no mainacceptance), policyfd41, testctime55c. UserNOWparallelWITHIN6 committed070984013: 3RUNNING sameworkers/disjointleases corecontrol2newfiles; IMAGEprojection4newfiles; SI7charter3new+ledger/webreleasedafter4de. ROOTGit/docs/MF/grants/gates/release. Corelinkf75/fc826 actualB8PASS404ccf1f original1FAILretained; review314eIR01–07closed/IR08dispositionpending. Policy244PASS292e0d59 +ImageRoot12PASS eea5de6b; SBoxRoot65ddREDfixturectimesametick, repairactualwrites/existingSBSystemClock/noassertionrelax55c, session36665 pending. RealARMwheelDATAfd41context22/reproducible2 held/noARMexec. ExactpublishedSI5MF/grants/restrictedpinsunionall1936sourceverified, nativearch9thenSI6Aaffected35529 pending. SharedNow/rows haveevidence/owners/next; no wholestage/source fullgateupgrade. Actualcharterapprovedartifact/accountHOME/status/Corepins/RuntimeInputs/SI9confirmedexport/currentwheel/ARMrootP0/fullgates/review/merge/release-deployOPEN. Canonicalmainpointeronly updated; no newmemory/worktree, no secrets/LIVE/paid or RouterOSact. LatestordinarysyncLOCK_BUSY respected; directbranchpushnormal. Previouscheckpoints historical.'
memory.write_text('\n'.join(ml)+'\n',encoding='utf-8',newline='\n')
args=['git','add','docs/HANDOFF.md']+(['docs/spec/readme-answers.md'] if changed_answers else [])
for argv in (args,['git','commit','-m','docs(p6): coordinate three Phase 6 owners and exact prerequisite proofs'],['git','push','origin','main']): subprocess.run(argv,cwd=root,check=True)
print(json.dumps({'branch_head':branch_head,'canonical_pointer_committed':True,'shared_existing_memory_updated':True}))
