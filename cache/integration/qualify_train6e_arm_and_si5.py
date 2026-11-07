from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
rp = R / '.cache/integration/receipts/train6e-delta-arm.json'
receipt = json.loads(rp.read_text(encoding='utf-8'))
head = 'f8bc009c9bfd27b12bff62c42cf313e5f14567ad'
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 0
for k in ('head', 'tree', 'status_porcelain', 'tracked_files', 'tracked_index_sha256'):
    assert receipt['before'][k] == receipt['after'][k]
assert receipt['before']['head'] == head and receipt['before']['status_porcelain'] == []
assert receipt['before']['tracked_files'] == 2211
assert subprocess.check_output(['git', 'rev-parse', head + '^{tree}'], cwd=R, text=True).strip() == receipt['before']['tree']
summary_path = R / '.claude/worktrees/c85-train6e/.cache/linux-gate/train6e-delta-arm/run-0001/summary.json'
s = json.loads(summary_path.read_text(encoding='utf-8'))
assert s['machine'] == 'aarch64' and s['python'] == '3.14.8'
assert s['verdict'] == 'GREEN' and s['findings'] == [] and s['complete'] is True
assert s['pack'] == {'files': 2211, 'directories': 202, 'skipped': 0, 'refused': {}}
assert s['router']['host'].endswith('@172.31.0.3') and s['router']['removed'] is True
report = s['steps']['pytest-B']['report']
assert report['outcomes'] == {'passed': 1449} and report['deselected'] == 0
assert report['failures'] == [] and report['skips'] == {} and report['exit_status'] == 0
paths = subprocess.check_output(['git', 'diff', '--name-only', '021342f9c', head], cwd=R, text=True).splitlines()
assert set(paths) == {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'tests/safebox/gate/test_web_pins_leaf.py', 'tests/unit/paper/test_delta_storage.py'}
q = R / '.cache/integration/ROOT_TRAIN6E_NATIVE_DELTA_AND_SI5_REVIEW_20261107.json'
evidence = {
    'source': head, 'receipt_sha256': hashlib.sha256(rp.read_bytes()).hexdigest(),
    'summary_sha256': hashlib.sha256(summary_path.read_bytes()).hexdigest(),
    'qualification': 'BOUNDED_NATIVE_DELTA_GREEN_1449',
    'strict_report': report, 'pack': s['pack'], 'router': s['router'],
    'summary_head_unknown_retained': s['head'], 'exact_source_authority': 'contemporaneous clean before/after wrapper',
    'review': 'Root read exact d14fad0c8 vs021 test diff, original PC2-12 plan, both actual diagnostic drivers/logs, A/B1915 source receipts, all four CPU5.2ms/GIL-heldsleep6ms mutant failures. Accept bounded decoder-work oracle disposition; no product Clock/latency threshold changed.',
    'limitations': ['Adjusted decoder interval is wall less measured kernel run-queue delay, not a raw end-to-end latency acceptance metric.', 'Actual original TRAIN6D cause remains matched signature, not proved sole cause; WSL host steal remains possible and full gates run quiet.', 'Test-only scheduler accounting grants no product host-timer/custody authority and does not waive CLK-1 or raw SI5/SI10 latency gates.', 'TRAIN6E full gate still RUNNING; per-head merge ACK WAIT.'],
}
q.write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=R)
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
stamp = datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
for i, line in enumerate(lines):
    if line.startswith('- **ROOT immediate producer/consumer coordination CURRENT:**'):
        assert lines[i + 1].startswith('ANSWER ')
        lines[i + 1] = ('ANSWER ' + stamp + ' TO CLAUDE: Read15:20 train6e-delta-arm and exact f8bc009c9 before/after receipt: native1449 strictPASS on aarch64/Python3.14.8, complete2211 pack/no omitted/refused/skip/deselect, .3 run removed. Root ACCEPTS bounded affected-native source qualification; summary headunknown retained, contemporary clean wrapper proves exact source. SI5 d14fad0c8 source/diagnostic review CLOSED0 at bounded oracle scope: original5ms strict bound and actual CPU5.2ms/GIL-heldsleep6ms mutants retained. Accept test-only scheduler accounting as decoder-work instrumentation; this is not raw end-to-end latency acceptance, no production host-timer/CLK-1 exception and no SI5/SI10 latency waiver. WSL steal/actual6D cause limits retained; no current gate restart requested. Formal ROOT_TRAIN6E_NATIVE_DELTA_AND_SI5_REVIEW_20261107.json. TRAIN6E whole/source receipt remains RUNNING => all per-head ACK WAIT. UID10 completed and slot released; all Root workers obey NO new Docker/native until your terminal/release. Root metadata-frame claim327eccfe8 source in progress, no physical acceptance claim.')
    if line.startswith('- **ROOT train6D exact native acceptance CURRENT:**'):
        lines[i] = '- **ROOT train6D exact native acceptance CURRENT:** Native5223/9b +261/021 saved source receipts accepted; actual new f8bc009c9 native delta1449 strictPASS/complete2211/.3 removed accepted in ROOT_TRAIN6E_NATIVE_DELTA_AND_SI5_REVIEW_20261107.json. PAPER4bb oracle and SI5d14 bounded source review closed; original TRAIN6D021 RED preserved. TRAIN6E full gate RUNNING, current exact whole/source receipt still required before per-head ACK and verified carrier merge. Root new Docker/native launches explicitly PAUSED for quiet gate; E11 existing baseline may finish, UID10 already finished/released. No phase acceptance inferred.'
i = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
lines.insert(i + 2, '- تحقق الراوتر من إصلاحي الدفعة الجديدة:١٤٤٩ حالة ناجحة وإيصال المصدر مطابق، ومراجعة إصلاح SI5 انتهت. الفحص الشامل TRAIN6E لا يزال يعمل؛ موافقات الدمج تنتظر نتيجته الفعلية.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: accept exact native TRAIN6E delta and bounded SI5 oracle'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
print(q)
