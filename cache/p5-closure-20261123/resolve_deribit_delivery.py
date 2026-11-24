"""Preserve both disjoint rows/lessons in the final public-options delivery merge."""
from pathlib import Path
import re
import subprocess

repo=Path(__file__).resolve().parents[2]/'.cache/market-data-recorder-20261124'
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout.strip()
assert git('rev-parse','MERGE_HEAD')=='eae32fb8fdd6a4aab9eda875f01c9e0429f2fe9a'
assert set(git('diff','--name-only','--diff-filter=U').splitlines())=={'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
for name in ['docs/HANDOFF.md','docs/spec/mistakes-ledger.md']:
    path=repo/name
    before=path.read_bytes()
    text=before.decode()
    def resolve(match):
        ours,theirs=match.group(1),match.group(2)
        if name.endswith('HANDOFF.md'):
            assert ours.startswith('| PUBLIC-MARKET-STARTUP-20261124 |') and theirs.startswith('| PUBLIC-DERIBIT-LIVE-20261124 |')
        return ours+'\n'+theirs
    text,count=re.subn(r'^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n',resolve,text,flags=re.M|re.S)
    assert count==1 and '<<<<<<<' not in text and path.read_bytes()==before
    path.write_text(text,encoding='utf-8',newline='')
git('add','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
git('diff','--cached','--check')
git('commit','-m','merge: integrate free BTC ETH options recording')
print(git('rev-parse','HEAD'))
