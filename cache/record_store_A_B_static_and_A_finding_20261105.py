from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');p=root/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();notes={
'| P5 Store cancellable reader snapshots |':' ActualA_READY549ff936 source+WHOLEadditionalStoretest221/static2GREEN/new43casesUNRUN. IRc47bdfb6 OPEN P2 A-SNAPSHOT-01: failednativefixedROLLBACK leavesuncertainReaderopen/reusable. SAMEauthorp6 assignednarrowfixBEFOREedit withinexistingAlease, preserve221/pins/review first; actualSQLiteauthorizerdenyONLYROLLBACK test9d2a7c61, requireReaderretired+freshStore.open_readerhealthy/defaultqueryonly. No fakeSQLdata/nativeRED/hardwallclaim, sourceoldconsumer532/all265unchanged. Addedmandatorycase/source/allcoord<=400orHELD/currentnative/gates/review/merge OPEN.',
'| P5 Store cooperative audit verification |':' ActualB_READY386a560f source+WHOLEadditionalStoretest147/static2GREEN/new14casesUNRUN. AuditverifydefaultNone/fullincremental mandatoryAST heldafterremovingONLYnewabortchecks; actualnativechains/cachepartial/tamper4columns tests definednotexecuted. No Adependency invented. Independentcriticalreview/native/currentinputs/finalALLtracked/gates/batchreview/verifiedmerge/phaseOPEN; whole532/265consumer preserved.'}
hits=0
for i,line in enumerate(lines):
 for prefix,note in notes.items():
  if line.startswith(prefix):c=line.split('|');c[3]=c[3].rstrip()+note+' ';lines[i]='|'.join(c);hits+=1
 if line.startswith('- ROOT current2026-11-05:'):lines[i]+=' منتجا Store A/B جاهزان مصدريًا بحجم221/147 وفحوص ساكنة ناجحة؛ كشف مراجع A خطأ التعامل مع فشل ROLLBACK ويُصلح قبل الاعتماد، ولم تُشغّل اختبارات المنتجين.'
assert hits==2;assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: preserve Store producer proposals and assign rollback cleanup finding'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=root,check=True)
