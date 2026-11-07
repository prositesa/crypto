import ast
import hashlib
import json
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1/pregate-remedy-v1'
HEAD = '823b7161ba3c4487ce9152079093cfb8f86aa0fb'
LABEL = 'E11-HOT-OWNER-CAUSE-823B'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain').strip()
out = Q / 'ACTUAL_GETTER_CAUSE_AND_REMEDY_CLAIM.json'
assert not out.exists()
receipt_path = R / '.cache/integration/receipts' / (LABEL + '.json')
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['before']['head'] == receipt['after']['head'] == HEAD
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
run = W / '.cache/linux-gate' / LABEL / 'run-0001'
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
report = summary['steps']['pytest-A']['report']
assert report['outcomes'] == {'failed': 1} and report['deselected'] == 0 and not report['skip_ids']
assert 'Core owner check waited on held Writer' in '\n'.join(report['failures'][0]['lines'])
log = (run / 'pytest-A.log').read_bytes()
assert b'tests/unit/service/test_runtime_inputs.py:301: AssertionError' in log
(Q / 'ORIGINAL_CAUSAL_pytest-A.log').write_bytes(log)
(Q / 'ORIGINAL_CAUSAL_summary.json').write_bytes((run / 'summary.json').read_bytes())

# Read-only reconstruction of the original copier's inventory, never call snapshot/copy/chmod.
source = ast.parse((W / 'scripts/linux_gate.py').read_text(encoding='utf-8'))
globals_by_name = {n.target.id: n.value for n in source.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
caches = ast.literal_eval(globals_by_name['TOOL_CACHE_DIRECTORIES'].args[0])
pruned = set()
for element in globals_by_name['PRUNED_DIRECTORIES'].args[0].elts:
    if isinstance(element, ast.Starred):
        assert isinstance(element.value, ast.Name) and element.value.id == 'TOOL_CACHE_DIRECTORIES'
        pruned.update(caches)
    else:
        pruned.add(ast.literal_eval(element))
physical, nonregular = set(), []
for current, directories, names in W.walk(top_down=True):
    directories[:] = sorted(set(directories) - pruned)
    for name in names:
        path = current / name
        rel = path.relative_to(W).as_posix()
        if stat.S_ISREG(path.lstat().st_mode):
            physical.add(rel)
        else:
            nonregular.append(rel)
tracked = set(git('ls-files', '-z').decode('utf-8').rstrip('\0').split('\0'))
extra, missing = sorted(physical - tracked), sorted(tracked - physical)
assert len(tracked) == 2498 and len(physical) == 2499 and extra == ['.git'] and not missing and not nonregular
pointer = (W / '.git').read_bytes()
assert pointer.decode('utf-8').startswith('gitdir: ')
inventory = {'state': 'READONLY_POSTRUN_INVENTORY_RECONSTRUCTION_NOT_BACKFILLED_LAUNCH_MANIFEST', 'source_head': HEAD, 'copier_source_sha256': sha((W / 'scripts/linux_gate.py').read_bytes()), 'tracked': len(tracked), 'copier_regular_files': len(physical), 'extra': [{'path': '.git', 'kind': 'regular linked-worktree Git pointer, not product code', 'sha256': sha(pointer)}], 'missing_tracked': missing, 'nonregular': nonregular, 'exact_mechanism': 'Original snapshot() prunes .git only from subdirectories; linked worktree .git is a regular file in names and therefore copied. No copied/deleted/chmodded file or acceptance upgrade.', 'limitation': 'Reconstruction after actual run, not a fabricated contemporaneous per-file container manifest. Original summary head unknown; actual contemporaneous outer head/tree/index receipt authenticates frozen source. Do not label whole exact-pack/full-gate acceptance.'}
(Q / 'SNAPSHOT_EXTRA_METADATA_EXPLANATION.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')
record = {'state': 'ACTUAL_CAUSAL_FAILURE_MEASURED_BEFORE_SOURCE_REMEDY_CLAIM', 'source': HEAD, 'native_scope': 'Actual original1 diagnostic x86_64/Python3.14.8,1FAIL21.73s; no setup/fixture refusal; not whole/integration acceptance', 'cause': 'Original private dispatch owner check calls legacy ExecutionStoreRuntime.core_writer, taking _lock then WriterThread.call while actual FULL Writer is held. Original realClock/20k control reached line301 and subject2s watchdog fired before loop heartbeat; precise expected assertion/fingerprint retained.', 'receipt': {'path': str(receipt_path), 'sha256': sha(receipt_path.read_bytes()), 'identity': receipt['identity']}, 'raw_log_sha256': sha(log), 'raw_summary_sha256': sha((run / 'summary.json').read_bytes()), 'failure_fingerprint': report['failures'][0]['fingerprint'], 'snapshot_inventory': {'path': str(Q / 'SNAPSHOT_EXTRA_METADATA_EXPLANATION.json'), 'sha256': sha((Q / 'SNAPSHOT_EXTRA_METADATA_EXPLANATION.json').read_bytes())}, 'root_authorized_remedy': 'Only NativeMarketPlans ctor +_private_dispatch_reader and immutable original generation-current reference/typing import in runtime_inputs.py. Capture actual _core/_generation under original SHORT _lifetime at construction, check original generation-current/same actual owner/Clock/closed metadata in hot path. No runtime.py, new worker, I/O lock, weakened custody or other projection/staged/factory/origin/algorithm edit.', 'preserve': 'Original causal af52 test, all assertions,2s watchdog,20k rows,cleanup and registered functional waits exact. Other two product files and all readonly source nodes exact. No bed dependency merge/replay4 or hardening1325 replay.', 'required_next': 'Claim/result commit first, then narrow source remedy+current source/inputs/anchors/statics and clean mandatory default pregate. No post-remedy native while Claude TRAIN7 exclusive; all148 affected leg/whole/nativeARM/phase acceptance remain OPEN.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('e11_takeover SAMEtask; actual original diagnostic on frozen823 Root legA TERMINAL EXPECTED RED1/0skip0deselect21.73s x86Py3148: exactline301 Core owner check waited on held Writer, realClock20k/originalheldFULL/watchdog2s reached, no fixture refusal. Contemporaneous outer source2498/headtreeindex held; original7/4RED retained. DEFAULT staticGREEN91b1/tool632c/printed148affectedUNRUN qualified. Snapshot2499 vs2498 tracked now READONLY reconstructed exactly extra regular .git linked-worktree pointer,0missing/other; originalcopier prunesdirectories only, no deletion or retrospective exactpack/native acceptance. CLAIM BEFORE Root-authorized getter remedy ONLY NativeMarketPlans ctor/private-reader+captured original generation-current/typing import in runtime_inputs.py: capture actual _core/_generation under SHORT _lifetime and same owner/Clock/closedmetadata, no runtime.py/newworker/weaker custody. Original productc0fa stillUNFIXED at claim, causaltestaf52/2s/20k/assertions held. Evidence pregate-remedy-v1/ACTUAL_GETTER_CAUSE_AND_REMEDY_CLAIM.json. Next source/statics/cleanpregate; nativepostfix0 during exclusiveTRAIN7, full148/ARM/whole/phaseOPEN.')
for prefix in ('- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / P6 consumer / win-naji | ' + state + ' |'
prefix = '- صُلّحت البصمات التسع والاستدعاء المحدد بعد تسليم كلاودي؛'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- فحص التجهيز الافتراضي ناجح، والتشغيل السببي الفعلي أثبت أن فحص المالك ينتظر الكاتب ويحجب الحلقة. حُفظ الفشل كما هو، وسُجّل إصلاح ضيق قبل تغييره؛ الاختبار ومهلته وحجمه ثابتة، والفحص بعد الإصلاح ينتظر التنسيق.'
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines.insert(lines.index('## Now') + 2, 'ANSWER ' + stamp + ' TO ROOT/CLAUDE: Actual original causalRED1 line301/source823 retained; measured getter cause before remedy. Snapshot postrun inventory identifies ONLY extra .git regular pointer, no files erased/exactpack backfill. CLAIM narrow original lifetime/generation metadata remedy; native0 under exclusiveTRAIN7.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: record measured held-writer cause and claim metadata remedy'], ['git', 'push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(args, cwd=W, check=True)
print('CLAIM', git('rev-parse', 'HEAD').decode().strip())
print('CAUSE', sha(out.read_bytes()))
print('INVENTORY', sha((Q / 'SNAPSHOT_EXTRA_METADATA_EXPLANATION.json').read_bytes()))
