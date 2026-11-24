"""Publish verified merge facts and a disjoint P5 repair lease on the current board."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

canonical=Path('C:/Users/NSDAA/CRYPTO')
area=canonical/'.cache/integration/autostart-recorder-20261123'
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(canonical),*args],check=True,capture_output=True,env=env).stdout.decode().strip()
merge='846ace5955e5aaba3c536809afa4beb2e6c1147a'
head='fc96a2e25522ca596cc0870d88373d392bd4b4a8'
assert git('branch','--show-current')=='main' and not git('status','--porcelain')
assert git('rev-parse',merge+'^1')=='c96269a3d59cfe13b6db088edf0a5ea86941e176'
assert git('rev-parse',merge+'^2')==head
assert git('rev-parse',merge+'^{tree}')==git('rev-parse',head+'^{tree}')
git('merge','--ff-only',merge)
path=canonical/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode().splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('- **AUTOSTART:**'):
        lines[i]='- **AUTOSTART:** PR214 verified MERGED846ace5955 (second parentfc96a2e255, identical tree); unchanged runtime qualified d515 x86/native B1443/A35 and final5e156 full static delta GREEN. Actual test3 boot/restart PASS. User uploaded production image4b6e2420f1; exact vps mounts/settings and named executable preservation measured. Production candidate preparation kit sent; user-only extraction/swap and read-only startup observation pending. Old production remains active until the user performs the swap.\n'
    elif line.startswith('| AUTOSTART recorder/history |'):
        lines[i]='| AUTOSTART recorder/history | Root Codex01a20925 | PR214 MERGED846ace5955, merged tree verified identical to qualified/reviewed fc96 source inputs. User uploaded production image; prepare stopped candidate on preserved vps mounts/settings, observe extraction S, user swap, read-only service boot verification. Retain old definition/root for rollback. |\n'
    elif line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        lines[i]='| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 | Collector source4ff integrated review CLOSED0; coherentLinux44PASS/1fixtureRED, fixture-only089a corrected documented2/3-field HTTP peer and both shared-peer consumers now2PASS. Byte archives canonical. Actualold-source live65s14618msgs/all50 measured. Qualification/deployment and daily archive reconciliation remain. |\n'
    elif line.startswith('| SEALED-STREAM-DAY-COMPACTION-20261124 |'):
        lines[i]='| SEALED-STREAM-DAY-COMPACTION-20261124 | Root Codex01a20925 | Repair8fed integrated, CORE helper lease RELEASED. Source4ff review CLOSED0; actual real-WebSocket malformed/reconnect/durable-gap control and recovery/closed-day worker controls PASS within coherent44PASS, shared HTTP peer fixture fixed089a/2PASS. Preserve~1s durability; qualification/deploy remain with collector. |\n'
    elif line.startswith('| DATA-HISTORY-SOURCE-20261124 |'):
        lines[i]='| DATA-HISTORY-SOURCE-20261124 | Root Codex01a20925 / public_history helper | Source971 Linux57PASS (DIAG only, archived); independent review OPEN1 HISTORY-IR-02 legacy pre-first-page checkpoint recovery. Final50 S3 metadata listing running on untouched971; author waits for terminal before source edits. Then exact missing-file recovery regression/fix, review delta and qualification/deploy. |\n'
    elif line.startswith('- **READING-CORE-12-20261123:**'):
        lines[i]=line.replace('Normal sync remains LOCK_HELD; no bypass, code pushed, cache/wf mirror debt explicit.','Latest normal sync succeeded (up3/down0), router reachable/drift5;27370 deletion propagation refused, no allow-deletions or lock bypass. Remaining cache/wf mirror debt explicit.')
row='| P5-ECONOMIC-CUT-20261124 | Root Codex01a20925 / p5_waveb_core helper | Disjoint lease: native_paper.py economic-predecessor reader plus existing causal service/market test only, based on source6b09955d0b/4917. Measure actual decided/current field delta on Linux first, then fix only a demonstrated producer/read ownership error; no financial safety, deadline or freshness widening. Root owns integration; no shared scripts/tools or other source edits. |\n'
assert not any(line.startswith('| P5-ECONOMIC-CUT-20261124 |') for line in lines)
index=next(i for i,line in enumerate(lines) if line.startswith('|20 native differential IDs |'))
lines.insert(index,row)
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
git('add','docs/HANDOFF.md')
git('diff','--cached','--check')
git('commit','-m','docs: record verified AUTOSTART merge and current data/P5 leases')
git('push','origin','main')
record={'merge_commit':merge,'expected_PR_head':head,'parents_verified':True,'merged_tree_equals_PR_tree':True,'board_commit':git('rev-parse','HEAD'),'production':'USER_PREPARATION_PENDING; no assistant RouterOS action'}
with (area/'merge-verification.json').open('x',encoding='utf-8') as saved:
    json.dump(record,saved,indent=2)
print(json.dumps(record))
