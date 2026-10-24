from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
linux = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
trees = [root, linux, root/'.claude/worktrees/codex-kr6-public-foundation', root/'.claude/worktrees/codex-p5-e0-guardrails', root/'.claude/worktrees/kimi-p6-chatgpt', root/'.claude/worktrees/codex-p5-e1-vocabulary']
out = root/'.cache/continuation-20261024/linux-runtime-reconciliation/main-docs-propagation'
assert not out.exists()
out.mkdir()
main = '1fecfae8456a7123c86d128d89fa5a6baee958fd'
def git(t, *a):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=t, text=True, encoding='utf-8').strip()
assert git(root, 'rev-parse', 'origin/main') == main
canonical_hand = (root/'docs/HANDOFF.md').read_text(encoding='utf-8')
current_start = canonical_hand.index('## ملخص للمستخدم')
current_end = canonical_hand.index('## Work board (', current_start)
current = canonical_hand[current_start:current_end]
current = current.replace('النشر والدمج التاليان لم يُنفذا بعد.', 'نُشر التصحيح ودُمج فعليًا عبر PR17 في main بعد المراجعة.')
current = current.replace('applied in this commit.', 'published/merged via PR17 (headfad0dfb6, main1fecfae8).')
current = current.replace('NEXT publication/merge is still pending.', 'GitHub readback confirms merged=true, 2026-10-24T22:18:41Z.')
current = current.replace('- **NEXT:** publish and merge the reviewed docs/metadata correction, then update the canonical\n  checkout/shared memory. Review/apply the sealed Linux vault components and continue real CLI\n  integration with focused meaningful Linux/ARM checks; no full-migration claim before acceptance.', '- **NEXT:** documentation PR17 is merged and received on the active branches. Update the same\n  shared memory, review/apply the sealed Linux vault components, and continue real CLI integration\n  with focused meaningful Linux/ARM checks; no full-migration claim before acceptance.')
updates = []
for i, t in enumerate(trees):
    before_head = git(t, 'rev-parse', 'HEAD')
    branch = git(t, 'branch', '--show-current')
    before_src = git(t, 'ls-tree', '-r', 'HEAD', '--', 'src')
    assert not git(t, 'diff', '--name-only'), (branch, 'unexpected tracked WIP')
    assert not git(t, 'diff', '--cached', '--name-only'), (branch, 'unexpected staged WIP')
    frozen = {}
    for name in ['src/trader_domain/user_events.py', 'tests/unit/execution/test_user_events.py']:
        p = t/name
        if p.is_file():
            frozen[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    hand = t/'docs/HANDOFF.md'
    old_hand = hand.read_bytes()
    saved = out/branch.replace('/', '_')
    saved.mkdir()
    (saved/'HANDOFF.before.md').write_bytes(old_hand)
    if t == linux:
        subprocess.run(['git', '-c', 'core.fsmonitor=false', 'merge', '--ff-only', 'origin/main'], cwd=t, check=True)
    else:
        r = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'merge', '--no-commit', '--no-ff', 'origin/main'], cwd=t, capture_output=True, text=True, encoding='utf-8')
        print(branch, r.returncode, r.stdout, r.stderr, flush=True)
        if r.returncode:
            conflicts = git(t, 'diff', '--name-only', '--diff-filter=U').splitlines()
            assert conflicts == ['docs/HANDOFF.md'], (branch, conflicts)
            (saved/'HANDOFF.merge-markers.md').write_bytes(hand.read_bytes())
            for stage in (1, 2, 3):
                data = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', f':{stage}:docs/HANDOFF.md'], cwd=t)
                (saved/f'HANDOFF.stage{stage}.md').write_bytes(data)
            data = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', 'origin/main:docs/HANDOFF.md'], cwd=t)
            hand.write_bytes(data)
    text = hand.read_text(encoding='utf-8')
    a = text.index('## ملخص للمستخدم')
    b = text.index('## Work board (', a)
    text = text[:a]+current+text[b:]
    lines = text.splitlines()
    for j, line in enumerate(lines):
        if line.startswith('| Linux ') and ('Publication pending.' in line or 'publication pending.' in line):
            lines[j] = line.replace('Publication pending.', 'Published/merged PR17 main1fecfae8; received here without runtime-source changes.').replace('publication pending.', 'Published/merged PR17 main1fecfae8; received here without runtime-source changes.')
        elif line.startswith('| Linux-only runtime reconciliation (Windows remnants) |'):
            lines[j] = line.replace('publication pending.', 'Published/merged PR17 main1fecfae8; actual runtime migration remains OPEN.')
    text = '\n'.join(lines)+'\n'
    hand.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=t, check=True)
    assert not git(t, 'diff', '--cached', '--name-only', '--', 'src'), (branch, 'runtime source staged unexpectedly')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--check'], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'docs: receive Linux platform correction and record merged PR17'], cwd=t, check=True)
    after_src = git(t, 'ls-tree', '-r', 'HEAD', '--', 'src')
    assert after_src == before_src, branch
    for name, digest in frozen.items():
        assert hashlib.sha256((t/name).read_bytes()).hexdigest() == digest, (branch, name)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=t, check=True)
    item = {'branch': branch, 'before': before_head, 'after': git(t, 'rev-parse', 'HEAD'), 'all_runtime_Git_entries_unchanged': True, 'uncommitted_user_events_preserved': frozen}
    updates.append(item)
    (saved/'receipt.json').write_text(json.dumps(item, indent=2), encoding='utf-8', newline='\n')
result = {'main': main, 'merged_pr': 17, 'updates': updates, 'functional_test_replays': 0, 'runtime_migration': 'OPEN'}
(out/'receipt.json').write_text(json.dumps(result, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(result), flush=True)
