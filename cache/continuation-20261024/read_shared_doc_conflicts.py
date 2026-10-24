from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-phase4-integration')
for name in ['docs/spec/readme-answers.md','docs/HANDOFF.md']:
    lines=(root/name).read_text(encoding='utf-8').splitlines();print('FILE',name,flush=True)
    if name.endswith('HANDOFF.md'):
        print('HANDOFF conflicts',sum(l.startswith('<<<<<<<') for l in lines),flush=True);continue
    inside=False
    for line in lines:
        if line.startswith('<<<<<<<'):inside=True
        if inside:print(line,flush=True)
        if line.startswith('>>>>>>>'):inside=False
