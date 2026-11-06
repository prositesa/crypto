from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p, body):
    assert not p.exists(), p
    p.write_text(json.dumps(body, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    return sha(p)

role = Q/'sbox-role-installed-cohort-20261106'
source = ROOT/'.claude/worktrees/p6-role-host-artifact-reader/scripts/linux_gate.py'
assert sha(source) == '40dcfa39c9cb892644499796711bcdc65f56dadf88cea3a8fe9203cc6370cb79'
tree = ast.parse(source.read_text(encoding='utf-8'))
assign = next(n for n in tree.body if (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_ROOT_ROLE_START' for t in n.targets)) or (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == '_ROOT_ROLE_START'))
courier = ast.literal_eval(assign.value)
ctree = ast.parse(courier)
process_calls = []
for n in ast.walk(ctree):
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ('fork', 'forkpty', 'posix_spawn', 'system', 'popen', 'execve', 'execv', 'spawnv'):
        process_calls.append((n.lineno, ast.unparse(n.func)))
assert len(process_calls) == 1 and process_calls[0][1] == 'os.execve', process_calls
runq = ROOT/'.cache/linux-gate/P6-ROLE-INSTALLED-ADBD-ARM/run-0001'
raw = runq/'root-role.log'
assert "FileNotFoundError: [Errno 2] No such file or directory: '/proc/self/ns/time'" in raw.read_text(encoding='utf-8')
creation = json.loads((runq/'creation.json').read_text(encoding='utf-8'))
audit = {
    'status': 'READ_ONLY_SOURCE_AND_SAVED_EVIDENCE_AUDIT_COMPLETE_REMEDY_NOT_IMPLEMENTED',
    'source_head': 'adbd532870e8fbaf88617b1a6ae45f988c8f63e9',
    'gate_sha256': sha(source),
    'bootstrap_literal_sha256': hashlib.sha256(courier.encode('utf-8')).hexdigest(),
    'bootstrap_process_calls': process_calls,
    'native_log_sha256': sha(raw),
    'creation': creation,
    'static_order': [
        'Trusted standalone stdlib courier requires actual Root0/Python3.14.8 and establishes its own native process group/session.',
        'Original monotonic timerfd180 is armed before protected run opens/unpacking.',
        'Held Root0/0700 run and original dev/ino/staging identity are verified.',
        'Actual process start ticks and boot ID are read.',
        'Unconditional time namespace stat fails while constructing owner map.',
        'Bootstrap owner publication, binding read, archive unpack and candidate exec have not been reached at that frontier.',
        'Candidate uncertainty fence is constructed only after bootstrap owner validation, candidate owner publication and RouterLock acquisition.',
        'Foreground exec transport returns nonzero; host then invokes metadata-only cleaner. Missing bootstrap owner refuses cleanup.'
    ],
    'kernel_sources': [
        {'url': 'https://man7.org/linux/man-pages/man7/time_namespaces.7.html', 'facts': 'Time namespaces require CONFIG_TIME_NS; virtualize monotonic/boottime; time_for_children can differ.'},
        {'url': 'https://man7.org/linux/man-pages/man7/namespaces.7.html', 'facts': 'Time handles exist since5.6. Namespace identity comparison uses native device/inode. Proc access errors are not identity.'},
        {'url': 'https://raw.githubusercontent.com/torvalds/linux/master/init/Kconfig', 'facts': 'TIME_NS is configurable. This upstream source is not proof of router build configuration.'}
    ],
    'observed_limit': 'Only ENOENT was observed. No assertion that actual router CONFIG_TIME_NS is disabled, no invented namespace inode, no proof of current process/global prefix absence.',
    'prospective_remedy_for_review_only': 'Explicit native availability record, never fake identity: mandatory pid/user/mnt + boot/start/Root checks retained; time and time_for_children either both genuinely observed with identities or both absent under exact proc metadata checks; permission/partial/change errors refuse. Compare same native observation at bootstrap, candidate and retirement. Publish minimal authentic owner before optional-feature failures. Exact source claim and independent qualification required before edits/execution.',
    'historical_recovery_question_for_independent_review': 'Could authenticated fixed foreground pre-exec failure plus fresh stable original protected staging/upload-only census justify a separate metadata-only retirement witness? No owner fabrication, adoption, signaling, marker reset or assumed no-child proof. Current cleaner remains unchanged and refuses. This is a proposal, not accepted proof.',
    'retirement': 'UNCONFIRMED',
    'target_actions_performed': [],
    'source_mutations': [],
    'phase_accepted': False,
}
audit_sha = save(role/'ROOT_NAMESPACE_SOURCE_AUDIT_20261106.json', audit)

monitor = Q/'p5-native-order-machine-20261106/functional-wait-rule-20261106/risk-stage-monitor-v1/v4'
ready = monitor/'SOURCE_READY.json'
review = monitor/'INDEPENDENT_FIXED_MONITOR_REVIEW_UID_V4.json'
assert sha(ready) == '598604bed8ec37c0150d885b7ce06c50df3c711dc15612bdb473d8a5ef80703e'
assert sha(review) == '843504acda0d3bb5de958c5e222e5f18450b7a781b653e6e5d9085f82cf9b346'
r = json.loads(ready.read_text(encoding='utf-8'))
assert sha(Path(r['driver'])) == r['driver_sha256'] == '4dfea880cf3bdb1d1c1859d44826892e2d2df12fca069732f9c35d7ee5a792cc'
release = {
    'status': 'ROOT_RELEASED_ONE_FIXED_MONITORED_DIAGNOSTIC_AFTER_UID_CLOSED0',
    'owner': 'P6 author executes; Root releases exact fixed purpose; UID mechanism review closed0',
    'ready_sha256': sha(ready), 'review_sha256': sha(review),
    'driver_sha256': r['driver_sha256'], 'inner_sha256': r['inner_sha256'], 'component_sha256': r['component_sha256'],
    'source_head': r['source_head'], 'source_files': r['source_files'], 'zip_sha256': r['zip_sha256'],
    'allowed_attempts': 1,
    'purpose': 'Observe actual risk whitelisted stage and safe exception class/function in fixed unknown_hold only. Preserve original owned AssertionError and every cleanup/source/image/CID proof. No favorable approval or product changes.',
    'runtime': 'Original native x86 Docker/Python3.14.8 Root DATA, fixed public imageb04f/180s/MAX6/fresh scratch. NOT router and no product runtime action.',
    'limits': 'Empty/overflow/unavailable/cleanup uncertainty cannot prove absence/cause. Qualified remainsFalse; cause_provenFalse; no test/ARM/image/phase acceptance. Preserve old enum diagnostic and failures. No extra loop/case/command knobs or borrower/ordinary replay.',
    'next': 'Execute once with checked original driver, save terminal evidence and update branch Now/row/summary same commit; then propose only actual cause-supported remedy.',
    'phase_accepted': False,
}
release_sha = save(monitor/'ROOT_ONE_MONITORED_DIAGNOSTIC_RELEASE.json', release)

spec = importlib.util.spec_from_file_location('terminal', ROOT/'.cache/continuation-20261024/record_terminal_20261105.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
expected = subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, encoding='utf-8').strip()
private = ('Native ordinary original55PASS plus failed5-only5PASS retained. First supplementalRoot3 one borrowerPASS and two failures remain preserved. '
           'Coherent d907 consumer remedy keeps original Role observer ABI and validates actual fourRootUIDs plus parent/start; complete DATA name public_probe. '
           'SAME UID source/failed2 rebind CLOSED0 report6d2acf77, final driverf00afeba/frozen-v2 ZIP1d161af4 (2387files+194dirs), not stale initial packet. '
           'Only failed2 actual repaired unknown-workPASS rawe4255c74 and completePASS raw75818881, source/GitZIP/image held and owned containers absent; branch51f2c2c2. '
           'Borrower/ordinary not replayed; actual callgraph retains borrower evidence without positive-begin claim. '
           'E11 now owns read-only current-main integration qualification against34fa: merge-tree onlyHANDOFF conflict, two inherited functional-wait tests auto-merge; owned304module import closure has no intersecting main delta, plans/package/locks unchanged. '
           'Actual inherited404file stack and H5/fullsuite inputs still require dependency disposition, integration/architecture/H1-H5/current authoritative gates before readiness. '
           'No whole-gate, merge, ARM/import/init/pins/state/slot/startup/release/deploy/full5/6 acceptance.')
peer = ('ONE fixed unknown_hold enum diagnostic observed REJECTED/RISK.CALC_FAILURE rawf86581c6, original final assertion/cleanup/source held, allacceptancefalse. '
        'Cause stage remains unknown. P6 cache-only monitorV4 now has SAME UID mechanism CLOSED0 report843504ac: partial-start/stop BaseException cleanup and exactCode identity findings repaired with retained actual host controls. '
        'Root releases exactlyONE fixed native x86 monitored unknown_hold on source1f35/2149/ZIPa786, driver4dfea880/inner25dffb9e/component462e19c4, release'+release_sha[:16]+'. '
        'Original180/MAX6/scratch/source/image/CID/final-primary guards held. Only whitelisted stage and bounded safe exception class/function; no payload/SQL/locals/financial/authority output. '
        'Qualified and cause_proven remainfalse, no case or phasePASS. Prior failures/136asserts/productbudgets retained; no favorable approval/limit changes. '
        'P6 executes+records once; Root separately owns Role namespace audit. Production composition/factory/Clock/SYSTEMALGO/gates/mainmerge/deploy/full5/6 open.')
namespace = ('Native adbd ordinary19 strictARM PASS raw6d62c5a6/full2380pack2379 held, separate from ONE installed-role attempt actualINFRA/UNQUALIFIED raw06109782. '
             'Root exact saved-source/kernel audit complete '+audit_sha[:16]+': actual time stat fails BEFORE owner publication/binding/unpack/candidate exec; courier has no fork/spawn and foreground transport returns nonzero. '
             'No candidate fence or child/global-prefix absence is inferred solely from this order. Current retirement remainsUNCONFIRMED: cleaner requires missing owner. '
             'UID independent skeptical review now covers prospective honest native optional-time observation and a separate genuine pre-exec metadata-only recovery proof. '
             'No target read/write/cleanup/retry/adoption/reset or source mutation performed/authorized by read-only audit. Root/PID/birth/mandatory namespaces/timers retained; no invented namespace/config assertion. '
             'P6 owns separate x86CALC_FAILURE monitor. Full IMAGE/import/init/pins/slot/startup/gates/verifiedmerge/deploy/phase6 open.')
head = m.update(ROOT, expected, 'docs: record repaired Root cases and release one reviewed risk diagnostic', [
    ('- **P6 SI9 authenticated initialization and recovery CURRENT', '- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT):** '+private),
    ('| P6 SI9 authenticated initialization and recovery |', '| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT | '+private+' |'),
    ('- **P5 native E2 persisted order machine CURRENT', '- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 author / UID reviewer / win-naji; PR134 DRAFT):** '+peer),
    ('| P5 native E2 persisted order machine |', '| P5 native E2 persisted order machine | Root01a187fc / P6 author / UID reviewer / win-naji; PR134 DRAFT | '+peer+' |'),
    ('- **P6 native ARM installed role control CURRENT', '- **P6 native ARM installed role control CURRENT (Root01a187fc namespace audit / UID skeptical reviewer / win-naji; PR140 DRAFT):** '+namespace),
    ('| P6 native ARM installed role control |', '| P6 native ARM installed role control | Root01a187fc namespace audit / UID reviewer / win-naji; PR140 DRAFT | '+namespace+' |'),
], '- ROOT إصلاح ربط الخزنة اجتاز الحالتين الفاشلتين؛ توافقه مع آخر دمج قيد المراجعة. تشخيص رفض المخاطر له تشغيل واحد محدد بعد إغلاق مراجعة الأداة، وسبب تعثر أداة الراوتر تحت مراجعة مستقلة قبل أي إعادة أو تنظيف.', cleanup_root_summaries=True)
print(json.dumps({'audit_sha256': audit_sha, 'monitor_release_sha256': release_sha, 'main': head}))
