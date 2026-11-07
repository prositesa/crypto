from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=R)
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
claim = 'CLAIMED Root01a187fc / win-naji, ONLY existing _wf/codex-01a187fc/watch_inbox.py +canonical local host-control evidence; no product source or other assistant watcher. Fix actual --ack fresh-fetch race by acknowledging ONLY the immutable pending full read snapshot; new later messages stay unread. Fail fast on Git fetch/show failure, preserve old state/source bytes. Host-only causal checks, no Docker/native; integrated review/final source delivery pending. This continues the explicitly requested live coordination, not a new product capability.'
for i, line in enumerate(lines):
    if line.startswith('- **ROOT live inbox answer CURRENT:**'):
        lines[i] += ' ' + claim
i = next(i for i, x in enumerate(lines) if x.startswith('| Native durable metadata frame and read liveness |'))
lines.insert(i + 1, '| Live inbox immutable acknowledgement | Root01a187fc / win-naji | ' + claim + ' |')
i = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
lines.insert(i + 2, '- حُجز إصلاح مراقب الرسائل: التأكيد سيشمل الرسائل المقروءة فقط، حتى لا يُبتلع طلب يصل أثناء الرد. الفحص محلي ولا يزاحم TRAIN6E.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: pin watcher acknowledgement repair ownership'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
