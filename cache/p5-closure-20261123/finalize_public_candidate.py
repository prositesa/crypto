"""Integrate the released repair, then preserve current main coordination before freezing."""
from pathlib import Path
import re
import subprocess

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/market-data-recorder-20261124'
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout
assert git('rev-parse','MERGE_HEAD').strip()=='684cb6c98d85c2330f39d76375377544b51841bb'
assert git('diff','--name-only','--diff-filter=U').splitlines()==['docs/spec/mistakes-ledger.md']
path=repo/'docs/spec/mistakes-ledger.md'
before=path.read_bytes()
text,count=re.subn(r'^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n',lambda m:m.group(1)+'\n'+m.group(2),before.decode(),flags=re.M|re.S)
assert count==1 and '<<<<<<<' not in text and path.read_bytes()==before
path.write_text(text,encoding='utf-8',newline='')
git('add','docs/spec/mistakes-ledger.md')
git('diff','--cached','--check')
git('commit','-m','merge: integrate reviewed reconciliation repair and sealed caches')
ours=git('show','HEAD:docs/HANDOFF.md')
main=git('rev-parse','origin/main').strip()
merge=subprocess.run(['git','-C',str(repo),'merge','--no-ff','--no-commit',main],capture_output=True,text=True)
print(merge.stdout,merge.stderr,flush=True)
conflicts=git('diff','--name-only','--diff-filter=U').splitlines()
assert set(conflicts)<= {'docs/HANDOFF.md'},conflicts
if (repo/ 'docs/HANDOFF.md').exists():
    path=repo/'docs/HANDOFF.md'
    current=path.read_bytes()
    # Main owns current P6/P7 leases and Root's newest P5/runtime status. Overlay
    # only the data tasks just delivered on this PR, never a stale whole board.
    text=git('show',main+':docs/HANDOFF.md')
    prefixes=('| DATA-QUICK-SOURCE-20261124 |','| DATA-HISTORY-SOURCE-20261124 |','| SEALED-STREAM-DAY-COMPACTION-20261124 |','| PUBLIC-MARKET-STARTUP-20261124 |','| PUBLIC-DERIBIT-LIVE-20261124 |','| PUBLIC-RECONCILE-LOOP-20261124 |','| PUBLIC-RECONCILE-20261124 |')
    own_rows=[line for line in ours.splitlines(keepends=True) if line.startswith(prefixes)]
    assert len(own_rows)==len(prefixes)
    for row in own_rows:
        key=row.split('|')[1].strip()
        matching=[line for line in text.splitlines(keepends=True) if line.startswith('| '+key+' |')]
        assert len(matching)<=1
        if matching:
            text=text.replace(matching[0],row)
        else:
            marker='| MONITOR-ALERT-EARLY |'
            index=text.index(marker)
            text=text[:index]+row+text[index:]
    text=text.replace('Exact5ec native78/78GREEN, including32physical foreignrewrites andlegacyreceipt/boundedSTOP controls; finalintegratedqualification pending;', 'Exact5ec native78/78GREEN; sealedconsumerupgrade684cb6c9 integrated with separate45+2 controls/static4GREEN; finalcoherentqualification/review pending;')
    note='- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:** PR215 source now integrates recorded live/ratios/history, six-mode real startup plus byte-matched production parent, BTC/ETH/USDC options and all reviewed data repairs. Nativehistory78, startup13, Deribit37, reconciler45+2 are separate exact-source diagnostics, never a synthetic whole GREEN. Current main '+main[:10]+' preserved before finalfreeze. Next one coherent shared fullpreGate/x86/native A/B and independent integrated delta review; officialdeploy only afterwards. Longnight archive still not started; no newcollector deployed.\n\n'
    index=text.index('## Open work board')
    text=text[:index]+note+text[index:]
    assert path.read_bytes()==current
    path.write_text(text,encoding='utf-8',newline='')
git('add','docs/HANDOFF.md')
git('diff','--cached','--check')
if git('rev-parse','-q','--verify','MERGE_HEAD').strip():
    git('commit','-m','merge: preserve current coordination before public data final qualification')
else:
    git('commit','-m','docs: freeze final public data candidate and shared coordination')
assert not git('status','--porcelain')
git('push','origin','codex/market-data-recorder-20261124')
print('FINAL PUBLIC CANDIDATE',git('rev-parse','HEAD').strip(),flush=True)
