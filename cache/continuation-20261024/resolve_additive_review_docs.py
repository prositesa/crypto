from pathlib import Path
import re
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
for name in sys.argv[1:]:
    assert name in ('docs/GLOSSARY.md', 'docs/HANDOFF.md')
    path = tree / name
    original = path.read_text(encoding='utf-8')
    conflicts = re.findall(r'^<<<<<<< .*\n(.*?)^=======\n(.*?)^>>>>>>> .*\n', original, re.M | re.S)
    assert conflicts
    resolved = re.sub(r'^<<<<<<< .*\n(.*?)^=======\n(.*?)^>>>>>>> .*\n', lambda m: m[1].rstrip() + '\n\n' + m[2], original, flags=re.M | re.S)
    assert not any(x in resolved for x in ('<<<<<<< ', '\n=======\n', '>>>>>>> '))
    path.write_text(resolved, encoding='utf-8', newline='\n')
    print(name, 'preserved both sides of', len(conflicts), 'additive conflict(s)')
