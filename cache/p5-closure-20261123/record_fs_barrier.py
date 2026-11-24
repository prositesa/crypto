"""Record measured ctime aliasing and the bounded archive verification repair."""
import hashlib
import json
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/market-data-recorder-20261124'
area=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/public-market-20261124')
archive=area/'DIAG-DATA-ARCHIVE-STAT-NATIVE-B.zip'
with zipfile.ZipFile(archive) as saved:
    name=next(n for n in saved.namelist() if n.endswith('/router-pytest-B.log'))
    log=saved.read(name).decode()
line=next(x for x in log.splitlines() if x.startswith('E       AssertionError: [{'))
observations=json.loads(line.split('AssertionError: ',1)[1])
assert len(observations)==32 and all(x['bytes_changed'] for x in observations)
aliases=[x for x in observations if x['before']==x['after']]
assert aliases and all(x['cache_accepted'] for x in aliases)
ctimes=sorted({x[side][-1] for x in observations for side in ['before','after']})
summary={'head':'ab5042ac19d2e53b336744809b7b58dd52f66e65','actual_byte_changes':len(observations),'identical_stat_collisions':len(aliases),'falsely_cached':sum(x['cache_accepted'] for x in observations),'positive_ctime_steps_ns':sorted({b-a for a,b in zip(ctimes,ctimes[1:])}),'original_archive':str(archive),'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'grade':'NATIVE_FILESYSTEM_DIAGNOSTIC_NOT_QUALIFYING'}
(area/'native-archive-stat-measurement.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode().splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        lines[i]=f'| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 / win-naji | x86a755 B1606/A382 GREEN; native257c B1527PASS/1FAIL preserved. Same-router32 actual byte rewrites measured{len(aliases)} identical-stat collisions/false cache hits, ctime steps~10ms. Fix: bounded interruptible same-filesystem ctime transition BEFORE full SHA/CRC read; seal receipt after known final inode metadata, legacy unsealed receipts recheck once. New downloads retain prepublication digest+CRC and one postpublication fullSHA, no extra full read. Native regression/fullqualification pending; no new collector deployed. |\n'
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
path=repo/'docs/spec/mistakes-ledger.md'
text=path.read_text(encoding='utf-8')
text+='\n\n### Coarse native ctime can alias a real changed archive (Root,2026-11-24)\n\nThe official native32-write diagnostic confirmed actual different SHA bytes with identical dev/inode/size/mtime/ctime in '+str(len(aliases))+' cases; observed positive ctime steps were '+str(summary['positive_ctime_steps_ns'])+'ns. A fingerprint alone was not sufficient immediately after verification on this real filesystem. Full byte verification now begins only after an exclusive temporary same-filesystem probe observes ctime strictly newer than the archive fingerprint, with one-second monotonic bound and joined STOP pacing; the receipt records that barrier. A foreign write after that read starts must leave the old tick. Old unsealed receipts recheck once. New-download SHA/CRC read cost stays one full SHA plus one CRC: streamed digest and CRC guard publication; the full SHA and barrier cover the final link/unlink inode. Rare actual crash-hardlink cleanup re-verifies its changed metadata. No sleeps added to production trading, no weakened SHA/CRC, no repeated306GB scans for unchanged sealed archives. The32-write regression and old-receipt/bounded-shutdown controls automate this measured class. Original1527/1 native RED and diagnostic archive remain preserved.\n'
path.write_text(text,encoding='utf-8',newline='')
print(json.dumps(summary),flush=True)
