from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-postcommit-source-v1'
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/complete-enumerator-budget-v1/DIAG-ENUMERATOR-58E9-A'

def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))

def put(p, value):
    raw = (json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    with io(p).open('xb') as f:
        f.write(raw)
    assert io(p).read_bytes() == raw
    return hashlib.sha256(raw).hexdigest()

env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env, check=True, capture_output=True).stdout

stamp = datetime.now(timezone.utc).isoformat()
result_raw = io(B / 'ROOT_ACTUAL_RESULT.json').read_bytes()
result_sha = hashlib.sha256(result_raw).hexdigest()
assert result_sha == '141ee3ee58c801971aa6c7fa988e24a2127efe674d04dc23ccf9c39a2c84db27'
result = json.loads(result_raw)
assert result['exit'] == 1 and result['outcomes'] == {'failed': 1}
assert result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert git(W, 'rev-parse', 'HEAD').decode().strip() == 'f5ae2429652db63c2c88756f5d2050749d4ab86c'
files = ['src/trader/risk/native_paper.py', 'src/trader/store/repos/paper.py']
wip_sha = put(E / 'CURRENT_SOURCE_STATIC_WIP.json', {
    'utc': stamp, 'status': 'SOURCE_WIP_RUNTIME_UNQUALIFIED',
    'files': {name: hashlib.sha256((W / name).read_bytes()).hexdigest() for name in files},
    'ruff': {'exit': 0, 'chunk': '092dd8'},
    'mypy': {'exit': 0, 'files': 2, 'chunk': 'bc08e4', 'later_delta': 'Only justified local lint comments and formatting'},
    'format': {'exit': 0, 'unchanged': 2, 'chunk': '1c6a2a'},
    'runtime': 'UNRUN; genuine/error/retirement controls not yet authored',
    'producer_blocker': 'Existing enum58e9 diagnostic fails BEFORE_PRIMARY_APPROVAL, underlying NativePaperWork.check(caller=False) lifetime/root/task; exact failed predicate not yet measured. TX1 unchanged by S5.',
    'preserved_failed_result_sha256': result_sha,
})
sync_sha = put(E / 'SYNC_HEALTH_OBSERVATION.json', {
    'utc': stamp, 'status': 'PROGRESS_OBSERVED_NOT_FULLY_HEALTHY_OR_FULLY_MIRRORED',
    'actual_command_chunks': ['130316', 'deceb0', '697491'],
    'completed_round': {'number': 211, 'state_up': 28, 'state_down': 0, 'conflicts': 0, 'refused_local_deletions': 18447, 'router_drift_files': 5},
    'watch_pids': [4920, 15144], 'lock_pid': 4920,
    'task': {'name': 'CRYPTO sync', 'running': True, 'last_task_result': 267009, 'multiple_instances_ignore_new': True},
    'base_metadata_only': {'bytes': 905113324, 'mtime_utc': '2026-11-13T03:44:27Z'},
    'bootstrap': 'Actual original native bootstrap completed; next original deploy96519 waiting for original mutex',
    'actions': 'Read-only diagnosis; no watcher termination, lock break, deletion approval, filter change or full-mirror claim',
})
for root in (W, R):
    p = root / 'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8').replace('\r\n', '\n')
    text = '\n'.join(line for line in text.splitlines() if not (line.startswith('ANSWER ') and 'COMPLETE enumerator58e9 current original PG' in line)) + '\n'
    anchor = '## Now (current entries only)\n'
    assert text.count(anchor) == 1
    note = f'ANSWER {stamp} TO ROOT: COMPLETE enum58e9 changed Linux A TERMINAL RED1/CLEAN actual{result_sha}; original genuine producer fails BEFORE_PRIMARY_APPROVAL with native work lifetime/root/task error at original backend publish, exact predicate UNKNOWN. All five added loop controls UNREACHED; original failure preserved, no retry or acceptance. Existing S5 post-FULL source/error registered receipt and one accounting installer now SOURCE WIP, Ruff2/Mypy2 PASS, static{wip_sha}; genuine/error/retirement controls not yet authored/runtime UNRUN, TX1 unchanged. NEXT identify original failed ENTRY lifetime predicate without relaxing it, then actual S5 controls. Sync actual round211 up28 proves progress, but duplicate watchers4920/15144 and 905MB base cause/latency investigation OPEN; original deploy96519 waits original mutex, observation{sync_sha}, no PID kill/lock break/deletion waiver. Engine1/native21/H5 and earlier bounded passes retained; full5/6 OPEN.'
    text = text.replace(anchor, anchor + '\n' + note + '\n', 1)
    prefix = '| P5 native PAPER PRIMARY effect receiver/completion |'
    rows = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(rows) == 1
    text = text.replace(rows[0], prefix + ' SoleRoot01a187fc / win-naji; Draft PR181 | Engine1 PASS; enum58e9 Linux RED1/CLEAN before genuine approval, new5 controls UNREACHED; original lifetime predicate diagnosis next. S5 registered source/error installer SOURCE WIP static2 PASS, controls not authored/runtime UNRUN. Full R6/5/6 OPEN. |', 1)
    summary = '- فحص الحساب الفارغ نجح. فحص سجل الأوامر توقف قبل الموافقة بسبب تحقق عمر العملية؛ الضوابط الجديدة لم تصل للتنفيذ. ربط الحالة بعد الحفظ مكتوب وفحوص الكود ناجحة، وفحص التشغيل باقٍ. المزامنة تحرز تقدمًا لكن نسختين تتزاحمان ودوراتها بطيئة؛ ٥ و٦ مفتوحتان.'
    s_anchor = '## ملخص للمستخدم (Arabic summary for the user)\n'
    assert text.count(s_anchor) == 1
    before, tail = text.split(s_anchor, 1)
    lines = tail.splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith('- '))
    lines[first] = summary
    text = before + s_anchor + '\n'.join(lines) + '\n'
    assert not git(root, 'diff', '--cached', '--name-only')
    assert p.read_bytes() == raw
    p.write_bytes(text.encode('utf-8'))
    stage = ['docs/HANDOFF.md'] + (['AGENTS.md', 'docs/spec/mistakes-ledger.md', *files] if root == W else [])
    git(root, 'diff', '--check', '--', *stage)
    git(root, 'add', '--', *stage)
    git(root, 'commit', '-m', 'Preserve postcommit source WIP and actual producer and sync diagnostics')
    branch = git(root, 'branch', '--show-current').decode().strip()
    head = git(root, 'rev-parse', 'HEAD').decode().strip()
    git(root, 'push', 'origin', branch)
    assert git(root, 'ls-remote', 'origin', 'refs/heads/' + branch).decode().split()[0] == head
    print(branch, head, flush=True)
