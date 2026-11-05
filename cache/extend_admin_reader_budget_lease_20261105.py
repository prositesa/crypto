from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');p=root/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();suffix=' EXACTleaseextensionBEFOREedit: sys/service/admin_reads.py ONLYStoreAdminReads constructor passesitsalreadyvalidated registeredtimeout_ms intoAdminReadRepository, soactualSAMEClock per-callSQL/Pythondeadlineusesrealcallerbudget. No guessedbusy_timeout/default/scalarcap; ALLprojection/risk/authority/methodAST held. PR97/89/87disjointbranch consumeredits retained forlaterordinaryintegration/qualification; no concurrenteditingtheirtrees.';hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 actual admin read isolation CLAIM') or line.startswith('| P5 actual admin read isolation |'):
  if line.startswith('|'):
   c=line.split('|');c[3]=c[3].rstrip()+suffix+' ';lines[i]='|'.join(c)
  else:lines[i]=line+suffix
  hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' مُرّرت ملكية تعديل constructor قارئ الإدارة فقط ضمن المقترح، لإعادة استخدام المهلة الفعلية دون اختراع حد جديد.'
assert hits==2;assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: bind reader proposal lease to actual existing admin budget'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=root,check=True)
