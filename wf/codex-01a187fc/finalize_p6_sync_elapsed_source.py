from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-test-deploy-manifest'
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/elapsed-wait-proposal-v1'
X = Path('\\\\?\\' + str(N))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('rev-parse', 'HEAD').strip() == 'fecd96f19c7b49dd1fcb94e4e7867b96e8e4d984'
assert git('branch', '--show-current').strip() == 'codex/p6-test-deploy-manifest'
static_raw = (X / 'static3-final/RESULT.json').read_bytes()
inverse_raw = (X / 'static3-final/SOURCE_INVERSE.json').read_bytes()
assert hashlib.sha256(static_raw).hexdigest() == '9dc7280e6f986289096cf7d42f62eaeb82aaa509ff8a7dce382c85c075635cfb'
assert hashlib.sha256(inverse_raw).hexdigest() == 'f8f0209b228d0dbfdd105b2cc499026da6170c2ac3888e68ebd9f013a20e97f3'
proof = json.loads(inverse_raw)
for name, digest in proof['source_sha256'].items():
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == digest
p = W / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
text = before
lines = [line for line in text.splitlines() if line.startswith('ANSWER 2026-11-11 00:20 UTC CLAIM P6 SYNC ELAPSED WAIT:')]
assert len(lines) == 1
entry = 'ANSWER 2026-11-11 00:28 UTC TO ROOT P6 ELAPSED WAIT SOURCE: /root/p6_sync_mutex delivered SAME PR170 successor after claimfecd96f19 and Root83df lease. Changed ONLY pid_alive/holder_alive timeout cofactor and acquire_lock own elapsed Timer/Event; all other original top-level definitions and whole original test prefix AST held by exact inversef8f0209b. No hostclock, new lock protocol/FIFO/watch/deploy mutation. Positivebudget checks expiration before/after bounded5s Windows query, uses Event wait and finally cancel/join; immediate zero/stale/unknown-alive/token/release preserved. Invalid bool/negative/nonfinite/platform-unsupported wait refused before FS/Timer. Exactly8newtests/20literalcases ALL UNRUN, including original-owned real Timer retirement success/error/busy. Configured Ruff/check/format/Mypy2 GREEN9dc7280e; first static refusal/source retained static1-preparation, intermediate static2 preserved. New lesson90+ledger samecommit. Frozen6e/1894/30 untouched; Root currentPG/fullactualaffected/native/review required before a separately released one long acquisition/freshNoOp/deploy. Both5/6 and actual transfer/roles/acceptance OPEN; author no further edits/tests/operation.'
text = text.replace(lines[0], entry, 1)
rows = [line for line in text.splitlines() if line.startswith('| P6 governed SI9 test fixture deploy manifest |')]
assert len(rows) == 1
text = text.replace(rows[0], '| P6 governed SI9 test fixture deploy manifest | p6_sync_mutex frozen source / Root current qualification and operation / win-naji; PR170 | Elapsed-budget successor source complete: three changed definitions only, original deploy/watch/lock protocol held, Timer/Event+5s probe and strict finite/platform wait validation. Eight new tests/20cases UNRUN; configured static GREEN9dc7280e/inversef8f0209b. Original6e formal1894/native30 retained as prior-source evidence, not successor acceptance. Root pre-gate/actual affected/native/review then separate ONE long wait; transfer/roles/full6 OPEN. |', 1)
summary_old = '- المرحلة٦: استؤنف إصلاح مهلة انتظار قفل المزامنة على نفس فرع أداة النشر؛ لا تغيير للقفل الحي ولا إعادة نقل. إصلاح المصدر واختباراته أولًا ثم فحص Root قبل الاستخدام.'
assert summary_old in text
text = text.replace(summary_old, '- المرحلة٦: اكتمل إصلاح مهلة انتظار قفل المزامنة والفحص الساكن، مع٢٠ حالة جديدة تنتظر التشغيل المؤهل. القفل الحي وأداة النسخ الأصلية محفوظان؛ لم تُعد محاولة النقل. Root يفحص المصدر ثم يعتمد محاولة واحدة بانتظار مناسب.', 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
ledger = W / 'docs/spec/mistakes-ledger.md'
ledger_before = ledger.read_text(encoding='utf-8')
assert 'The original acquire_lock counted' in ledger_before
ledger_text = ledger_before + '\nStatic preparation first refused complexity13/limit12, composite test assertions, missing error match, formatting and imported threading export references. Those source bytes and the refusal summary remain in elapsed-wait-proposal-v1/static1-preparation; no runtime ran. The repair keeps all three original functions in place, uses the expiration condition before the liveness call and accesses threading through its actual declaring module in tests. Current configured Ruff/format/Mypy2 pass. Final source also rejects finite waits above threading.TIMEOUT_MAX before any timer can silently fail. Exactly20 new cases remain UNRUN; no static pass substitutes for runtime qualification.\n'
assert ledger.read_text(encoding='utf-8') == ledger_before
ledger.write_text(ledger_text, encoding='utf-8')
paths = ['scripts/sync_state.py', 'tests/unit/scaffold/test_sync_state.py', 'AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md']
assert set(git('diff', '--name-only').splitlines()) == set(paths)
git('add', '--', *paths)
git('commit', '-m', 'Bound sync lock acquisition by elapsed budget and retire its timer')
git('push', 'origin', 'codex/p6-test-deploy-manifest')
head = git('rev-parse', 'HEAD').strip()
assert not git('status', '--porcelain=v1', '-uno').strip()
packet = {
    'status': 'FROZEN_SOURCE_STATIC_GREEN_RUNTIME_UNRUN',
    'head': head,
    'tree': git('rev-parse', 'HEAD^{tree}').strip(),
    'branch': 'codex/p6-test-deploy-manifest',
    'author_worktree': str(W),
    'prior_qualified_head': '6e9e65ac96637ad189193f027e26d4ebacaa9c4c',
    'baseline_claim_carrier': 'a1192b1d8364f3e8b42bc551f5a9e80c85705950',
    'source_claim': 'fecd96f19c7b49dd1fcb94e4e7867b96e8e4d984',
    'root_release': '83dfd2b2be0190dd7cbc7296f1c949e9acf4cb70',
    'git_metadata_count': proof['git_metadata_count'],
    'protected_name': proof['protected_name'],
    'own_five_physical_file_sha256': {name: hashlib.sha256((W / name).read_bytes()).hexdigest() for name in paths},
    'whole_physical_tree_credit': 'Not claimed by author; Root current runner captures it before/after',
    'static_result': 'static3-final/RESULT.json',
    'static_sha256': hashlib.sha256(static_raw).hexdigest(),
    'inverse': 'static3-final/SOURCE_INVERSE.json',
    'inverse_sha256': hashlib.sha256(inverse_raw).hexdigest(),
    'new_selectors': 'static3-final/new20_selectors.json',
    'new_literal_cases': 20,
    'runtime': 'ALL_UNRUN; Root owns canonical pre-gate, actual affected/full scope and native',
    'actual_operation': 'NONE; no lock/SSH/deploy/process action by author',
    'bound': 'Positive wait_s polling budget plus at most one final5s liveness probe and local I/O/scheduling; no hard deadline or FIFO',
    'retained_failures': ['Three original LockBusyError attempts', 'static1-preparation refusal/source', 'static2 intermediate source-only pass'],
}
out = X / 'ELAPSED_WAIT_FROZEN.json'
assert not out.exists()
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head': head, 'tree': packet['tree'], 'packet_sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'source_sha256': proof['source_sha256'], 'count': proof['git_metadata_count']}))
