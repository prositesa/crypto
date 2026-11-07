from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); q=Path(__file__).resolve().parent
base='4b4ca48c9195d0d222a80e2f6b122bfce725fbd8'
branch='codex/p6-native-import-proc-view'
tree=root/'.claude/worktrees/p6-native-import-proc-view'
source=subprocess.check_output(['git','show',base+':deploy/router/safebox_state.py'],cwd=root)
assert b'if os.fstat(root).st_uid != 0:' in source
claim={'status':'CLAIM_BEFORE_SOURCE_EDITS', 'owner':'Root01a187fc author / E11 later independent review / win-naji',
 'same_goal':'SI9 actual native Root ciphertext import prerequisite; temporary branch later ordinary-integrates into existing PR142, no new PR or project memory.',
 'branch':branch,'worktree':str(tree),'base':base,
 'source_files':['deploy/router/safebox_state.py','NEW tests/unit/deploy/test_safebox_proc_metadata.py'],
 'source_sha256':hashlib.sha256(source).hexdigest(),
 'effective_plan_hashes':{name:hashlib.sha256((root/path).read_bytes()).hexdigest() for name,path in {'SI':'.cache/si-design/PLAN.md','Linux':'.cache/linux-design/PLAN.md'}.items()},
 'effective_scope':'SI9 2091-2172, SF-P369, actual P0 PA1 and Q-SI3/A3. Preserve interim program vault until real SI9 cutover; no Core private writes/new vault/LOCKED assertion changes.',
 'concrete_finding':'Measured V3 native procfs public /proc and fixed sys/kernel/random/boot_id UID/GID65534. Current actual Root import client _stamp wrongly requires /proc UID0 and _boot_identity requires UID0 on fixed kernel directories. Actual same local Root/1010 process directory custody remains mandatory and separate.',
 'repair':'Treat ONLY these fixed native kernel procfs directories/public boot file as observed metadata, validating anchored nofollow native filesystem/type/nonwritable mode/held-named identity and stable observed UID/GID. Retain true local Root caller and peer UID/PID/birth/namespace checks, original budgets/Clock/Root mounts/source flock/import ciphertext/no-overwrite/native result attestation. No hardcoded65534, fake PID/Root flag, general path API or cleanup.',
 'coordination':'PR1424b4 full gate remains immutable/running in its original tree. E11 owns disjoint Gate/kernel/IMAGE remedies and policy producer; UID owns runtime inputs/opener/config reads; P6 owns recon/OMS/protection. This source lease touches none of theirs.',
 'checks':'Preserve all original named function/assertion contracts except the declared native public metadata correction; meaningful public Linux observation and mapped/unsafe/replacement/error-retirement DATA controls. Native Root import positive/control and final integrated gates still required; DATA is not Root acceptance.',
 'phase_accepted':False,'router_action':False}
(q/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('record',root/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec); spec.loader.exec_module(record)
status=('The existing PR142 full gate on immutable4b4 remains running; prior hardening1320 and failed architecture1 remedy are bounded qualified evidence. '
 'Root now owns the measured native public-proc metadata correction in the actual SI9 Root import client, on temporary codex/p6-native-import-proc-view from4b4, later integrated into this same PR142 goal. '
 'Claim .cache/p6-full-closure/native-import-proc-view-20261107/CLAIM.json precedes source edits; exclusive files are safebox_state.py plus new whole test_safebox_proc_metadata.py. '
 'Native /proc and fixed kernel boot metadata are mapped to65534 on the target; this is distinct from mandatory actual local Root/1010 process custody and ordinary protected files. '
 'The original native procfs/anchored paths/held-named identity/PID/birth/Clock/mount/import and physical custody limits remain. No new vault, fake namespace/readiness, private Core writes, target cleanup or phase approval. '
 'E11 independently reviews Root source later; his disjoint Gate/kernel/IMAGE work and the original full-gate tree are untouched. '
 'Actual initialization/pins/genesis/STATE/normal startup, native import, complete current gates/review/verified merges/deployment/final acceptance remain open.')
def update(work):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
    return record.update(work,head,'docs: claim actual native import proc-view correction before source edits',[
    ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT):** '+status),
    ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT | '+status+' |')],
    '- ROOT أصحّح الافتراض نفسه في عميل نقل الخزنة، على نسخة مؤقتة معزولة لنفس العمل حتى يبقى مصدر فحص التكامل الجاري ثابتًا. فحوص الربط والإغلاق النهائي ما زالت مطلوبة.',True)
update(root)
assert not tree.exists()
subprocess.run(['git','worktree','add','-b',branch,str(tree),base],cwd=root,check=True)
update(tree)
(q/'CLAIMED_BRANCH.json').write_text(json.dumps({'branch':branch,'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip()},indent=2)+'\n',encoding='utf-8')
