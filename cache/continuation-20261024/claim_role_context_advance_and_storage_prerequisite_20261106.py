from pathlib import Path
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
claim={'status':'OWN_PRISTINE_DETACHED_CONTEXT_ADVANCE_CLAIM_BEFORE_CHECKOUT',
       'owner':'Root01a187fc / win-naji',
       'path':'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-arm-installed-role-frozen-031e',
       'old_head':'031e1b51ecc77c12d1452e9e87f06e7ae875b205',
       'new_head':'adbd532870e8fbaf88617b1a6ae45f988c8f63e9',
       'rule':'Reuse only Root-owned detached clean verification copy with ordinary checkout, no reset/rebase/force or edits to P6/UID active worktrees. Verify old full2380 bytes match retained immutable ZIP/source view before advance and new all2380 actual Git/ZIP bytes after. Historical031 filename is not source identity; actual Git head/new metadata is authoritative.',
       'recovery':'Old031 full ZIP/source view, original7artifacts+wholepacket backup, shared Git commit/branch remain preserved. No unique source or evidence may be removed.',
       'packet':'69aa28db262e5fad34597d0e25b86857c45debaf7ed88fa808f0bd7481562108',
       'scope':'Registered exact native fixture context only; not a new project/memory/feature lane or deployment.'}
(BASE/'ROOT_VERIFICATION_CONTEXT_ADVANCE_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
storage=ROOT/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/authenticated-init-producer-audit-20261106/private-source-transition-20261106'
storage.mkdir(exist_ok=True)
observation={'status':'READ_ONLY_PRODUCTION_DIRECTORY_METADATA_NOT_A_TEST_OR_CHANGE',
             'host':'trader@172.31.0.2','operation':"stat -c '%n|%u|%g|%a' /data /data/state",
             'observed':{'/data':{'uid':1000,'gid':1000,'mode':'750'},'/data/state':'ABSENT'},
             'exit':1,'exit_reason':'Second named directory is absent; no tests or runtime launch occurred.',
             'implication':'Current product /data is not a strict Root-owned ancestor for fixed durable /data/root-control latch. L9 interim deployment must provide the planned Root-owned nonwritable layout before migration use. Source must keep refusing foreign/unsafe ancestry; never auto-chown/adopt current production data to make it pass.',
             'not_changed':'No file content/credential read, file copy, permission change, test, service stop/start, deployment or RouterOS action.'}
(storage/'PRODUCTION_STORAGE_PREREQUISITE_OBSERVATION.json').write_text(json.dumps(observation,indent=2)+'\n',encoding='utf-8')
path=ROOT/'docs/HANDOFF.md'
lines=path.read_text(encoding='utf-8').splitlines()
role=next(x for x in lines if x.startswith('- **P6 native ARM installed role control CURRENT'))
role_new=role+' Root is advancing its own clean detached verification copy from031 to exactadbd by ordinary checkout after complete old-byte recovery proof; P6/UID source worktrees remain unchanged. The historical directory name is not a source claim. See ROOT_VERIFICATION_CONTEXT_ADVANCE_CLAIM.json.'
private=(
    'E11 has delivered Core private-source/CLI code and wired actual Root borrower registration, durable hold, owned-worker quiescence, fixed uid1001 prep and startup restoration on the same branch. Current frozen ordinary basisdd1b2af11 has2387 Git files; first42 new cases remain queued and unrun. '
    'Source is not ready: owned prep retirement on UNKNOWN_HELD and immediate post-fork group-binding race have concrete follow-ups in author staging; old IMAGE producers also need genuine affected-input qualification. '
    'Read-only production metadata now confirms /data is1000:1000 mode750 and /data/state is absent. This was stat only, not a product test or file change. '
    'L9 interim deployment therefore must provide planned Root-owned nonwritable ancestry before the fixed /data/root-control latch is usable. Keep strict source refusal; do not auto-chown/adopt current production data. Actual deployment/operator layout belongs in the concrete kit, after source/gates are ready. '
    'Actual Root/1001 lifecycle, import/init/pins/state_id/slot/normal startup, current whole gates and full5/6 acceptance remain open. Evidence: private-source-transition-20261106/PRODUCTION_STORAGE_PREREQUISITE_OBSERVATION.json.'
)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
main=helper['update'](ROOT,head,'docs: claim exact verification context and record real storage prerequisite',[
    ('- **P6 native ARM installed role control CURRENT',role_new),
    ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 author / win-naji):** '+private),
    ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / win-naji | Core/Root lifecycle code delivered, source follow-ups and affected cases still open; first42 queued/unrun. Actual product parent ownership needs planned L9 layout before use. No Root/1001/full acceptance yet. |'),
],'- ROOT تجهيز نقل الخزنة وصل لربط إيقاف العمال ومنع إعادة تشغيلهم، لكنه لم يُقبل بعد. فحص أذونات المجلدات فقط أظهر أن ترتيب تخزين الخادم الحالي يحتاج تجهيز النشر المخطط قبل الترحيل؛ لم تتغير أي ملفات أو صلاحيات على الراوتر.',cleanup_root_summaries=True)
(BASE/'VERIFICATION_CONTEXT_ADVANCE_CLAIM_RECORD.json').write_text(json.dumps({'main':main,'claim':claim,'storage_observation':observation},indent=2)+'\n',encoding='utf-8')
