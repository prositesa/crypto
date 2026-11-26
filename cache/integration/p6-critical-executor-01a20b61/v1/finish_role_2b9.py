"""Verify actual namespace retirement, then official owned frozen-source cleanup only."""
import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).parent/'installed-role-2b9-namespace-only-r3'
OUT=A/'one-output'
def save(name,value):
    with (A/name).open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,indent=2,sort_keys=True);stream.write('\n')
result=json.loads((OUT/'RESULT.json').read_bytes())
assert result['exit']==0 and result['source_held'] and result['tool_source_held'] and not result['evidence_error_types']
rows=[json.loads(line) for line in (OUT/'stdout.txt').read_text().splitlines() if line.startswith('{')]
fresh=next(row for row in rows if row.get('phase')=='RESTORED_REMAINING_PREFLIGHT_COMPLETE')
actual=next(row for row in reversed(rows) if row.get('phase')=='DISPOSITION_COMPLETE')['result']
assert actual['namespace_removed'] is True and actual['original_case_is_still_FAILED'] is True
progress=actual['namespace_progress']
assert progress['pending_durability'] is False and progress['in_flight']=='NONE' and progress['all_required_directory_syncs_confirmed'] is True
post=actual['prefixes_and_DATA_after_namespace_removed']
assert len(post['prefixes_absent'])==7 and all(value=={'state':'ABSENT'} for value in post['prefixes_absent'].values())
assert post['DATA_not_owned_or_restored'] is True and post['lock_record_unchanged'] is True
assert post['DATA_readonly_metadata']==[66304,22549396,16872,1000,1000,6,4096,1795659859304477089,1795659861384462526]
archive=json.loads((OUT/'ARCHIVE.json').read_bytes())
assert archive['sha256']=='9eb2d3c3b016c640ea9f7733041689cde90cc0a432c8e39fd588121a6e69a0af'
assert hashlib.sha256(Path(archive['archive']).read_bytes()).hexdigest()==archive['sha256']
with zipfile.ZipFile(archive['archive']) as saved:
    members=saved.infolist()
    assert len(members)==11 and len({row.filename for row in members})==11 and saved.testzip() is None
    for row in members:
        assert row.filename.startswith('workflow/')
        assert saved.read(row)==(OUT/row.filename.removeprefix('workflow/')).read_bytes()
inspection={'scope':'ACTUAL_2B9_ADMINISTRATIVE_RELEASE_ONLY','result':result,'actual_fresh_namespace_entries':fresh['namespace_entries'],'actual_success':actual,'archive':archive,'unique_CRC_and_all_member_bytes':11,'no_native_or_phase_acceptance':True}
save('ACTUAL-SUCCESS-INSPECTION.json',inspection)
terminal=C/'.cache/integration/p6-current-installed-role-context-01a20b61/v1/runs/DIAG-P6-SBOX-ROLE-D134-TEST-20261126/terminal.json'
old=json.loads(terminal.read_bytes())
assert old['receipt']['exit']==3 and old['receipt']['state']=='TERMINAL' and old['source_head']==result['head']
frozen=Path(old['frozen'])
assert frozen.resolve()==(C/'.cache/integration/frozen/DIAG-P6-SBOX-ROLE-D134-TEST-20261126').resolve()
spec=importlib.util.spec_from_file_location('role2b9_original_q',C/'_wf/claude-85437152/qualify.py')
q=importlib.util.module_from_spec(spec);sys.modules[spec.name]=q;spec.loader.exec_module(q)
q.cleanup(frozen,frozen.parent,C/'.claude/worktrees/p6-phase-join-01a20b61',old['receipt']['before'])
assert not frozen.exists()
cleanup={'original_q_cleanup':True,'owned_frozen_removed':True,'path':str(frozen),'source_head':result['head'],'actual_success_inspection_sha256':hashlib.sha256((A/'ACTUAL-SUCCESS-INSPECTION.json').read_bytes()).hexdigest(),'actual_success_archive_sha256':archive['sha256'],'original_native_exit_still':3,'native_or_phase_credit':False}
save('OFFICIAL-OWNED-CLEANUP.json',cleanup)
print(json.dumps({'actual_namespace_fresh_count':fresh['namespace_entries'],'inspection_sha256':cleanup['actual_success_inspection_sha256'],'official_cleanup':cleanup,'cleanup_sha256':hashlib.sha256((A/'OFFICIAL-OWNED-CLEANUP.json').read_bytes()).hexdigest()}))
