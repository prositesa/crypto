from pathlib import Path
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
claim={
    'status':'EXACT_SOURCE_VERIFICATION_CONTEXT_AND_ONE_ARTIFACT_BUILD_CLAIM_BEFORE_CREATION',
    'owner':'Root01a187fc / win-naji',
    'purpose':'Existing claimed installed-role native ARM prerequisite only. No active project, new memory, feature lane or source edits.',
    'source_head':'031e1b51ecc77c12d1452e9e87f06e7ae875b205',
    'registered_detached_verification_worktree':'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-arm-installed-role-frozen-031e',
    'source_zip_sha256':'64999f2913cf32558576e407d3f29e46a2294e8ccd618bcd4c4dfb41975c241c',
    'normal_inventory_sha256':'4010bb9857b9f712957d40d94dfe67b45d026382c43dc17200a5c201011cce75',
    'source_files':2380,
    'producer_sha256':'48405605057305266a179fde3c2a5554ee9fa85a1f99729a0972d2ea4972313a',
    'producer_source_review_sha256':'3cdf73bff49e0ed7fde86587ee4dbc65545ff7229284e1419758e565e6d49d7b',
    'artifact_output':str(BASE/'packet-arm-current-v2'),
    'requirements':'Reuse exact original frozen ZIP and translated normal manifest, verify every actual Git/source byte. Build one pure wheel+census, retain original ARM4/lock. Later native admission uses genuine registered exact031 Git context, never canonical main discovery from cache or fake.git. Ordinary logs stay in original evidence. No stale031 packet relabel after docs commits.',
    'held':'Actual native ARM until author new/affected checks, sole-finding same-batch delta review and fresh packet close. Full IMAGE/init/slot/phase acceptance and release/deployment stay open.',
}
(BASE/'ROOT_EXACT_ROLE_PACKET_CONTEXT_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
role=(
    'First ordinary130 pass on source575 is preserved. UID completed one integrated source review with exactly one P2, captured-helper execution, and one informational provenance note. '
    'P6 author fixed both at source031e1b51e; six new functions cover eleven cases. Old-source causal controls and new-source controls are queued or pending; original130 is not replayed. '
    'Root artifact producer48405605 has closed independent source review. Root now claims one exact031 detached verification worktree and one pure artifact build from immutable full2380 ZIP64999f29/normal inventory4010bb98. '
    'This copy is a bounded verification context, not another project or memory. It prevents cache directory Git discovery from binding canonical main, and preserves exact031 identity after terminal docs commits. '
    'ARM4 and lock are reused unchanged. Actual native ARM remains held until remedy checks, same-batch delta review and fresh packet close. '
    'Full IMAGE, init/pins/state/slot/normal service, full phase gates and deployment remain open. Claim: ROOT_EXACT_ROLE_PACKET_CONTEXT_CLAIM.json in sbox-role-installed-cohort-20261106.'
)
e2=(
    'Reviewed parent merge2b4735be8 retains exact repaired App and every parent/E2 test node. Separate E8 eight and HYG2 six pass; original architecture1399PASS3FAIL remains preserved. '
    'First peer driver V2 stopped during host preflight before any container or native case; failure is preserved. Corrected V3 driver2f3a46dc has independent delta review closed. '
    'The first five-case native peer run is waiting under the original shared maximum-six Docker semaphore, without override. Source is exact full2147 Git ZIPec2dd3d8. '
    'Actual Guard/Core1001, production input owner/factory, full current gates and full phase acceptance remain open. Evidence: source-ready-v2/native-peer-driver-v2/v3.'
)
private=(
    'E11 completed ordinary current-main dependency integration at9fabe2d52 on codex/p6-private-vault-migration-source. Exact four prior conflict stages/results match RoleARM proof; actual manifest union has318 rows and307 FILE entries. '
    'Static checks pass; all ten original existing source/test paths remain exact2650 before transition coding. All stages, input union and original formatting proof failure are preserved. '
    'E11 is now writing the cohesive private Core operation, real CLI and Root lifecycle/borrower hold under the original twelve-path lease plus exact five dependency resolutions. '
    'No native import/init/slot or phase acceptance yet. V1 still runs before VPS stop while SSH and original custody live. Actual authority, whole gates and deployment remain open.'
)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
result=helper['update'](ROOT,head,'docs: claim exact role source context and record active source progress',[
    ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / P6 author / UID reviewer / win-naji):** '+role),
    ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / P6 author / UID reviewer / win-naji | Ordinary130 retained. Captured-exec remedy031e committed; new controls and delta review pending. Pure producer reviewed; exact031 verification context/build now claimed. Native ARM and phase acceptance held. |'),
    ('- **P5 native E2 persisted order machine CURRENT','- **P5 native E2 persisted order machine CURRENT (Root01a187fc / win-naji; PR134 DRAFT):** '+e2),
    ('| P5 native E2 persisted order machine |','| P5 native E2 persisted order machine | Root01a187fc / win-naji; PR134 DRAFT | Parent and test union qualified. Driver V3 review closed; first native peer5 waits original max6 slot. V2 host preflight preserved with zero native. Whole/factory acceptance open. |'),
    ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 author / win-naji):** '+private),
    ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / win-naji | Dependency integration9fabe2d52 qualified. Actual private Core/CLI/Root hold implementation is active. Native import/init/slot and whole acceptance remain open. |'),
],'- ROOT إصلاح أداة فحص الخزنة صار محفوظًا، وتجهيز حزمة ARM من نفس النسخة قيد العمل. تعارضات مسار النقل حُلّت وبدأ التنفيذ الفعلي. فحص الاتصال ينتظر خانة متاحة؛ لا إعلان بإغلاق المرحلتين بعد.',cleanup_root_summaries=True)
(BASE/'EXACT_CONTEXT_CLAIM_COMMIT.json').write_text(json.dumps({'main':result,'claim':claim},indent=2)+'\n',encoding='utf-8')
