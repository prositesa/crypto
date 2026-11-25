import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).resolve().parent
V=C/'.cache/integration/p6-core-portal-12ff-custody-01a20b61/v5-distinct-current-recovery'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2)+'\n',encoding='utf-8')
arc=json.loads((V/'ARCHIVE-OWNREAD.json').read_bytes());ap=Path(arc['archive']);assert sha(ap)==arc['sha256']
output=V/'owned-readonly-recovery'
with zipfile.ZipFile(ap) as z:
 names=z.namelist();assert z.testzip() is None and len(names)==len(set(names))
 for f in output.iterdir():
  if f.is_file():
   matches=[n for n in names if n==f.name or n.endswith('/'+f.name)]
   assert len(matches)==1 and z.read(matches[0])==f.read_bytes(),f.name
 members=len(names)
rows=[json.loads(x) for x in (output/'native-disposition.stdout.txt').read_text().splitlines() if x.startswith('{')]
complete=[r for r in rows if r.get('phase')=='DISPOSITION_COMPLETE'];assert len(complete)==1
result=complete[0]['result'];assert result['namespace_removed'] is True
assert result['namespace_progress']['pending_durability'] is False
assert result['namespace_progress']['in_flight']=='NONE'
post=result['prefixes_and_DATA_after_namespace_removed'];assert len(post['prefixes_absent'])==15
assert all(x=={'state':'ABSENT'} for x in post['prefixes_absent'].values())
data=post['restored_DATA'];assert data['stat_after'][2:5]==[16872,1000,1000]
assert data['legacy']['entry_count']==4 and data['legacy']['entry_metadata_sha256']=='74f9c1b133ea5cea53d498581448b4b64d351040b94c4ebb8c10aca3ec856c11'
assert result['runner_lock_record_unchanged'] is True
op=json.loads((output/'operation-record.json').read_bytes());assert op['exit']==0 and op['source_held'] is True and op['tool_source_held'] is True
actual={'decision_consumed':True,'decision_sha256':sha(V/'ROOT-ONE-OWNREAD-CORRECTED.json'),
 'operation':op,'result':result,'archive':arc,'archive_members':members,'archive_crc_and_allbytes_verified':True,
 'original_failed_case_remains_failed':True,'current_physical_custody_released':True,
 'changed_predicate_control':[r for r in rows if r.get('phase')=='OWN_READONLY_CHANGED_PREDICATE_CONTROL'],
 'review_debt':'one final integrated review; pending alone not a blocking gate'}
actual_path=V/'ACTUAL-OWNREAD-OUTCOME.json';write(actual_path,actual)
s=importlib.util.spec_from_file_location('cleanup_original_q',C/'_wf/claude-85437152/qualify.py');q=importlib.util.module_from_spec(s);sys.modules[s.name]=q;s.loader.exec_module(q)
frozen=C/'.cache/integration/frozen/DIAG-P6-CORE-PORTAL-12FF-TEST-20261125'
receipt=json.loads((C/'.cache/integration/receipts/DIAG-P6-CORE-PORTAL-12FF-TEST-20261125.json').read_bytes())
assert receipt['state']=='TERMINAL' and receipt['before']['head']=='12ff07ffcd71791b1d4dc32b4490254f241fb7f4'
q.cleanup(frozen,frozen.parent,C/'.claude/worktrees/p6-phase-join-01a20b61',receipt['before'])
assert not frozen.exists()
cleanup_path=V/'OFFICIAL-OWNED-CLEANUP.json';write(cleanup_path,{'owned_frozen_removed':True,'path':str(frozen),'original_q_cleanup':True,'actual_success_outcome':str(actual_path),'actual_success_sha256':sha(actual_path)})
ready=C/'.cache/integration/p6-default-native-control-01a20b61/v11-current-tls-preparation'
hold=ready/'PREPARATION-HOLD.json';backup=ready/'PREPARATION-HOLD.before-actual-retirement.json';assert not backup.exists();backup.write_bytes(hold.read_bytes())
h=json.loads(hold.read_bytes());h.update(actual_retirement_result_supplied=True,state='CURRENT6D296_ACTUAL_NAMESPACE_GONE_POSTFACTS_VERIFIED_AND_OFFICIAL_OWNED_CLEANUP_DONE',actual_retirement_result_path=str(actual_path),actual_retirement_result_sha256=sha(actual_path),official_owned_cleanup_path=str(cleanup_path),official_owned_cleanup_sha256=sha(cleanup_path));write(hold,h)
manifest=ready/'MANIFEST.json';(ready/'MANIFEST.before-actual-retirement.json').write_bytes(manifest.read_bytes());mf=json.loads(manifest.read_bytes());mf['files']['PREPARATION-HOLD.json']=sha(hold);mf['preparation_hold']=False;mf['actual_retirement_result_supplied']=True;mf['actual_retirement_result_path']=str(actual_path);mf['actual_retirement_result_sha256']=sha(actual_path);write(manifest,mf)
write(ready/'ROOT-NATIVE-ONE.json',{'action':'ONE_ORIGINAL_CORE_TRADE_PORTAL_DIAG','authority':'existing user Phase6 full closure/deploy + Root immediate followup after verified current custody release','label':'DIAG-P6-CORE-PORTAL-F99D-TEST-20261125','target':'test','head':'f99d808823af9dee0fb42087750a4c61468a75c6','build_head':'2d850c3e4bd4969f5de2d05129fb5c458cdfa300','wheel_sha256':'26282d6546a4f1b76d8296f758324d670386e39a36a6206f689727a446db78ca','actual_retirement_result_sha256':sha(actual_path),'ordinary_qualification_or_phase_acceptance':False,'no_automatic_retry':True})
cur=json.loads((A/'CURRENT.json').read_bytes());cur.update(state='CURRENT6D296_CUSTODY_RELEASED_START_ORIGINAL_F99_COREPORTAL',target_still_held=False,latest_actual_cleanup=str(actual_path),latest_actual_cleanup_sha256=sha(actual_path),next_action='Run original V11 native CorePortal f99 with actual build2d850');write(A/'CURRENT.json',cur)
print(json.dumps({'actual_success':str(actual_path),'sha256':sha(actual_path),'archive_members':members,'official_owned_frozen_removed':True,'V11_bound_ready':True}))
