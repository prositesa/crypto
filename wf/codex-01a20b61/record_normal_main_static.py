"""Retain the first actual complete-main static failure and bounded owner request."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
A=C/'.cache/integration/p6-phase-join-01a20b61/normal-main-static-7391'
head='7391ad9a64004bd9ccd32001914b911dc517417b'
assert subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()==head
assert not subprocess.check_output(['git','-C',str(R),'status','--porcelain'])
record=json.loads((A/'process.json').read_bytes())
assert record['terminal'] and record['exit']==1 and record['source_and_tool_held']
raw=(A/'stdout.txt').read_bytes()
t=raw.decode('utf-8')
failures=[s[3:] for s in t.splitlines() if s.startswith(' - ')]
assert len(failures)==2 and all('paper_protection_source.py:' in s and 'recursive model_dump loses native dispatch_key, key' in s for s in failures)
assert '693 changed files (643 .py)' in t and 'FENCE-GUARD GREEN net_new=0 files_red=0 shim=0' in t
mypy=C/'.cache/integration/pregate-reports/mypy-7391ad9a64-_ypdro6c'
assert 'Success: no issues found in 643 source files' in (mypy/'stdout.txt').read_text(encoding='utf-8')
payload={n:(A/n).read_bytes() for n in ('command.json','process.json','stdout.txt','stderr.txt')}
payload['complete-mypy/stdout.txt']=(mypy/'stdout.txt').read_bytes()
if (mypy/'stderr.txt').exists():payload['complete-mypy/stderr.txt']=(mypy/'stderr.txt').read_bytes()
archive=A/'NORMAL-MAIN-STATIC-RESULT.zip'
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for n,data in payload.items():z.writestr(n,data)
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist())==len(payload) and z.testzip() is None
    assert all(z.read(n)==data for n,data in payload.items())
sha=lambda data:hashlib.sha256(data).hexdigest()
progress={**record,'status':'FULL_NORMAL_MAIN_STATIC_RED_TWO_PROTECTED_PROJECTION_FINDINGS',
          'changed_files':693,'python_files':643,'mypy':'GREEN643','fence_net_new':0,
          'findings':failures,'archive_sha256':sha(archive.read_bytes()),'archive_members':len(payload),
          'repair_proposal':'p6-protection-projection-dependency-01a20b61/v1/NATIVE_KEY_SHALLOW_PROJECTION.patch',
          'repair_patch_sha256':'b08bca43441562cc446220e84b34e1be293e9c315cc06506e699933199e24291',
          'repair_proof_sha256':'09d85f60263be32e03ac904427c53eccd028b087d2fabfde0358ddbe93b22b8c',
          'whole_B_A_native_phase_release_deploy':'OPEN_NOT_RUN'}
dest=A/'ROOT-INSPECTION.json'
assert not dest.exists()
dest.write_text(json.dumps(progress,indent=2,sort_keys=True)+'\n',encoding='utf-8')
row=('- **P6-FULL-NORMAL-MAIN-STATIC-7391-RED2-20261125 / TO P5 SOURCE OWNER:** Root PR217 carrier7391 now ordinarily includes main5c80; SAME merge-context review5e21 CLOSED0 and adoptionc4fc verify all817Rootsrc held/public18 exact654a. '
     'ONE full NORMAL-MAIN-BASE static covers693files/643Python: Mypy643 GREEN/fence0, but exactly2 strict-projection findings at paper_protection_source.py487/512; source/tool clean unchanged, no B/A/native launched. '
     'Existing P5 source1b6 already uses dict(request) for both native AlgoRequest/OrderRequest strict projections. Concrete CACHE p6-protection-projection-dependency-01a20b61/v1 patchb08bca43441562cc446220e84b34e1be293e9c315cc06506e699933199e24291/proof09d85f60 changes ONLY those two expected assignments; whole-file inverse and read-only apply0, all other Task/envelope/reduce-only/JSON/deadline guards held. '
     'Request ONLY these two-line protected hunks release/adoption, coordinated with existing HYG8 same-path proposal; no whole P5 file copy or source lease assumed. Full result archive'+progress['archive_sha256']+'; no current whole selected B/A result exists after RED. '
     'HYG8 cb6c/eef89b plus genuine receiver lifetime supplement8c3e/db3f (3preparedcases/staticGREEN/runtimeUNRUN) and exit-registration af4f/1fa remain concrete protected-owner actions. PAPER/durability/recovery/native/default/image/all11+17/finaltrain/release/deploy OPEN.\n\n')
hf=R/'docs/HANDOFF.md'
assert b'P6-FULL-NORMAL-MAIN-STATIC-7391-RED2-20261125' not in hf.read_bytes()
hf.write_bytes(row.encode()+hf.read_bytes())
report=R/'docs/evidence/phase-6/report.md'
text=report.read_text(encoding='utf-8')
first=text.index('Status: OPEN.')
end=text.index('\n\n',first)
text=text[:first]+('Status: OPEN. Owner: Codex01a20b61 / win-naji. Current reviewed carrier `7391ad9a64004bd9ccd32001914b911dc517417b` ordinarily incorporates current main5c80 on branch `codex/p6-phase-join-01a20b61`. '
                   'All817 earlier Root source files are byte-held; eighteen incoming public-data paths equal qualified PR215 source654a, and the shared clock tripwire preserves both parents. '
                   'SAME main-context review5e21 is CLOSED0 within that integration scope. This documentation update changes no product code. Whole phase/native/default/release acceptance remains OPEN.')+text[end:]
anchor='## Current results and actual blockers — 2026-11-24\n\n'
assert text.count(anchor)==1
addition=('Current full normal-main-base static on exact7391/base5c80 is RED with exactly two typed-projection findings in `src/trader/sys/service/paper_protection_source.py` at487/512. '
          'This run covers693 changed files/643Python: strict Mypy643 succeeds and fence net_new0/shim0 remains GREEN. '
          'The old repair-base4c static38/34Py/B96A22 is retained only as its earlier bounded scope; no current whole B/A scope or pass is inferred from it. '
          'The concrete two-line patchb08bca43 reuses existing P5 dict(request) projection assignments while preserving every other current guard; protected owner adoption/release remains pending. '
          'No runtime/native was launched after this refusal. Static archive '+progress['archive_sha256']+' preserves complete outputs and Mypy success.\n\n')
report.write_text(text.replace(anchor,anchor+addition,1),encoding='utf-8',newline='\n')
(C/'.cache/integration/p6-phase-join-01a20b61/normal-main-red2-owner-row.txt').write_text(row,encoding='utf-8')
print(json.dumps({'status':progress['status'],'archive_sha256':progress['archive_sha256'],
                  'inspection_sha256':sha(dest.read_bytes()),'findings':len(failures),'runtime_launched':False}))
