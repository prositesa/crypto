from pathlib import Path
import os
import subprocess

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-test-deploy-manifest')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('rev-parse', 'HEAD').strip() == 'a1192b1d8364f3e8b42bc551f5a9e80c85705950'
assert git('branch', '--show-current').strip() == 'codex/p6-test-deploy-manifest'
assert not git('status', '--porcelain=v1', '-uno').strip()
p = W / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
entry = 'ANSWER 2026-11-11 00:20 UTC CLAIM P6 SYNC ELAPSED WAIT: /root/p6_sync_mutex on win-naji succeeds Root in SAME PR170/a1192b1d under main83dfd2b2 release. Exact lease scripts/sync_state.py acquire_lock owned Timer/Event elapsed budget, pid_alive/holder_alive finite Windows liveness timeout; appended existing sync controls/AGENTS/mistakes-ledger/branchHF. Source6e original frozen worktree/evidence untouched. Preserve O_EXCL/token owner/release/current stale proof/unknown-alive/zero-wait/deploy/watch behavior. Timer expiry limits wait_s plus at most one final bounded5s liveness call and FS scheduling; not a hard deadline/FIFO or permission to steal a live76min owner. No host clock/new registry/watcher control/operational retry. Source/statics/freeze only; Root actual pre-gate/affected/native review before use. Original transfer3 LockBusyError failures preserved. Proposal SOURCE_AND_MEASURED_OWNER.json4f82cf326b; no tests or operation yet.'
text = before.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
rows = [line for line in text.splitlines() if line.startswith('| P6 governed SI9 test fixture deploy manifest |')]
assert len(rows) == 1
text = text.replace(rows[0], '| P6 governed SI9 test fixture deploy manifest | p6_sync_mutex source / Root qualification and operation / win-naji; PR170 | Source6e retained qualified formal1894/native30. Current a119 clean predecessor, elapsed-budget repair now claimed under Root83df: own Timer/Event plus bounded liveness, original lock/deploy behavior preserved. New tests/statics/source freeze next; actual qualification and long acquisition await Root. Three blocked attempts retained; no transfer/role/whole6 acceptance. |', 1)
summary = '- المرحلة٦: استؤنف إصلاح مهلة انتظار قفل المزامنة على نفس فرع أداة النشر؛ لا تغيير للقفل الحي ولا إعادة نقل. إصلاح المصدر واختباراته أولًا ثم فحص Root قبل الاستخدام.\n\n'
text = text.replace('## ملخص للمستخدم (Arabic summary for the user)\n\n', '## ملخص للمستخدم (Arabic summary for the user)\n\n' + summary, 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: claim elapsed sync lock wait repair for governed deployment')
git('push', 'origin', 'codex/p6-test-deploy-manifest')
print(git('rev-parse', 'HEAD').strip())
