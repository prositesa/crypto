from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
for name in ['snapshot-replay-scope','wf_9d669769-6a3-9']:
 tree=root/'.claude/worktrees'/name;p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  if name=='snapshot-replay-scope':
   if line.startswith('- نطاق إعادة التحقق داخل اللقطة:'):
    lines[i]='- نطاق اللقطة PR100: نجحت ١٣ حالة على كل منصة، وأُغلقت مراجعة المصدر والنتائج2cdef38c. القراءة الأصلية بمهلة٥٠٠ms نجحت على الجهازين في التكامل866fd؛ فحص٤٣ حالة متأثرة والبوابات والاعتمادات والدمج ما زالت مفتوحة. لا إغلاق كامل٥/٦.';hits+=1
   elif line.startswith('| P5 owned snapshot replay scope |'):
    c=line.split('|');c[3]=' Actual95ff source339/full346vsb863, NEW13PASS EACH4414/5ff9/sourceheld. Actualsource/native supplement2cdefCLOSED0; composed866fd original251test/500 unchanged and positive1PASS EACHe63d/7b41. DependentPR100SIZE_HELD/currentaffected43/gates/runtimefiniteowner/merge OPEN. ';lines[i]='|'.join(c);hits+=1
   elif line.startswith('- **P5 owned snapshot replay scope CURRENT'):
    lines[i]=line.replace('no ARM500 improvement claim.','No direct95ff-only500 claim; actual866fd composition original500PASS each.').replace('NEXT Root PR91 adopts unchanged95ff producer into original500 witness, qualifies dependencies/affected oldoracles/fullgates;','NEXT Root affected43/currentgates/dependencymerge qualification;');hits+=1
  else:
   if line.startswith('## ملخص للمستخدم'):
    lines[i]=line+'\n\n- اختبارات موت العملية الأصلية: إصلاح532 اجتاز٤ حالات على كل منصة ومراجعته المحدودةb2b5 أُغلقت؛ المنتج التشغيلي غير المدمج وتنظيف الطفل غير المسجل وP0 وبوابات السادسة تبقى مفتوحة.';hits+=1
   elif line.startswith('- **P6 actual worker parent-death kernel controls') or line.startswith('| P6 connection-worker parent death kernel controls |'):hits+=1
 assert hits==3,(name,hits)
 p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True)
 subprocess.run(['git','commit','-m','docs: align review summary and exact current task board'],cwd=tree,check=True)
 subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
