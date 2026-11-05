from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');p=root/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();note=' ActualcacheproposalSOURCE_READY_HELD4ce89451 FINAL423beforecoord/WHOLE188testa429byteexact/staticRuff+mypy7GREEN/NATIVEUNRUN. Independentreviewf472d900 +supplement2606e91b OPEN P2 ADMIN-ISO-01: ReadercapturesoldClock whileOwner.currentClock computesdeadline/audit timestamp; alivechecksclosedonly, equalreadingreplacement/inflightdrift notfenced. SAMEauthorp6 successor ownsfixunderexisting7filelease BEFOREedits: captureoriginalClock/settings/schema/nativeStore/writergeneration identity checks atadmission/worker/finalreturn +genuineforeignClockcontrol; preserve423original+all188AST/assertions beforeappend. No nativeRED/originalgatecauseclaim. Cancellation shield/perjobEvent assessed no confirmedneverstartleak; hugeJSON/kernelIO/syncclose/oldbudgetfixtures/timeoutoracledisposition debtsOPEN. NaturalreusableStoreproducerAPIs requireowncompletecontracts/tests/review/gates, not permissiontoarbitrarilydivide423. No adoption/minify/drop/fullphaseclaim.';hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 actual admin read isolation CLAIM'):
  lines[i]=line+note;hits+=1
 elif line.startswith('| P5 actual admin read isolation |'):
  c=line.split('|');c[3]=c[3].rstrip()+note+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]+=' مقترح عزل القارئ423 سطرًا محجوز بالحجم؛ المراجعة كشفت خلل ربط الساعة ADMIN-ISO-01، ويُصلح في المقترح قبل اعتماده.'
assert hits==2;assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: preserve reader proposal and assign confirmed clock binding repair'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=root,check=True)
