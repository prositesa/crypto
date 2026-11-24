"""Keep current coordination and both independent lessons during a normal delivery merge."""
from pathlib import Path
import re
import subprocess
import sys

repo=Path(__file__).resolve().parents[2]/'.cache/market-data-recorder-20261124'
branch=sys.argv[1]
assert branch in {'codex/public-market-startup-20261124','codex/public-market-reconcile-20261124'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout
assert git('rev-parse','MERGE_HEAD').strip()==git('rev-parse',branch).strip()
conflicts=git('diff','--name-only','--diff-filter=U').splitlines()
assert set(conflicts)<= {'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
for name in conflicts:
    path=repo/name
    before=path.read_bytes()
    text=before.decode()
    def resolve(match):
        ours,theirs=match.group(1),match.group(2)
        if name.endswith('mistakes-ledger.md'):
            return ours+'\n'+theirs
        keys={line.split('|')[1].strip() for line in text.splitlines() if line.startswith('|')}
        # Ours holds the current native result. Import only the helper's newly
        # delivered task row, never its stale copy of another current task.
        prefix='| PUBLIC-MARKET-STARTUP-20261124 |' if 'startup' in branch else '| PUBLIC-RECONCILE-'
        additions=[line for line in theirs.splitlines(keepends=True) if line.startswith(prefix)]
        assert additions,(branch,theirs)
        return ours+''.join(line for line in additions if line not in ours)
    updated,count=re.subn(r'^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n',resolve,text,flags=re.M|re.S)
    assert count and '<<<<<<<' not in updated and path.read_bytes()==before
    path.write_text(updated,encoding='utf-8',newline='')
git('add',*conflicts)
git('diff','--cached','--check')
git('commit','-m','merge: integrate '+('public data startup supervisors' if 'startup' in branch else 'incremental live archive reconciliation'))
print(git('rev-parse','HEAD').strip())
