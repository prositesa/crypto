"""Inspect the actual causal FD failure and retain its exact negative result."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
A=C/'.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-actual-v1'
file=A/'ACTUAL-CAUSAL-RESULT.json'
assert hashlib.sha256(file.read_bytes()).hexdigest()=='0ded4dbfef3c873570033bc75e96139d017df419e11d6c37b5ba948fe5c05aec'
d=json.loads(file.read_bytes())
assert d['outcomes']=={'failed':1} and d['never_merge'] and not d['native_eligible']
assert d['source_before_after_clean_and_exact'] and not d['owned_containers_remaining']
assert d['runtime_source_head']=='eb527d60096a482acb9ea8157c6b66c28e8cbef3'
archive=Path(d['archive'])
assert hashlib.sha256(archive.read_bytes()).hexdigest()==d['archive_sha256']
with zipfile.ZipFile(archive) as z:
    names=z.namelist()
    assert len(names)==len(set(names))==6 and z.testzip() is None
    metadata=[json.loads(z.read(n)) for n in names if n.endswith('diagnostic.json')]
    assert len(metadata)==1 and metadata[0]['head']==metadata[0]['head_after']==d['runtime_source_head']
    assert not metadata[0]['status_before'] and not metadata[0]['status_after']
    summaries=[json.loads(z.read(n)) for n in names if n.endswith('summary.json')]
    assert len(summaries)==1
    assert summaries[0]['steps']['pytest-B']['report']['outcomes']=={'failed':1}
    logs=[z.read(n) for n in names if n.endswith('pytest-B.log')]
    assert len(logs)==1
    assert b'test_linux_gate_brain_composed.py:64' in logs[0]
    assert b'_descriptor_identity(descriptor) != identity' in logs[0]
    assert b'assert (14, 9398) != (14, 9398)' in logs[0]
proof={'status':'PARENT_VERIFIED_GENUINE_CAUSAL_KILL_NOT_QUALIFYING',
       'actual_result_sha256':hashlib.sha256(file.read_bytes()).hexdigest(),
       'archive_sha256':d['archive_sha256'],'archive_members':6,
       'runtime_head':d['runtime_source_head'],'outcomes':d['outcomes'],
       'original_findings_preserved':d['underlying_tool_findings_preserved'],
       'old_pipe_acquisition_only_oracle_held':True,
       'fixed21_reused_archive':d['fixed21_green_reused_archive'],
       'whole_native_phase_release_deploy':'OPEN'}
dest=A/'ROOT-CAUSAL-INSPECTION.json'
assert not dest.exists()
dest.write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
sha=hashlib.sha256(dest.read_bytes()).hexdigest()
assert subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()=='ae1365e31a6ed4c55b8f6e3e5e95583618ed9b33'
assert not subprocess.check_output(['git','-C',str(R),'status','--porcelain'])
report=R/'docs/evidence/phase-6/report.md'
t=report.read_text(encoding='utf-8')
old='A separate never-merge causal mutant restores only the old acquisition body while retaining the collected oracle; its runtime result is pending.'
new=('The separate never-merge causal mutant eb527d60 restores only the old acquisition body while retaining the collected oracle. '
     'ONE original Linux x86 selector fails at scaffold:64 because the first owned pipe FD remains live after second-acquisition EMFILE, before any fork; '
     'archive6a37a43d291ed00c16ef7f84a6ef14f181efc98f858470bef3108151253c3bb0. '
     'Parent verified all six archive members/CRC, actual log/summary/clean source and absent owned containers. '
     'Original RED/pass-floor findings remain preserved; this is a genuine causal kill, not a qualifying GREEN. Fixed21 evidence is reused.')
assert t.count(old)==1
report.write_text(t.replace(old,new),encoding='utf-8',newline='\n')
row=(f'- **P6-B6-PIPE-CAUSAL-MUTANT-KILLED-20261125:** Exact never-merge eb527d60 ONE x86 selector failed at scaffold:64 live FD identity after second EMFILE, before fork; unchanged oracle, fixed21/a5ae reused. '
     f'Archive6a37a43d/actual0ded4dbf/parent{sha}; six CRC/actual bytes/clean source/no owned containers verified. '
     'Original RED/pass-floor findings preserved; no qualifying/native/fullB6/phase/release/deploy claim.\n\n')
hf=R/'docs/HANDOFF.md'
assert b'P6-B6-PIPE-CAUSAL-MUTANT-KILLED-20261125' not in hf.read_bytes()
hf.write_bytes(row.encode()+hf.read_bytes())
(C/'.cache/integration/p6-phase-join-01a20b61/b6-mutant-result-row.txt').write_text(row,encoding='utf-8')
print(json.dumps({'status':proof['status'],'parent_sha256':sha,'source_doc_update_only':True}))
