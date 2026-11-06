from pathlib import Path
import hashlib
import json
import os
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
OUT=BASE/'windows-host-artifact-capture-20261106'
OUT.mkdir(exist_ok=False)
packet=BASE/'packet-arm-current-v2'
fields=('st_dev','st_ino','st_mode','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
rows=[]
for path in sorted(packet.iterdir()):
    before=path.lstat()
    with path.open('rb') as stream:
        opened=os.fstat(stream.fileno())
        data=stream.read()
        after=os.fstat(stream.fileno())
    current=path.lstat()
    rows.append({'name':path.name,'sha256':hashlib.sha256(data).hexdigest(),
                 'path_before':{key:getattr(before,key) for key in fields},
                 'fd_opened':{key:getattr(opened,key) for key in fields},
                 'fd_after':{key:getattr(after,key) for key in fields},
                 'path_after':{key:getattr(current,key) for key in fields},
                 'different_fields':[key for key in fields if getattr(before,key)!=getattr(opened,key)]})
assert any(row['different_fields']==['st_ctime_ns'] for row in rows)
assert all(set(row['different_fields']) <= {'st_ctime_ns'} for row in rows)
failure={'status':'ACTUAL_HOST_ADMISSION_RED_BEFORE_NATIVE',
         'source':'031e1b51ecc77c12d1452e9e87f06e7ae875b205',
         'packet_sha256':'ceaad843fae501801d4d551d8341de66bfb009845929a9b59a897f1c828819d8',
         'method':'_role_fresh_artifacts -> _role_packet_files -> _role_host_artifact',
         'failure':'InfraError: installed-role artifact changed before capture',
         'observed_cause':'CPython3.14 Windows Path.lstat and os.fstat ctime meanings differ. Stable actual public files have matching every other compared field.',
         'existing_native_solution':'scripts/deploy/build_image_context.py _directory/_read_windows/_windows_basic: uses native ChangeTime plus correlated birth/write and held share-read-only handle.',
         'native_cases_run':0,'source_or_packet_changed':False,'rows':rows}
(OUT/'HOST_ADMISSION_RED.json').write_text(json.dumps(failure,indent=2)+'\n',encoding='utf-8')
claim={'status':'NARROW_HOST_COMPATIBILITY_SOURCE_CLAIM_BEFORE_BRANCH_OR_EDITS',
       'owner':'Root01a187fc / UID author / win-naji',
       'branch':'codex/p6-role-host-artifact-reader',
       'worktree':'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-role-host-artifact-reader',
       'base':'031e1b51ecc77c12d1452e9e87f06e7ae875b205',
       'exact_paths':['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py'],
       'goal':'Make real Windows development-host artifact admission work without reducing identity/metadata/link/race controls. Linux production/runtime is unchanged.',
       'required':'Reuse audited B10 _directory/_read native Windows ChangeTime/birth/write/held-handle approach. Do not drop ctime or substitute hash-only checks. Capture any B10/builder/verifier code and its closed dependencies from exact committed source; no path/pyc loader or ambient import/sys.path. Preserve and restore module registry. Keep actual Linux/POSIX branch, all prior assertions, Role budgets/source bindings/Root permissions/target grammar/cleanup/oracles fixed. No edits to B10, builder/verifier, Root control module/tests or Claude source.',
       'parallel_boundary':'P6 author031 ordinary old4/new11 remain immutable and queued. UID edits a separately claimed temporary branch/worktree only; do not move or edit P6 worktree while its checks run. Later ordinary integration and source/input proof precede native admission.',
       'packet_rule':'Seven artifact bytes and164actual producer inputs can be reused only after exact equality proof. New actual Git head/ZIP/inventory require explicit metadata qualification and genuine registered context. No silent031packet relabel or unnecessary purewheel/ARM4 rebuild/retest.',
       'acceptance':'Meaningful source/closed-import/race/refusal controls plus actual Windows host admission of verified current packet. Existing B10 controls reusable on exact source. Current full gates/batchreview/nativeARM/IMAGE/phase acceptance remain separate.'}
(OUT/'ROOT_HOST_CAPTURE_REMEDY_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
status=(
    'Pure current ARM packetceaad843 was built once from exact031, full2380 source/164inputs and retained ARM4; all source/artifact identities held. '
    'Captured-exec remedy031 source review9567f99 is closed; original130 pass remains retained, causal old4 and new11 are still queued under original max6. '
    'Actual Windows host packet admission then failed before native: _role_host_artifact compares path/FD st_ctime whose meanings differ on this host. Stable actual source.json and wheel files differ only in ctime; original RED is preserved. '
    'Root now claims UID narrow host-capture repair on codex/p6-role-host-artifact-reader, exactly gate and whole router test. Reuse audited B10 native ChangeTime/birth/write/held-handle reader without weakening guards or using ambient loader imports. '
    'P6 source031/worktree stays unchanged while tests run. Seven artifact bytes may be reused after exact164-input proof; any new Git source needs explicit new metadata/context qualification. '
    'Evidence: windows-host-artifact-capture-20261106/HOST_ADMISSION_RED.json and ROOT_HOST_CAPTURE_REMEDY_CLAIM.json. Actual native ARM, full IMAGE/init/slot/phase acceptance remain held.'
)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
result=helper['update'](ROOT,head,'docs: preserve actual Windows artifact admission failure and claim repair',[
    ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / P6 frozen author / UID host repair / win-naji):** '+status),
    ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / P6 author frozen031 / UID host repair / win-naji | Fresh164-input packet built, source review closed. Actual host admission fails on Windows path/FD ctime semantics; narrow two-file repair claimed separately. Ordinary checks queue; native ARM and phase acceptance held. |'),
],'- ROOT حزمة ARM بُنيت، لكن التحقق منها على ويندوز كشف خللًا محددًا في قراءة معلومات الملفات. إصلاحه أُسند لمسار منفصل حتى تبقى الفحوص الجارية ثابتة. النقل والربط مستمران؛ قبول الراوتر لم ينتهِ.',cleanup_root_summaries=True)
(OUT/'CLAIM_COMMIT.json').write_text(json.dumps({'main':result,'claim':claim},indent=2)+'\n',encoding='utf-8')
