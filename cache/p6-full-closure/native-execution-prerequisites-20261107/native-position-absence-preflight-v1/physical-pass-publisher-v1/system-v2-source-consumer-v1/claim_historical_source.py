from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
lease_bytes = (Q / 'ROOT_HISTORICAL_SOURCE_LEASE.json').read_bytes()
assert hashlib.sha256(lease_bytes).hexdigest() == 'd9b96bd567cdf41d9edee746711016a20a43e9267bb6538274880258111acd4e'
lease = json.loads(lease_bytes)
assert lease['state'] == 'SOURCE_RELEASED_NOW_NO_NATIVE_RELEASE'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == 'd36a25aae14cc81960b0450bdd8f75679f730cf1'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
HF = W / 'docs/HANDOFF.md'
text = HF.read_text(encoding='utf-8')
state = ('SOURCE_WIP historical producer CLAIM BEFORECODE: Root canonical448b29308/lease d9b96bd5 releases exact d63b API, SAME156 3source execution.py+Store/Source recon_runtime.py and existingnewreceiver/newStorehistory tests ONLY. '
         'Implement exact8field originalfold-queryCause/9field oldreferences/11field closedhistoryB3; sameverifiedincrementalcache, nonempty originalauthenticated contiguousSYSFILLblock mandatory/count<=actualfills, no duplicatehistoryscan/newcache/schema. '
         'OriginalCURRENTSource/Task/read/Scope/Cover/root/boot/Clock ONLYpermission; earlierFIRSTfull/financialcause independentlyvalidated fromcurrentFIRSTfull; oldfills only originalCoverreducerONCE, nevermoney/newoldFillRow orrestamp. '
         'Protection/Domain/OMS/allfreshguards/oldB1B2/full5/original30s/locks/CAS/retainedcompletion/finalinstall/debt exact. ActualROOT-HISTORICAL-2FULL-014B-ARM RED1/CLEAN/121.42 cause2274 retained: oldSQL-knownreductionexcluded leavesoriginalledgerguardrefusal. PriorNONE1+schema11+fault2=14boundedPASS preserved/noblindreplay. '
         'NEXT normalSyncbeforecode, authorwholeSource/Storephysicalroute+typedcontrols, realclockproductionvolume/callerABI/wholeinverses/architecture/statics/currentPG/ONEreview; RootfailedONEfirstonlyafterqualification. Noownnative. '
         'Current38 ENTRY Root-owned/nofinalverdict; ownhistoricalproducerUNWRITTEN/nativeUNRUN. Metadata16/unknownSTREAMboot/default/fullgates/mainmerge/release/phase5+6OPEN. NormalSync44977LOCK_HELD retained/nooverride; nextnormalSyncafterthisclaim.')
prefixes = [
    'SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:',
    '- **P5 E13/E17 native reconciliation runtime CURRENT:**',
    '| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |',
]
lines = text.splitlines(keepends=True)
for prefix in prefixes:
    at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(at) == 1
    lines[at[0]] = prefix + ' ' + state + (' |' if prefix.startswith('|') else '') + '\n'
HF.write_text(''.join(lines), encoding='utf-8', newline='\n')
subprocess.run(['git', 'diff', '--check'], cwd=W, check=True)
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
subprocess.run(['git', 'commit', '-m', 'Claim actual historical SYSTEM fill Source producer'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
subprocess.run(['git', 'push', 'origin', 'codex/p5-native-reconciliation-runtime'], cwd=W, check=True)
(Q / 'HISTORICAL_SOURCE_CLAIM.json').write_text(json.dumps({'head': head, 'lease_sha256': hashlib.sha256(lease_bytes).hexdigest(), 'state': 'SOURCE_CLAIM_PUSHED_BEFORE_CODE', 'files': list(lease['files_and_nodes'])}, indent=2) + '\n', encoding='utf-8')
print(head)
