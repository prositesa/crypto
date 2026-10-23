from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
for checkout in (root, root / '.claude/worktrees/codex-kr1-risk', root / '.claude/worktrees/codex-mv8-public'):
    path = checkout / 'docs/HANDOFF.md'
    before = path.read_bytes()
    text = before.decode('utf-8')
    text = text.replace('isolated review worktree inside the canonical project\'s cache.',
                        'isolated review worktree under canonical .claude/worktrees/.')
    text = text.replace('Temporary worktrees under the original\n  .cache/continuation-20261024/branches/ are isolated review copies, not new active memories.',
                        'Temporary .claude/worktrees/codex-kr1-risk and codex-mv8-public copies stay\n  inside the original project, isolated for review, with no new active memories.')
    assert text.encode('utf-8') != before
    assert path.read_bytes() == before
    path.write_bytes(text.encode('utf-8'))
    print(checkout.name, 'claim paths corrected; source bytes preserved by git worktree move')
