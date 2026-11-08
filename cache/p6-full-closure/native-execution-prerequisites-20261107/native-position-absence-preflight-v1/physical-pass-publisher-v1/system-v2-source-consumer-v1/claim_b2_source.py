from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent
release = Q / 'ROOT_B2_SOURCE_RELEASE.json'
assert hashlib.sha256(release.read_bytes()).hexdigest() == '5e24bbf1e2934e0d246b27ab1e0db04e6c2d0069697d015ae35920ccc0087ff2'
assert hashlib.sha256((Q / 'B2_CLOSED_API.json').read_bytes()).hexdigest() == 'df51a0c4c5b1c57b841b9c4d528d433cdb6deae8f73bed51945365f4612ef860'
assert subprocess.check_output(['git', '-C', str(WT), 'status', '--porcelain=v1']).strip() == b''
files = ['src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py',
         'src/trader/store/repos/execution.py', 'tests/unit/service/test_native_system_query_receiver.py']
before = Q / 'b2-source-before-92'
before.mkdir(exist_ok=True)
hashes = {}
for relative in files:
    raw = (WT / relative).read_bytes()
    target = before / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    hashes[relative] = hashlib.sha256(raw).hexdigest()
assert not (WT / 'tests/unit/store/test_native_system_trade_fill_close.py').exists()
(before / 'BEFORE.json').write_text(json.dumps({'head': '92b09edc6', 'hashes': hashes}, indent=2) + '\n', encoding='utf-8')
handoff = WT / 'docs/HANDOFF.md'
lines = handoff.read_text(encoding='utf-8').splitlines()
claim = (
    ' BEFORECODE B2 SOURCE CLAIM Rootmain e735a3f97/release5e24bbf1/API df51a0c4: '
    'SAME156 owner recon_takeover only Source/Store recon_runtime newfreshSYSfill '
    'contexts/B2 codec/physicalactualrefs/firstFULL/commit install proof; '
    'execution.py EOFONLY immutable11helpers+4codecanchors originalFunction/code/'
    'globals +closedadapter (wholeoldmoduleprefix/AST exact); Source receiver '
    'B2 controls +NEWwhole tests/unit/store/test_native_system_trade_fill_close.py. '
    'Exact10B2/9reffields, originalSource note beforefinancialFULL authenticated '
    'separately, actual currentquery/effects/source/A/B samefirstFULL. '
    'OriginalDesk closing/actualV2fills/originalsupplierFSM once; ledger0DATA '
    'validatedAFTERactualmoved.openqty0; no fakequantities. No schema/Domain/'
    'Protection/OMS/B1/FULL5/ALGO/STREAM/SafeBox edit. HistoricalpriorFULLfills '
    'explicitHOLD/newcausaljoinrequired, notomitted/defaultclosure. Healthy '
    'Source1 queueunchanged/UNRUN/nativeallHELDClaude. Current159STATIC is '
    'historicalc482 proof; newB2 inputs require newstatics/currentPG/meaningful '
    'native/integratedreview beforeacceptance. Beforeall4bytes preserved '
    'b2-source-before-92; newStoretest absentverified.'
)
now = 'SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:'
row = '| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |'
summary = '- **P5 E13/E17 native reconciliation runtime CURRENT:**'
for prefix in [now, row, summary]:
    positions = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(positions) == 1, prefix
    i = positions[0]
    if prefix == row:
        assert lines[i].endswith(' |')
        lines[i] = lines[i][:-2] + claim + ' |'
    else:
        lines[i] += claim
handoff.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print('Claimed exact Source/Store/EOF/test nodes in SAME existing Now+row+summary; no code edit.')
