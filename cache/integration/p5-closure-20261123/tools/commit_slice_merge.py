"""Record a delivered source slice in its integration merge; no runtime claim."""
from datetime import datetime,timezone
import os
from pathlib import Path
import subprocess
import sys

repo=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],check=True,env=env,capture_output=True,text=True,encoding='utf-8').stdout.strip()
slice_name=sys.argv[1]
head=git('rev-parse','MERGE_HEAD')
assert not git('diff','--name-only','--diff-filter=U')
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode('utf-8').splitlines(keepends=True)
idx=next(i for i,line in enumerate(lines) if line.startswith('- **ROOT CODEX') and 'P5-FULL-CLOSURE-SOLE-CODEX-20261123' in line)
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines[idx]=lines[idx].rstrip('\r\n')+(
    f' UPDATE {stamp}: {slice_name} delivered source{head[:12]} ordinarily integrated on current-main '
    'P5 carrier. Preparation AST/Ruff/format evidence reused for unchanged helper files; runtime '
    'UNRUN-PENDING-LINUX, not phase/merge acceptance. Root closes plain-callable compatibility '
    'consumers in the same integration; real lifetime, physical FULL/reap and risk/input invariants '
    'remain. S09/S10/S11 current helper leases remain as recorded until delivery. NEXT coherent '
    'consumer integration and one actual frozen-source Linux qualification.\n')
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
path=repo/'docs/spec/mistakes-ledger.md'
text=path.read_text(encoding='utf-8').rstrip()+f'''

### {slice_name} consumer integration (Root,2026-11-23)

The canceled SELF_TAMPER machinery has producer and consumer halves. Source slice {head} is brought into the current-main P5 carrier with the consumer change in the same integration commit. A plain callable table may bridge real dispatch until all callers move, but its old Code/globals/issued witness columns must never remain as an authentication requirement. Retired donor-only tests do not retire deadlines, actual Task/lock/resource ownership, external DATA validation, durable FULL/recovery or risk invariants. Static preparation is recorded separately from still-pending coherent Linux qualification.
'''
path.write_text(text,encoding='utf-8',newline='')
git('add','--all')
git('diff','--cached','--check')
git('commit','-m',f'Merge {slice_name} source cleanup into current P5 carrier with plain consumers')
git('push','origin','claude/p5-path-merge')
print(git('log','-1','--format=%h %s'))
